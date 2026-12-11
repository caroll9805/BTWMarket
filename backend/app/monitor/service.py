"""Read models for the Monitor API (pandas over the daily aggregate table)."""
from __future__ import annotations

import uuid
from datetime import date, timedelta

import pandas as pd
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .analytics.index import change, laspeyres
from .catalog import PRODUCT_BY_SLUG
from .models import MonitorCase, MonitorDailyPrice, MonitorPriceObservation, MonitorProduct, MonitorRegion, MonitorSeller
from .pipeline import NATIONAL

SEV_RANK = {"critical": 3, "warning": 2, "info": 1}


def last_day(db: Session) -> date | None:
    return db.scalar(select(func.max(MonitorDailyPrice.day)))


def daily(db: Session, region: str, since: date, product: str | None = None) -> pd.DataFrame:
    q = select(MonitorDailyPrice.product_slug, MonitorDailyPrice.day, MonitorDailyPrice.median, MonitorDailyPrice.p25,
               MonitorDailyPrice.p75, MonitorDailyPrice.n_sellers).where(MonitorDailyPrice.region_code == region, MonitorDailyPrice.day >= since)
    if product:
        q = q.where(MonitorDailyPrice.product_slug == product)
    df = pd.DataFrame(db.execute(q).all(), columns=["product", "day", "median", "p25", "p75", "n"])
    if not df.empty:
        df["day"] = pd.to_datetime(df["day"])
    return df


def basket_index(db: Session, region: str = NATIONAL, days: int = 180):
    end = last_day(db)
    if not end:
        return None
    df = daily(db, region, end - timedelta(days=days - 1))
    if df.empty:
        return None
    wide = df.pivot(index="day", columns="product", values="median").asfreq("D")
    qty = {p.slug: p.basket_qty for p in db.scalars(select(MonitorProduct))}
    return laspeyres(wide, qty)


def open_case_severity(db: Session, region: str | None = None) -> dict[tuple[str, str | None], str]:
    q = select(MonitorCase.product_slug, MonitorCase.region_code, MonitorCase.severity).where(MonitorCase.status.in_(("open", "investigating")))
    out: dict = {}
    for slug, reg, sev in db.execute(q):
        for key in ((slug, reg), (slug, None)):
            if SEV_RANK[sev] > SEV_RANK.get(out.get(key, ""), 0):
                out[key] = sev
    return out


def product_rows(db: Session, region: str = NATIONAL, lang_region_filter: bool = False) -> list[dict]:
    end = last_day(db)
    if not end:
        return []
    df = daily(db, region, end - timedelta(days=60))
    sev = open_case_severity(db)
    rows = []
    order = {slug: i for i, slug in enumerate(PRODUCT_BY_SLUG)}  # catalog order: food, medicine, construction
    for p in sorted(db.scalars(select(MonitorProduct)), key=lambda x: order.get(x.slug, 99)):
        g = df[df["product"] == p.slug].set_index("day").sort_index()
        if g.empty:
            continue
        s = g["median"].asfreq("D").ffill()
        rows.append({
            "slug": p.slug, "name_uz": p.name_uz, "name_ru": p.name_ru, "name_en": p.name_en, "category": p.category,
            "size_value": p.size_value, "size_unit": p.size_unit,
            "price": round(float(s.iloc[-1]), 2), "change_7d": _r(change(s, 7)), "change_30d": _r(change(s, 30)),
            "sellers": int(g["n"].iloc[-1]), "spark": [round(float(v), 2) for v in s.tail(30).tolist()],
            "status": sev.get((p.slug, None if region == NATIONAL else region)) or "ok",
        })
    return rows


def region_rows(db: Session, product: str) -> list[dict]:
    end = last_day(db)
    regions = list(db.scalars(select(MonitorRegion)))
    if not end:
        return []
    q = select(MonitorDailyPrice.region_code, MonitorDailyPrice.day, MonitorDailyPrice.median, MonitorDailyPrice.n_sellers).where(
        MonitorDailyPrice.product_slug == product, MonitorDailyPrice.day > end - timedelta(days=31))
    df = pd.DataFrame(db.execute(q).all(), columns=["region", "day", "median", "n"])
    df["day"] = pd.to_datetime(df["day"])
    recent = df[df["day"] > pd.Timestamp(end) - pd.Timedelta(days=7)]
    nat = recent[recent["region"] == NATIONAL]["median"].median()
    sev = open_case_severity(db)
    out = []
    for r in regions:
        g = df[df["region"] == r.code].set_index("day").sort_index()
        cur = recent[recent["region"] == r.code]["median"].median()
        out.append({"code": r.code, "name_uz": r.name_uz, "name_ru": r.name_ru, "name_en": r.name_en, "short": r.short,
                    "col": r.tile_col, "row": r.tile_row,
                    "price": round(float(cur), 2) if cur == cur else None,
                    "gap_pct": round(float((cur / nat - 1) * 100), 2) if cur == cur and nat == nat and nat else None,
                    "change_30d": _r(change(g["median"].asfreq("D").ffill(), 30)) if not g.empty else None,
                    "sellers": int(g["n"].iloc[-1]) if not g.empty else 0,
                    "status": sev.get((product, r.code)) or "ok"})
    return out


def product_detail(db: Session, slug: str, region: str = NATIONAL, days: int = 180) -> dict:
    end = last_day(db)
    p = db.get(MonitorProduct, slug)
    df = daily(db, region, end - timedelta(days=days - 1), slug).sort_values("day")
    series = [{"day": d.date().isoformat(), "median": round(m, 2), "p25": round(a, 2), "p75": round(b, 2), "n": int(n)}
              for d, m, a, b, n in zip(df["day"], df["median"], df["p25"], df["p75"], df["n"])]
    return {"product": _product(p), "region": region, "series": series, "regions": region_rows(db, slug)}


def seller_series(db: Session, product: str, region: str, since: date, seller_ids: list[str] | None = None) -> list[dict]:
    q = select(MonitorPriceObservation.seller_id, MonitorPriceObservation.observed_on, MonitorPriceObservation.price,
               MonitorPriceObservation.old_price).where(
        MonitorPriceObservation.product_slug == product, MonitorPriceObservation.region_code == region,
        MonitorPriceObservation.observed_on >= since)
    df = pd.DataFrame(db.execute(q).all(), columns=["seller", "day", "price", "old"])
    if df.empty:
        return []
    df["seller"] = df["seller"].astype(str)
    ids = [uuid.UUID(x) for x in df["seller"].unique().tolist()]
    names = {str(s.id): s.name for s in db.scalars(select(MonitorSeller).where(MonitorSeller.id.in_(ids)))}
    flagged = set(seller_ids or [])
    out = []
    for sid, g in df.groupby("seller"):
        g = g.groupby("day", as_index=False).agg(price=("price", "median"), old=("old", "max")).sort_values("day")
        out.append({"seller_id": sid, "name": names.get(sid, "?"), "flagged": sid in flagged,
                    "points": [{"day": d.isoformat(), "price": float(p), "old_price": float(o) if o == o and o is not None else None}
                               for d, p, o in zip(g["day"], g["price"], g["old"])]})
    out.sort(key=lambda s: (not s["flagged"], s["name"]))
    return out


def _product(p: MonitorProduct) -> dict:
    return {"slug": p.slug, "name_uz": p.name_uz, "name_ru": p.name_ru, "name_en": p.name_en, "category": p.category,
            "size_value": p.size_value, "size_unit": p.size_unit, "basket_qty": p.basket_qty}


def _r(v):
    return round(v, 2) if v is not None else None


def product_meta(slug: str) -> dict:
    p = PRODUCT_BY_SLUG[slug]
    return {"slug": p.slug, "name_uz": p.name_uz, "name_ru": p.name_ru, "name_en": p.name_en}
