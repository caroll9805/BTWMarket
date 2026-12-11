"""BTWMarket Monitor API (/api/monitor). Regulators and admins only, except the aggregate public stats."""
from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, Field
from sqlalchemy import case as sql_case, func, or_, select
from sqlalchemy.orm import Session

from ..api.deps import Ctx, require_perm
from ..core import get_db
from ..services import audit
from . import exports, service
from .analytics.index import change
from .matching.matcher import Matcher
from .models import (MonitorCase, MonitorListing, MonitorPriceObservation, MonitorProduct, MonitorRegion, MonitorRun, MonitorSeller,
                     MonitorSource)
from .pipeline import NATIONAL

router = APIRouter(prefix="/api/monitor", tags=["monitor"])
public = APIRouter(prefix="/api/monitor/public", tags=["monitor"])

view = require_perm("monitor.view")
edit_cases = require_perm("monitor.cases")
admin = require_perm("monitor.admin")

Lang = Literal["uz", "ru", "en"]
Kind = Literal["price_spike", "coordinated", "seller_outlier", "fake_discount", "regional_gap"]
Severity = Literal["critical", "warning", "info"]
Status = Literal["open", "investigating", "closed", "false_positive"]


# ---------------- schemas ----------------
class Names(BaseModel):
    name_uz: str
    name_ru: str
    name_en: str


class ProductOut(Names):
    slug: str
    category: str
    size_value: float
    size_unit: str
    basket_qty: float | None = None


class ProductRow(ProductOut):
    price: float
    change_7d: float | None
    change_30d: float | None
    sellers: int
    spark: list[float]
    status: Literal["ok", "critical", "warning", "info"]


class RegionRow(Names):
    code: str
    short: str
    col: int
    row: int
    price: float | None
    gap_pct: float | None
    change_30d: float | None
    sellers: int
    status: Literal["ok", "critical", "warning", "info"]


class IndexPoint(BaseModel):
    day: date
    value: float


class IndexWeight(BaseModel):
    slug: str
    weight: float
    relative: float | None  # latest p_t / p_0 × 100


class IndexOut(BaseModel):
    region: str
    base_day: date
    last_day: date
    value: float
    change_7d: float | None
    change_30d: float | None
    series: list[IndexPoint]
    weights: list[IndexWeight]


class RegionIndex(BaseModel):
    code: str
    value: float
    change_30d: float | None


class SeriesPoint(BaseModel):
    day: date
    median: float
    p25: float
    p75: float
    n: int


class ProductDetail(BaseModel):
    product: ProductOut
    region: str
    series: list[SeriesPoint]
    regions: list[RegionRow]


class CaseOut(BaseModel):
    id: uuid.UUID
    number: int
    kind: Kind
    severity: Severity
    status: Status
    product: Names
    product_slug: str
    region_code: str | None
    detected_at: datetime
    window_start: date
    window_end: date
    change_pct: float | None
    score: float | None
    title_uz: str
    title_ru: str
    title_en: str
    summary_uz: str
    summary_ru: str
    summary_en: str
    written_by: str
    notified_channels: list[str]
    seller_count: int


class Note(BaseModel):
    at: str
    user: str
    text: str
    status: str | None = None


class SellerPoint(BaseModel):
    day: date
    price: float
    old_price: float | None


class SellerSeries(BaseModel):
    seller_id: str
    name: str
    flagged: bool
    points: list[SellerPoint]


class CaseDetail(CaseOut):
    metrics: dict
    notes: list[Note]
    market: list[SeriesPoint]
    national: list[SeriesPoint]
    sellers: list[SellerSeries]


class CasePatch(BaseModel):
    status: Status | None = None
    note: str | None = Field(default=None, max_length=2000)


class CaseCounts(BaseModel):
    open: int
    critical: int
    warning: int
    info: int
    new_7d: int


class Overview(BaseModel):
    last_update: date | None
    index: IndexOut | None
    counts: CaseCounts
    sellers: int
    listings: int
    observations: int
    regions: int
    products: int
    latest_cases: list[CaseOut]


class PublicStats(BaseModel):
    last_update: date | None
    index_value: float | None
    index_change_30d: float | None
    products: int
    regions: int
    sellers: int
    observations: int
    open_cases: int


class MatchIn(BaseModel):
    title: str = Field(min_length=2, max_length=300)


class MatchCandidate(BaseModel):
    slug: str
    score: float
    cosine: float
    fuzzy: float
    attr: float
    reject: str | None


class MatchOut(BaseModel):
    product_slug: str | None
    score: float
    status: str
    method: str
    reason: str
    normalized: str
    attrs: dict
    candidates: list[MatchCandidate]


class ListingOut(BaseModel):
    id: uuid.UUID
    raw_title: str
    seller: str
    region_code: str | None
    product_slug: str | None
    match_status: str
    match_score: float | None
    reason: str | None


class ListingPatch(BaseModel):
    product_slug: str | None


class SourceOut(BaseModel):
    id: str
    name: str
    kind: str
    enabled: bool
    base_url: str | None
    status: str
    last_run_at: datetime | None
    last_items: int
    last_error: str | None
    min_interval_s: float
    config: dict


class SourcePatch(BaseModel):
    enabled: bool | None = None
    base_url: str | None = Field(default=None, max_length=500)
    config: dict | None = None
    min_interval_s: float | None = Field(default=None, ge=1, le=120)


class RunStart(BaseModel):
    queued: bool
    task_id: str | None = None
    run_id: uuid.UUID | None = None
    status: str | None = None


class RunOut(BaseModel):
    id: uuid.UUID
    started_at: datetime
    finished_at: datetime | None
    status: str
    stats: dict
    error: str | None


# ---------------- helpers ----------------
def _case_out(c: MonitorCase) -> dict:
    p = service.product_meta(c.product_slug)
    return {**{k: getattr(c, k) for k in ("id", "number", "kind", "severity", "status", "product_slug", "region_code", "detected_at",
                                          "window_start", "window_end", "change_pct", "score", "title_uz", "title_ru", "title_en",
                                          "summary_uz", "summary_ru", "summary_en", "written_by")},
            "product": p, "notified_channels": c.notified_channels or [], "seller_count": len(c.seller_ids or [])}


def _series(db, region, since, product):
    df = service.daily(db, region, since, product).sort_values("day") if since else None
    if df is None or df.empty:
        return []
    return [{"day": d.date(), "median": m, "p25": a, "p75": b, "n": int(n)} for d, m, a, b, n in zip(df["day"], df["median"], df["p25"], df["p75"], df["n"])]


def _index_out(region: str, idx) -> dict:
    s = idx.series.dropna()
    last = idx.relatives.ffill().iloc[-1]
    return {"region": region, "base_day": idx.base_day.date(), "last_day": s.index[-1].date(), "value": round(float(s.iloc[-1]), 2),
            "change_7d": _r(change(s, 7)), "change_30d": _r(change(s, 30)),
            "series": [{"day": d.date(), "value": round(float(v), 3)} for d, v in s.items()],
            "weights": [{"slug": k, "weight": float(w), "relative": round(float(last[k]), 2) if last[k] == last[k] else None}
                        for k, w in idx.weights.sort_values(ascending=False).items()]}


def _r(v):
    return round(v, 2) if v is not None else None


def _get_case(db: Session, case_id: str) -> MonitorCase:
    try:
        c = db.get(MonitorCase, uuid.UUID(case_id))
    except ValueError:
        c = None
    if not c:
        raise HTTPException(404, "Case not found")
    return c


SEV_ORDER = sql_case({"critical": 0, "warning": 1, "info": 2}, value=MonitorCase.severity, else_=3)
STATUS_ORDER = sql_case({"open": 0, "investigating": 0, "closed": 1, "false_positive": 1}, value=MonitorCase.status, else_=2)


def _counts(db: Session) -> dict:
    open_q = select(MonitorCase.severity, func.count()).where(MonitorCase.status.in_(("open", "investigating"))).group_by(MonitorCase.severity)
    by = dict(db.execute(open_q).all())
    week = datetime.now(timezone.utc) - timedelta(days=7)
    return {"open": sum(by.values()), "critical": by.get("critical", 0), "warning": by.get("warning", 0), "info": by.get("info", 0),
            "new_7d": db.scalar(select(func.count()).select_from(MonitorCase).where(MonitorCase.detected_at >= week)) or 0}


# ---------------- public ----------------
@public.get("/stats", response_model=PublicStats)
def public_stats(db: Session = Depends(get_db)):
    """Aggregates only — safe for the landing page. No case details, no seller names."""
    idx = service.basket_index(db)
    return {"last_update": service.last_day(db), "index_value": round(float(idx.series.iloc[-1]), 2) if idx else None,
            "index_change_30d": _r(change(idx.series, 30)) if idx else None,
            "products": db.scalar(select(func.count()).select_from(MonitorProduct)) or 0,
            "regions": db.scalar(select(func.count()).select_from(MonitorRegion)) or 0,
            "sellers": db.scalar(select(func.count()).select_from(MonitorSeller)) or 0,
            "observations": db.scalar(select(func.count()).select_from(MonitorPriceObservation)) or 0,
            "open_cases": _counts(db)["open"]}


# ---------------- dashboard ----------------
@router.get("/overview", response_model=Overview)
def overview(c: Ctx = Depends(view), db: Session = Depends(get_db)):
    idx = service.basket_index(db)
    latest = db.scalars(select(MonitorCase).where(MonitorCase.status.in_(("open", "investigating")))
                        .order_by(SEV_ORDER, MonitorCase.detected_at.desc(), MonitorCase.number.desc()).limit(6))
    return {"last_update": service.last_day(db), "index": _index_out(NATIONAL, idx) if idx else None, "counts": _counts(db),
            "sellers": db.scalar(select(func.count()).select_from(MonitorSeller)) or 0,
            "listings": db.scalar(select(func.count()).select_from(MonitorListing).where(MonitorListing.match_status == "matched")) or 0,
            "observations": db.scalar(select(func.count()).select_from(MonitorPriceObservation)) or 0,
            "regions": db.scalar(select(func.count()).select_from(MonitorRegion)) or 0,
            "products": db.scalar(select(func.count()).select_from(MonitorProduct)) or 0,
            "latest_cases": [_case_out(x) for x in latest]}


@router.get("/index", response_model=IndexOut)
def index(region: str = Query(NATIONAL, max_length=10), days: int = Query(180, ge=14, le=730), c: Ctx = Depends(view), db: Session = Depends(get_db)):
    idx = service.basket_index(db, region, days)
    if not idx:
        raise HTTPException(404, "No data")
    return _index_out(region, idx)


@router.get("/index/regions", response_model=list[RegionIndex])
def index_by_region(c: Ctx = Depends(view), db: Session = Depends(get_db)):
    out = []
    for r in db.scalars(select(MonitorRegion)):
        idx = service.basket_index(db, r.code, 120)
        if idx:
            out.append({"code": r.code, "value": round(float(idx.series.iloc[-1]), 2), "change_30d": _r(change(idx.series, 30))})
    return out


@router.get("/products", response_model=list[ProductRow])
def products(region: str = Query(NATIONAL, max_length=10), c: Ctx = Depends(view), db: Session = Depends(get_db)):
    return service.product_rows(db, region)


@router.get("/products/{slug}", response_model=ProductDetail)
def product(slug: str, region: str = Query(NATIONAL, max_length=10), days: int = Query(180, ge=14, le=730), c: Ctx = Depends(view),
            db: Session = Depends(get_db)):
    if not db.get(MonitorProduct, slug):
        raise HTTPException(404, "Product not found")
    return service.product_detail(db, slug, region, days)


@router.get("/regions", response_model=list[RegionRow])
def regions(product: str = Query("flour-premium-50kg"), c: Ctx = Depends(view), db: Session = Depends(get_db)):
    if not db.get(MonitorProduct, product):
        raise HTTPException(404, "Product not found")
    return service.region_rows(db, product)


# ---------------- cases ----------------
@router.get("/cases", response_model=list[CaseOut])
def cases(status: list[Status] | None = Query(None), severity: list[Severity] | None = Query(None), kind: list[Kind] | None = Query(None),
          product: str | None = None, region: str | None = None, q: str | None = Query(None, max_length=100),
          limit: int = Query(200, ge=1, le=1000), c: Ctx = Depends(view), db: Session = Depends(get_db)):
    stmt = select(MonitorCase)
    if status:
        stmt = stmt.where(MonitorCase.status.in_(status))
    if severity:
        stmt = stmt.where(MonitorCase.severity.in_(severity))
    if kind:
        stmt = stmt.where(MonitorCase.kind.in_(kind))
    if product:
        stmt = stmt.where(MonitorCase.product_slug == product)
    if region:
        stmt = stmt.where(MonitorCase.region_code == region)
    if q:
        like = f"%{q}%"
        stmt = stmt.where(or_(MonitorCase.title_uz.ilike(like), MonitorCase.title_ru.ilike(like), MonitorCase.title_en.ilike(like)))
    rows = db.scalars(stmt.order_by(STATUS_ORDER, SEV_ORDER, MonitorCase.detected_at.desc(), MonitorCase.number.desc()).limit(limit)).all()
    return [_case_out(x) for x in rows]


@router.get("/cases/{case_id}", response_model=CaseDetail)
def case(case_id: str, c: Ctx = Depends(view), db: Session = Depends(get_db)):
    x = _get_case(db, case_id)
    since = x.window_start - timedelta(days=60)
    region = x.region_code or NATIONAL
    return {**_case_out(x), "metrics": x.metrics or {}, "notes": x.notes or [],
            "market": _series(db, region, since, x.product_slug), "national": _series(db, NATIONAL, since, x.product_slug),
            "sellers": service.seller_series(db, x.product_slug, region, since, x.seller_ids) if x.region_code else []}


@router.patch("/cases/{case_id}", response_model=CaseDetail)
def update_case(case_id: str, body: CasePatch, c: Ctx = Depends(edit_cases), db: Session = Depends(get_db)):
    x = _get_case(db, case_id)
    if body.status is None and not body.note:
        raise HTTPException(422, "Nothing to update")
    note = {"at": datetime.now(timezone.utc).isoformat(), "user": c.user.full_name or c.user.email, "text": body.note or ""}
    if body.status and body.status != x.status:
        note["status"] = body.status
        x.status = body.status
        if body.status == "investigating" and not x.assignee_id:
            x.assignee_id = c.user.id
    x.notes = [*(x.notes or []), note]
    audit(db, "monitor.case.update", "monitor_case", x.id, None, c.user.id, data=body.model_dump())
    db.commit()
    return case(case_id, c, db)


@router.get("/cases/{case_id}/report.pdf", response_class=Response, responses={200: {"content": {"application/pdf": {}}}})
def case_pdf(case_id: str, lang: Lang = "uz", c: Ctx = Depends(view), db: Session = Depends(get_db)):
    x = _get_case(db, case_id)
    since = x.window_start - timedelta(days=45)
    region = x.region_code or NATIONAL
    market = [{"day": p["day"].isoformat(), "median": p["median"]} for p in _series(db, region, since, x.product_slug)]
    sellers = service.seller_series(db, x.product_slug, region, since, x.seller_ids) if x.region_code else []
    pdf = exports.case_pdf(x, market, sellers, lang)
    return Response(pdf, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="MON-{x.number:04d}.pdf"'})


XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


@router.get("/reports/cases.xlsx", response_class=Response, responses={200: {"content": {XLSX: {}}}})
def cases_xlsx(lang: Lang = "uz", status: list[Status] | None = Query(None), c: Ctx = Depends(view), db: Session = Depends(get_db)):
    stmt = select(MonitorCase).order_by(MonitorCase.number.desc())
    if status:
        stmt = stmt.where(MonitorCase.status.in_(status))
    data = exports.cases_xlsx(db.scalars(stmt).all(), lang)
    return Response(data, media_type=XLSX, headers={"Content-Disposition": f'attachment; filename="btwmarket-cases-{date.today()}.xlsx"'})


@router.get("/reports/index.xlsx", response_class=Response, responses={200: {"content": {XLSX: {}}}})
def index_xlsx(lang: Lang = "uz", region: str = Query(NATIONAL, max_length=10), c: Ctx = Depends(view), db: Session = Depends(get_db)):
    idx = service.basket_index(db, region, 365)
    if not idx:
        raise HTTPException(404, "No data")
    data = exports.index_xlsx(idx, service.product_rows(db, region), lang)
    return Response(data, media_type=XLSX, headers={"Content-Disposition": f'attachment; filename="btwmarket-index-{region}-{date.today()}.xlsx"'})


# ---------------- matching ----------------
_matcher: Matcher | None = None


@router.post("/match", response_model=MatchOut)
def match(body: MatchIn, c: Ctx = Depends(view)):
    global _matcher
    from .matching.normalize import normalize

    _matcher = _matcher or Matcher()
    r = _matcher.match(body.title)
    return {"product_slug": r.product_slug, "score": r.score, "status": r.status, "method": r.method, "reason": r.reason,
            "normalized": normalize(body.title), "attrs": r.attrs, "candidates": r.candidates}


@router.get("/listings", response_model=list[ListingOut])
def listings(status: Literal["matched", "unmatched", "rejected", "manual"] = "rejected", limit: int = Query(100, le=500),
             c: Ctx = Depends(view), db: Session = Depends(get_db)):
    rows = db.execute(select(MonitorListing, MonitorSeller.name).join(MonitorSeller, MonitorSeller.id == MonitorListing.seller_id)
                      .where(MonitorListing.match_status == status).order_by(MonitorListing.raw_title).limit(limit)).all()
    return [{"id": l.id, "raw_title": l.raw_title, "seller": name, "region_code": l.region_code, "product_slug": l.product_slug,
             "match_status": l.match_status, "match_score": l.match_score, "reason": (l.attrs or {}).get("reason")} for l, name in rows]


@router.patch("/listings/{listing_id}", response_model=ListingOut)
def set_listing(listing_id: uuid.UUID, body: ListingPatch, c: Ctx = Depends(admin), db: Session = Depends(get_db)):
    l = db.get(MonitorListing, listing_id)
    if not l:
        raise HTTPException(404, "Listing not found")
    if body.product_slug and not db.get(MonitorProduct, body.product_slug):
        raise HTTPException(422, "Unknown product")
    l.product_slug, l.match_status, l.match_method = body.product_slug, "manual", "manual"
    db.execute(MonitorPriceObservation.__table__.update().where(MonitorPriceObservation.listing_id == l.id).values(product_slug=body.product_slug))
    audit(db, "monitor.listing.match", "monitor_listing", l.id, None, c.user.id, data=body.model_dump())
    db.commit()
    seller = db.get(MonitorSeller, l.seller_id)
    return {"id": l.id, "raw_title": l.raw_title, "seller": seller.name if seller else "", "region_code": l.region_code,
            "product_slug": l.product_slug, "match_status": l.match_status, "match_score": l.match_score, "reason": "manual"}


# ---------------- admin: sources & runs ----------------
@router.get("/sources", response_model=list[SourceOut])
def sources(c: Ctx = Depends(admin), db: Session = Depends(get_db)):
    return db.scalars(select(MonitorSource).order_by(MonitorSource.id)).all()


@router.patch("/sources/{source_id}", response_model=SourceOut)
def update_source(source_id: str, body: SourcePatch, c: Ctx = Depends(admin), db: Session = Depends(get_db)):
    s = db.get(MonitorSource, source_id)
    if not s:
        raise HTTPException(404, "Source not found")
    for k, v in body.model_dump(exclude_none=True).items():
        setattr(s, k, v)
    audit(db, "monitor.source.update", "monitor_source", None, None, c.user.id, data={"id": source_id, **body.model_dump(exclude_none=True)})
    db.commit()
    return s


@router.get("/runs", response_model=list[RunOut])
def runs(limit: int = Query(10, le=50), c: Ctx = Depends(admin), db: Session = Depends(get_db)):
    return db.scalars(select(MonitorRun).order_by(MonitorRun.started_at.desc()).limit(limit)).all()


@router.post("/runs", response_model=RunStart)
def start_run(c: Ctx = Depends(admin), db: Session = Depends(get_db)):
    """Queue a refresh on the worker; runs inline when no worker is reachable (development)."""
    try:
        from ..workers.tasks import monitor_refresh

        res = monitor_refresh.apply_async(retry=False, ignore_result=True)
        return {"queued": True, "task_id": res.id}
    except Exception:  # noqa: BLE001
        from .seed import refresh

        run = refresh(db)
        db.commit()
        return {"queued": False, "run_id": run.id if run else None, "status": run.status if run else None}
