"""Monitor pipeline: ingest → clean & dedupe → match → daily aggregates → detection → cases → alerts.

Each stage is a plain function on a SQLAlchemy session so it can run from Celery, the CLI seed or a test.
"""
from __future__ import annotations

import logging
import uuid
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone

import numpy as np
import pandas as pd
from sqlalchemy import delete, func, insert, select, text
from sqlalchemy.orm import Session

from . import alerts
from .analytics.anomalies import detect_spike, isolation_outliers, seller_features
from .analytics.changepoint import detect_coordinated
from .analytics.discounts import detect_fake_discount, regional_gaps
from .catalog import PRODUCTS, REGIONS
from .ingest.base import RawObservation, Source
from .matching.llm_extract import extract_with_llm
from .matching.matcher import Matcher
from .models import (MonitorCase, MonitorDailyPrice, MonitorListing, MonitorPriceObservation, MonitorProduct, MonitorRegion, MonitorRun,
                     MonitorSeller, MonitorSource)

log = logging.getLogger("monitor.pipeline")
NATIONAL = "UZ"


# ---------------- reference data ----------------
def ensure_reference(db: Session, matcher: Matcher | None = None) -> None:
    vecs = (matcher or Matcher()).product_vectors()
    for p in PRODUCTS:
        row = db.get(MonitorProduct, p.slug) or MonitorProduct(slug=p.slug)
        row.name_uz, row.name_ru, row.name_en, row.category = p.name_uz, p.name_ru, p.name_en, p.category
        row.size_value, row.size_unit, row.basket_qty, row.embedding = p.size_value, p.size_unit, p.basket_qty, vecs[p.slug]
        db.merge(row)
    for r in REGIONS:
        db.merge(MonitorRegion(code=r.code, name_uz=r.name_uz, name_ru=r.name_ru, name_en=r.name_en, short=r.short,
                               tile_col=r.col, tile_row=r.row, population_k=r.population_k))
    db.flush()
    if db.bind.dialect.name == "postgresql":
        has_vec = db.execute(text("SELECT 1 FROM information_schema.columns WHERE table_name='monitor_products' AND column_name='embedding_vec'")).scalar()
        if has_vec:
            for slug, v in vecs.items():
                db.execute(text("UPDATE monitor_products SET embedding_vec = CAST(:v AS vector) WHERE slug = :s"),
                           {"v": "[" + ",".join(f"{x:.5f}" for x in v) + "]", "s": slug})


# ---------------- ingestion ----------------
def _clean(rows: list[RawObservation], last_price: dict[str, float]) -> tuple[list[RawObservation], dict]:
    """Drop non-positive prices and typo-scale values (×5 / ÷5 away from the listing's robust reference price:
    the median of this batch, or the last stored price for small batches); dedupe per listing-day (last wins)."""
    stats = {"raw": len(rows), "invalid": 0, "typo": 0, "duplicates": 0}
    by_listing: dict[str, list[RawObservation]] = {}
    for o in rows:
        if not o.price or o.price <= 0:
            stats["invalid"] += 1
            continue
        by_listing.setdefault(o.listing_external_id, []).append(o)
    seen: dict[tuple, RawObservation] = {}
    for lid, obs in by_listing.items():
        prices = sorted(o.price for o in obs)
        ref = prices[len(prices) // 2] if len(prices) >= 3 else last_price.get(lid, prices[len(prices) // 2])
        for o in sorted(obs, key=lambda r: r.day):
            if o.price > ref * 5 or o.price < ref / 5:
                stats["typo"] += 1
                continue
            key = (lid, o.day)
            if key in seen:
                stats["duplicates"] += 1
            seen[key] = o
    return list(seen.values()), stats


def ingest(db: Session, source_row: MonitorSource, source: Source, since: date | None, until: date | None = None,
           matcher: Matcher | None = None, batch: int = 5000) -> dict:
    matcher = matcher or Matcher()
    sellers = {s.external_id: s for s in db.scalars(select(MonitorSeller).where(MonitorSeller.source_id == source_row.id))}
    listings = {l.external_id: l for l in db.scalars(select(MonitorListing).where(MonitorListing.source_id == source_row.id))}
    last_price: dict[str, float] = {}
    if listings:  # last known price per listing seeds the typo filter
        q = (select(MonitorPriceObservation.listing_id, MonitorPriceObservation.price)
             .distinct(MonitorPriceObservation.listing_id)
             .order_by(MonitorPriceObservation.listing_id, MonitorPriceObservation.observed_on.desc())) if db.bind.dialect.name == "postgresql" else None
        if q is not None:
            by_id = {l.id: k for k, l in listings.items()}
            last_price = {by_id[lid]: float(p) for lid, p in db.execute(q) if lid in by_id}
    rows, stats = _clean(list(source.fetch(since, until)), last_price)
    extracted: dict[str, tuple] = {}  # title → attributes (LLM calls are cached per distinct title)
    stats.update(matched=0, unmatched=0, rejected=0, new_listings=0)
    for o in rows:  # sellers first: listings reference them (flush order is not FK-sorted without relationships)
        if o.seller_external_id not in sellers:
            s = MonitorSeller(id=uuid.uuid4(), source_id=source_row.id, external_id=o.seller_external_id, name=o.seller_name,
                              region_code=o.region_code, kind=o.seller_kind)
            db.add(s)
            sellers[o.seller_external_id] = s
    db.flush()
    for o in rows:
        if o.listing_external_id not in listings:
            if o.title not in extracted:
                extracted[o.title] = extract_with_llm(o.title)
            attrs, how = extracted[o.title]
            m = matcher.match(o.title, attrs)
            l = MonitorListing(id=uuid.uuid4(), source_id=source_row.id, external_id=o.listing_external_id,
                               seller_id=sellers[o.seller_external_id].id, region_code=o.region_code, raw_title=o.title, url=o.url,
                               product_slug=m.product_slug, match_score=round(m.score, 4),
                               match_method=m.method if how == "rules" else f"{m.method}+{how}", match_status=m.status,
                               attrs={**m.attrs, "reason": m.reason, "candidates": m.candidates})
            db.add(l)
            listings[o.listing_external_id] = l
            stats["new_listings"] += 1
    db.flush()
    stats["matched"] = sum(1 for l in listings.values() if l.match_status == "matched")
    stats["unmatched"] = sum(1 for l in listings.values() if l.match_status == "unmatched")
    stats["rejected"] = sum(1 for l in listings.values() if l.match_status == "rejected")
    # upsert observations: replace any existing rows for the same listing-days
    payload = []
    for o in rows:
        l = listings[o.listing_external_id]
        payload.append({"listing_id": l.id, "observed_on": o.day, "seller_id": l.seller_id, "product_slug": l.product_slug,
                        "region_code": l.region_code, "price": round(o.price, 2),
                        "old_price": round(o.old_price, 2) if o.old_price else None, "currency": o.currency})
    if payload:
        days = sorted({p["observed_on"] for p in payload})
        ids = list({p["listing_id"] for p in payload})
        for i in range(0, len(ids), 1000):
            db.execute(delete(MonitorPriceObservation).where(MonitorPriceObservation.listing_id.in_(ids[i:i + 1000]),
                                                             MonitorPriceObservation.observed_on.between(days[0], days[-1])))
        for i in range(0, len(payload), batch):
            db.execute(insert(MonitorPriceObservation), payload[i:i + batch])
    stats["observations"] = len(payload)
    source_row.last_run_at, source_row.last_items, source_row.status, source_row.last_error = datetime.now(timezone.utc), len(payload), "ok", None
    db.flush()
    return stats


def rematch(db: Session, matcher: Matcher | None = None) -> int:
    """Re-run matching for every non-manual listing (after catalog or matcher changes)."""
    matcher = matcher or Matcher()
    n = 0
    for l in db.scalars(select(MonitorListing).where(MonitorListing.match_status != "manual")):
        m = matcher.match(l.raw_title)
        if m.product_slug != l.product_slug:
            n += 1
        l.product_slug, l.match_score, l.match_status, l.match_method = m.product_slug, round(m.score, 4), m.status, m.method
        l.attrs = {**m.attrs, "reason": m.reason, "candidates": m.candidates}
        db.execute(MonitorPriceObservation.__table__.update().where(MonitorPriceObservation.listing_id == l.id).values(product_slug=m.product_slug))
    db.flush()
    return n


# ---------------- aggregation ----------------
def load_observations(db: Session, since: date, product: str | None = None, region: str | None = None) -> pd.DataFrame:
    q = select(MonitorPriceObservation.observed_on, MonitorPriceObservation.listing_id, MonitorPriceObservation.seller_id,
               MonitorPriceObservation.product_slug, MonitorPriceObservation.region_code, MonitorPriceObservation.price,
               MonitorPriceObservation.old_price).where(MonitorPriceObservation.observed_on >= since, MonitorPriceObservation.product_slug.is_not(None))
    if product:
        q = q.where(MonitorPriceObservation.product_slug == product)
    if region:
        q = q.where(MonitorPriceObservation.region_code == region)
    df = pd.DataFrame(db.execute(q).all(), columns=["day", "listing_id", "seller_id", "product", "region", "price", "old_price"])
    if not df.empty:
        df["day"] = pd.to_datetime(df["day"])
        df["price"] = df["price"].astype(float)
        df["old_price"] = pd.to_numeric(df["old_price"], errors="coerce")
        df["seller_id"] = df["seller_id"].astype(str)
    return df


def rebuild_daily(db: Session, since: date) -> int:
    df = load_observations(db, since)
    db.execute(delete(MonitorDailyPrice).where(MonitorDailyPrice.day >= since))
    if df.empty:
        return 0
    # one price per seller per day (a seller may list the same product twice)
    per_seller = df.groupby(["product", "region", "day", "seller_id"], as_index=False)["price"].median()

    def agg(g):
        return pd.Series({"median": g["price"].median(), "p25": g["price"].quantile(0.25), "p75": g["price"].quantile(0.75),
                          "n_sellers": g["seller_id"].nunique()})

    regional = per_seller.groupby(["product", "region", "day"]).apply(agg, include_groups=False).reset_index()
    # national = median of regional medians (each region counts once, regardless of how many shops it has)
    national = regional.groupby(["product", "day"]).agg(median=("median", "median"), p25=("median", lambda s: s.quantile(0.25)),
                                                        p75=("median", lambda s: s.quantile(0.75)), n_sellers=("n_sellers", "sum")).reset_index()
    national["region"] = NATIONAL
    allr = pd.concat([regional, national], ignore_index=True)
    rows = [{"product_slug": r.product, "region_code": r.region, "day": r.day.date(), "median": round(float(r.median), 2),
             "p25": round(float(r.p25), 2), "p75": round(float(r.p75), 2), "n_sellers": int(r.n_sellers)} for r in allr.itertuples()]
    for i in range(0, len(rows), 5000):
        db.execute(insert(MonitorDailyPrice), rows[i:i + 5000])
    return len(rows)


def daily_frame(db: Session, since: date, region: str | None = None) -> pd.DataFrame:
    q = select(MonitorDailyPrice.product_slug, MonitorDailyPrice.region_code, MonitorDailyPrice.day, MonitorDailyPrice.median,
               MonitorDailyPrice.n_sellers).where(MonitorDailyPrice.day >= since)
    if region:
        q = q.where(MonitorDailyPrice.region_code == region)
    df = pd.DataFrame(db.execute(q).all(), columns=["product", "region", "day", "median", "n"])
    if not df.empty:
        df["day"] = pd.to_datetime(df["day"])
    return df


# ---------------- detection ----------------
def _seller_names(db: Session, ids) -> dict[str, str]:
    ids = [uuid.UUID(str(i)) for i in ids]
    return {str(s.id): s.name for s in db.scalars(select(MonitorSeller).where(MonitorSeller.id.in_(ids)))} if ids else {}


def detect(db: Session, as_of: date, use_prophet: bool = False) -> list[dict]:
    since = as_of - timedelta(days=130)
    obs = load_observations(db, since)
    daily = daily_frame(db, since)
    drafts: list[dict] = []
    if obs.empty or daily.empty:
        return drafts
    obs = obs[obs["day"] <= pd.Timestamp(as_of)]
    daily = daily[daily["day"] <= pd.Timestamp(as_of)]
    reg = daily[daily["region"] != NATIONAL]

    # 1 + 2. market spikes and coordinated rises
    for (prod, region), g in reg.groupby(["product", "region"]):
        series = g.set_index("day")["median"].asfreq("D")
        spike = detect_spike(series, use_prophet=use_prophet)
        m = obs[(obs["product"] == prod) & (obs["region"] == region)]
        wide = m.groupby(["day", "seller_id"])["price"].median().unstack()
        coord = detect_coordinated(wide) if wide.shape[1] >= 3 else None
        if coord:
            names = _seller_names(db, coord.sellers)
            ch = spike.change_pct if spike else coord.median_change_pct
            days = spike.days if spike else max(1, (pd.Timestamp(as_of) - coord.window_start).days)
            drafts.append({"kind": "coordinated", "severity": "critical", "product": prod, "region": region,
                           "window_start": coord.window_start.date(), "window_end": as_of, "change_pct": ch, "score": coord.mean_corr,
                           "sellers": coord.sellers,
                           "metrics": {"onsets": coord.onsets, "seller_change_pct": coord.sizes, "seller_names": names,
                                       "sync_spread_days": coord.sync_spread_days, "mean_return_corr": coord.mean_corr,
                                       "active_sellers": coord.active_sellers, "median_change_pct": coord.median_change_pct,
                                       **({"robust_z": spike.z, "expected": spike.expected, "excess_pct": spike.excess_pct,
                                           "baseline": spike.baseline_method} if spike else {})},
                           "facts": {"product": prod, "region": region, "change_pct": ch, "days": days, "sellers": len(coord.sellers),
                                     "sellers_change": coord.median_change_pct}})
        elif spike:
            drafts.append({"kind": "price_spike", "severity": spike.severity, "product": prod, "region": region,
                           "window_start": spike.window_start.date(), "window_end": as_of, "change_pct": spike.change_pct,
                           "score": spike.z, "sellers": [],
                           "metrics": {"robust_z": spike.z, "expected": spike.expected, "actual": spike.actual, "excess_pct": spike.excess_pct,
                                       "baseline": spike.baseline_method, "before": spike.metrics["before"]},
                           "facts": {"product": prod, "region": region, "change_pct": spike.change_pct, "days": spike.days,
                                     "excess_pct": spike.excess_pct}})

    # 3. seller outliers (Isolation Forest per product)
    med = reg.rename(columns={"median": "market_median"})[["product", "region", "day", "market_median"]]
    per_seller = obs.groupby(["product", "region", "day", "seller_id"], as_index=False)["price"].median()
    joined = per_seller.merge(med, on=["product", "region", "day"])
    flagged_markets = {(d["product"], d["region"]) for d in drafts if d["kind"] == "coordinated"}
    for prod, g in joined.groupby("product"):
        out = isolation_outliers(seller_features(g))
        for (seller, region), h in out.groupby(["seller_id", "region"]):
            if (prod, region) in flagged_markets or len(h) < 2:
                continue  # already explained by a market-wide case, or a one-day blip
            gap = float((np.exp(h["rel"].median()) - 1) * 100)
            name = _seller_names(db, [seller]).get(seller, "?")
            drafts.append({"kind": "seller_outlier", "severity": "warning" if abs(gap) >= 30 else "info", "product": prod, "region": region,
                           "window_start": h["day"].min().date(), "window_end": as_of, "change_pct": round(gap, 2),
                           "score": round(float(h["iso_score"].max()), 4), "sellers": [seller],
                           "metrics": {"gap_vs_market_pct": round(gap, 2), "days_flagged": int(len(h)), "seller_names": {seller: name},
                                       "iso_score": round(float(h["iso_score"].max()), 4)},
                           "facts": {"product": prod, "region": region, "gap": round(gap, 1), "seller_name": name}})

    # 4. fake discounts
    recent = obs[(obs["day"] > pd.Timestamp(as_of) - pd.Timedelta(days=3)) & obs["old_price"].notna()]
    for lid in recent["listing_id"].unique():
        lobs = obs[obs["listing_id"] == lid][["day", "price", "old_price"]]
        fd = detect_fake_discount(lobs)
        if fd:
            row = recent[recent["listing_id"] == lid].iloc[0]
            name = _seller_names(db, [row["seller_id"]]).get(row["seller_id"], "?")
            drafts.append({"kind": "fake_discount", "severity": "warning", "product": row["product"], "region": row["region"],
                           "window_start": (fd.raised_on or fd.discount_start).date(), "window_end": as_of, "change_pct": fd.real_pct,
                           "score": round(fd.claimed_pct - fd.real_pct, 2), "sellers": [row["seller_id"]], "listing_id": str(lid),
                           "metrics": {"claimed_pct": fd.claimed_pct, "real_pct": fd.real_pct, "reference_price": fd.reference_price,
                                       "was_price": fd.was_price, "price": fd.price, "raised_pct": fd.raised_pct,
                                       "raised_on": fd.raised_on.date().isoformat() if fd.raised_on is not None else None,
                                       "discount_start": fd.discount_start.date().isoformat(), "seller_names": {row["seller_id"]: name}},
                           "facts": {"product": row["product"], "region": row["region"], "claimed": fd.claimed_pct, "real": fd.real_pct,
                                     "raised": fd.raised_pct, "seller_name": name}})

    # 5. regional gaps (last 7 days)
    last7 = reg[reg["day"] > pd.Timestamp(as_of) - pd.Timedelta(days=7)]
    for prod, g in last7.groupby("product"):
        latest = g.groupby("region")["median"].median().to_dict()
        for region, gap in regional_gaps(latest).items():
            if any(d["product"] == prod and d["region"] == region for d in drafts):
                continue
            drafts.append({"kind": "regional_gap", "severity": "info", "product": prod, "region": region,
                           "window_start": as_of - timedelta(days=6), "window_end": as_of, "change_pct": gap, "score": gap, "sellers": [],
                           "metrics": {"gap_vs_national_pct": gap, "regional_median": round(latest[region], 2)},
                           "facts": {"product": prod, "region": region, "gap": gap}})
    return drafts


def _key(d: dict) -> str:
    who = d.get("listing_id") or (",".join(sorted(d["sellers"])) if d["kind"] == "seller_outlier" else "")
    return f"{d['kind']}:{d['product']}:{d['region']}:{who}"


def upsert_cases(db: Session, drafts: list[dict], as_of: date, notify: bool = True) -> dict:
    stats = {"new": 0, "updated": 0, "suppressed": 0, "notified": 0}
    next_no = (db.scalar(select(func.max(MonitorCase.number))) or 0) + 1
    for d in drafts:
        key = _key(d)
        existing = db.scalar(select(MonitorCase).where(MonitorCase.dedupe_key == key).order_by(MonitorCase.detected_at.desc()).limit(1))
        if existing and existing.window_end >= as_of - timedelta(days=21):
            if existing.status in ("closed", "false_positive") and abs((d["change_pct"] or 0) - (existing.change_pct or 0)) < 5:
                stats["suppressed"] += 1  # respect the regulator's decision unless the situation worsened
                continue
            if existing.status in ("open", "investigating"):
                existing.window_end, existing.change_pct, existing.score = d["window_end"], d["change_pct"], d["score"]
                existing.metrics, existing.seller_ids = d["metrics"], d["sellers"]
                if {"critical": 3, "warning": 2, "info": 1}[d["severity"]] > {"critical": 3, "warning": 2, "info": 1}[existing.severity]:
                    existing.severity = d["severity"]
                stats["updated"] += 1
                continue
        texts, by = alerts.write(d["kind"], d["facts"])
        c = MonitorCase(id=uuid.uuid4(), number=next_no, dedupe_key=key, kind=d["kind"], severity=d["severity"], status="open",
                        product_slug=d["product"], region_code=d["region"], window_start=d["window_start"], window_end=d["window_end"],
                        change_pct=d["change_pct"], score=d["score"], metrics=d["metrics"], seller_ids=d["sellers"], written_by=by,
                        notes=[], notified_channels=[], **texts)
        db.add(c)
        db.flush()
        next_no += 1
        stats["new"] += 1
        if notify and alerts.notify(db, c):
            stats["notified"] += 1
    return stats


def run_pipeline(db: Session, sources: list[tuple[MonitorSource, Source]], since: date | None = None, as_of: date | None = None,
                 notify: bool = True) -> MonitorRun:
    run = MonitorRun(id=uuid.uuid4(), stats={})
    db.add(run)
    db.flush()
    as_of = as_of or date.today()
    matcher = Matcher()
    try:
        ensure_reference(db, matcher)
        stats: dict = {"sources": {}}
        for row, src in sources:
            row.status = "running"
            try:
                stats["sources"][row.id] = ingest(db, row, src, since, as_of, matcher)
            except Exception as e:  # noqa: BLE001 — one broken source must not stop the others
                row.status, row.last_error = ("blocked" if "robots" in str(e).lower() else "error"), str(e)[:2000]
                stats["sources"][row.id] = {"error": str(e)[:300]}
        stats["daily_rows"] = rebuild_daily(db, min(since, as_of - timedelta(days=200)) if since else as_of - timedelta(days=200))
        drafts = detect(db, as_of)
        stats["detections"] = defaultdict(int)
        for d in drafts:
            stats["detections"][d["kind"]] += 1
        stats["detections"] = dict(stats["detections"])
        stats["cases"] = upsert_cases(db, drafts, as_of, notify)
        run.status, run.stats = "ok", stats
    except Exception as e:  # noqa: BLE001
        log.exception("monitor pipeline failed")
        run.status, run.error = "error", str(e)[:4000]
    run.finished_at = datetime.now(timezone.utc)
    db.flush()
    return run
