"""Buyer workspace read models for the new web app: dashboard, enriched request list, orders, organization settings.

Money is Decimal end to end; amounts in other currencies are converted at stored exchange rates and the
original currency is kept. Savings = (first quoted unit price − agreed unit price) × quantity, per supplier
conversation; "realized" savings come from selected offers, "in negotiation" from the best current offer.
"""
from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core import get_db
from ..domain.money import Money, MoneyError
from ..domain.specs import ProcurementBrief as BriefDC
from ..models import tables as T
from ..services import audit, latest_brief, rate_table
from .deps import Ctx, buyer, buyer_approver

router = APIRouter(prefix="/api/buyer", tags=["buyer"])

ACTIVE = {"requirements_approved", "sourcing", "supplier_contacted", "negotiation", "quotations_received", "awaiting_buyer_selection"}
ORDER_STATES = {"contract_preparation", "awaiting_signature", "awaiting_payment", "payment_confirmed", "production", "ready_for_shipment",
                "in_transit", "customs_processing", "out_for_delivery", "delivered", "inspection", "completed", "disputed", "refunded"}


# ---------------- schemas ----------------
class OfferBrief(BaseModel):
    quotation_id: str | None
    supplier: str
    country: str | None
    unit_price: str | None
    currency: str | None
    first_price: str | None
    savings_percent: float | None
    status: str


class RequestRow(BaseModel):
    id: str
    status: str
    product: str
    quantity: int
    unit: str
    city: str | None
    needed_by: str | None
    created_at: str | None
    suppliers: int
    offers: int
    open_questions: int
    drafts_to_approve: int
    best: OfferBrief | None
    savings_uzs: str | None  # (first − current best) × qty, in the request currency
    currency: str


class SavingsPoint(BaseModel):
    month: str
    amount: str


class PriceAlert(BaseModel):
    slug: str
    name_uz: str
    name_ru: str
    name_en: str
    price: float
    change_7d: float
    direction: str  # up | down


class Dashboard(BaseModel):
    currency: str
    saved_total: str  # realized savings on selected offers
    saved_in_negotiation: str  # current best vs first quotes, still open
    saved_series: list[SavingsPoint]
    active_requests: int
    awaiting_selection: int
    drafts: int
    open_questions: int
    drafts_to_approve: int
    orders_in_progress: int
    requests: list[RequestRow]
    price_alerts: list[PriceAlert]


class OrderRow(BaseModel):
    id: str
    status: str
    product: str
    quantity: int
    unit: str
    supplier: str
    country: str | None
    unit_price: str
    currency: str
    total: str
    saved: str | None
    saved_percent: float | None
    selected_at: str | None
    eta: str | None


class OrgIn(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    tax_id: str | None = Field(default=None, max_length=50)
    default_currency: str = Field(default="UZS", pattern="^(UZS|USD|EUR)$")
    country: str = Field(default="UZ", pattern="^[A-Z]{2}$")


class OrgOut(OrgIn):
    id: str
    kind: str


# ---------------- helpers ----------------
def _brief(db, r) -> BriefDC:
    return BriefDC.from_dict(latest_brief(db, r).data)


def _to(rates, amount: Decimal, cur: str, target: str) -> Decimal | None:
    if cur == target:
        return amount
    try:
        return rates.convert(Money(amount, cur), target)[0].amount
    except (MoneyError, KeyError, ValueError):
        return None


def _offers(db, r) -> list[tuple[T.SupplierConversation, T.Supplier, list[T.Quotation]]]:
    out = []
    for cv in db.scalars(select(T.SupplierConversation).where(T.SupplierConversation.request_id == r.id)):
        qs = [q for q in db.scalars(select(T.Quotation).where(T.Quotation.conversation_id == cv.id).order_by(T.Quotation.version)) if q.unit_price is not None]
        out.append((cv, db.get(T.Supplier, cv.supplier_id), qs))
    return out


def _row(db, r: T.ProcurementRequest, rates) -> tuple[dict, Decimal, Decimal]:
    """Returns (row, realized savings, open savings) in the request's currency."""
    b = _brief(db, r)
    offers = _offers(db, r)
    best, best_val, open_save, realized = None, None, Decimal(0), Decimal(0)
    for cv, s, qs in offers:
        if not qs:
            continue
        first, cur = qs[0], qs[-1]
        sel = next((q for q in qs if q.status == "selected"), None)
        cur = sel or cur
        save = None
        if first.currency == cur.currency and first.unit_price:
            delta = (Decimal(first.unit_price) - Decimal(cur.unit_price)) * b.quantity
            save = _to(rates, delta, cur.currency, r.target_currency)
            if save is not None:
                if sel:
                    realized += save
                elif r.status in ACTIVE:
                    open_save = max(open_save, save)
        val = _to(rates, Decimal(cur.unit_price) * b.quantity, cur.currency, r.target_currency)
        brief = {"quotation_id": str(cur.id), "supplier": s.name, "country": s.country, "unit_price": str(Decimal(cur.unit_price).normalize()),
                 "currency": cur.currency, "first_price": str(Decimal(first.unit_price).normalize()),
                 "savings_percent": float(round((Decimal(first.unit_price) - Decimal(cur.unit_price)) / Decimal(first.unit_price) * 100, 1))
                 if first.currency == cur.currency and first.unit_price else None, "status": cur.status}
        if sel or (val is not None and (best_val is None or val < best_val) and not (best and best["status"] == "selected")):
            best, best_val = brief, val
    questions = db.scalars(select(T.BuyerQuestion).where(T.BuyerQuestion.request_id == r.id, T.BuyerQuestion.status == "open",
                                                         T.BuyerQuestion.kind.in_(("supplier_question", "alternative_offered")))).all()
    conv_ids = [cv.id for cv, _, _ in offers]
    drafts = len(db.scalars(select(T.CommunicationMessage).where(T.CommunicationMessage.conversation_id.in_(conv_ids),
                                                                 T.CommunicationMessage.status.in_(("draft", "awaiting_approval")))).all()) if conv_ids else 0
    row = {"id": str(r.id), "status": r.status, "product": b.product, "quantity": b.quantity, "unit": b.quantity_unit, "city": b.destination_city,
           "needed_by": b.required_arrival, "created_at": r.created_at.isoformat() if r.created_at else None,
           "suppliers": len(offers), "offers": sum(1 for _, _, qs in offers if qs), "open_questions": len(questions), "drafts_to_approve": drafts,
           "best": best, "savings_uzs": str(round(realized or open_save, 0)) if (realized or open_save) else None, "currency": r.target_currency}
    return row, realized, open_save


def _rows(db, c: Ctx):
    rates = rate_table(db)
    reqs = db.scalars(select(T.ProcurementRequest).where(T.ProcurementRequest.organization_id == c.org_id)
                      .order_by(T.ProcurementRequest.created_at.desc())).all()
    return reqs, [(r, *_row(db, r, rates)) for r in reqs]


# ---------------- endpoints ----------------
@router.get("/dashboard", response_model=Dashboard)
def dashboard(c: Ctx = Depends(buyer), db: Session = Depends(get_db)):
    org = db.get(T.Organization, c.org_id)
    rates = rate_table(db)
    _, rows = _rows(db, c)
    cur = org.default_currency or "UZS"
    saved = open_ = Decimal(0)
    by_month: dict[str, Decimal] = {}
    for r, row, realized, open_save in rows:
        k = lambda v: _to(rates, v, r.target_currency, cur) or Decimal(0)  # noqa: E731
        saved += k(realized)
        open_ += k(open_save)
        if realized:
            m = (r.updated_at or r.created_at or datetime.now()).strftime("%Y-%m")
            by_month[m] = by_month.get(m, Decimal(0)) + k(realized)
    months = [(date.today().replace(day=1) - timedelta(days=30 * i)).strftime("%Y-%m") for i in range(5, -1, -1)]
    alerts = []
    try:  # market context from BTWMarket Monitor (national medians)
        from ..monitor.service import product_rows
        for p in product_rows(db):
            ch = p.get("change_7d")
            if ch is not None and abs(ch) >= 1:  # top movers; the UI shows direction and size
                alerts.append({"slug": p["slug"], "name_uz": p["name_uz"], "name_ru": p["name_ru"], "name_en": p["name_en"], "price": p["price"],
                               "change_7d": ch, "direction": "down" if ch < 0 else "up"})
    except Exception:  # noqa: BLE001 — the dashboard must not fail because the Monitor has no data
        alerts = []
    return {"currency": cur, "saved_total": str(round(saved, 0)), "saved_in_negotiation": str(round(open_, 0)),
            "saved_series": [{"month": m, "amount": str(round(by_month.get(m, Decimal(0)), 0))} for m in months],
            "active_requests": sum(1 for r, *_ in rows if r.status in ACTIVE), "awaiting_selection": sum(1 for r, *_ in rows if r.status == "awaiting_buyer_selection"),
            "drafts": sum(1 for r, *_ in rows if r.status == "draft"), "open_questions": sum(x[1]["open_questions"] for x in rows),
            "drafts_to_approve": sum(x[1]["drafts_to_approve"] for x in rows), "orders_in_progress": sum(1 for r, *_ in rows if r.status in ORDER_STATES - {"completed", "refunded"}),
            "requests": [x[1] for x in rows if x[0].status != "cancelled"][:12], "price_alerts": sorted(alerts, key=lambda a: abs(a["change_7d"]), reverse=True)[:6]}


@router.get("/requests", response_model=list[RequestRow])
def requests(c: Ctx = Depends(buyer), db: Session = Depends(get_db)):
    _, rows = _rows(db, c)
    return [x[1] for x in rows]


@router.get("/orders", response_model=list[OrderRow])
def orders(c: Ctx = Depends(buyer), db: Session = Depends(get_db)):
    rates = rate_table(db)
    out = []
    for r in db.scalars(select(T.ProcurementRequest).where(T.ProcurementRequest.organization_id == c.org_id, T.ProcurementRequest.status.in_(ORDER_STATES))
                        .order_by(T.ProcurementRequest.updated_at.desc())):
        q = db.get(T.Quotation, r.selected_quotation_id) if r.selected_quotation_id else None
        if not q or q.unit_price is None:
            continue
        b = _brief(db, r)
        s = db.get(T.Supplier, q.supplier_id)
        first = db.scalar(select(T.Quotation).where(T.Quotation.conversation_id == q.conversation_id, T.Quotation.unit_price.is_not(None))
                          .order_by(T.Quotation.version))
        saved = pct = None
        if first and first.currency == q.currency and first.unit_price:
            d = (Decimal(first.unit_price) - Decimal(q.unit_price)) * b.quantity
            conv = _to(rates, d, q.currency, r.target_currency)
            saved = str(round(conv, 0)) if conv is not None else None
            pct = float(round((Decimal(first.unit_price) - Decimal(q.unit_price)) / Decimal(first.unit_price) * 100, 1))
        out.append({"id": str(r.id), "status": r.status, "product": b.product, "quantity": b.quantity, "unit": b.quantity_unit, "supplier": s.name,
                    "country": s.country, "unit_price": str(Decimal(q.unit_price).normalize()), "currency": q.currency,
                    "total": str((Decimal(q.unit_price) * b.quantity).quantize(Decimal("0.01"))), "saved": saved, "saved_percent": pct,
                    "selected_at": r.updated_at.isoformat() if r.updated_at else None,
                    "eta": q.estimated_arrival.isoformat() if q.estimated_arrival else b.required_arrival})
    return out


@router.get("/organization", response_model=OrgOut)
def get_org(c: Ctx = Depends(buyer), db: Session = Depends(get_db)):
    o = db.get(T.Organization, c.org_id)
    return {"id": str(o.id), "name": o.name, "tax_id": o.tax_id, "default_currency": o.default_currency, "country": o.country, "kind": o.kind}


@router.put("/organization", response_model=OrgOut)
def set_org(body: OrgIn, c: Ctx = Depends(buyer_approver), db: Session = Depends(get_db)):
    o = db.get(T.Organization, c.org_id)
    o.name, o.tax_id, o.default_currency, o.country = body.name, body.tax_id, body.default_currency, body.country
    audit(db, "organization.update", "organization", o.id, c.org_id, c.user.id, data=body.model_dump())
    db.commit()
    return {"id": str(o.id), "kind": o.kind, **body.model_dump()}


@router.get("/requests/{rid}/summary", response_model=RequestRow)
def request_summary(rid: str, c: Ctx = Depends(buyer), db: Session = Depends(get_db)):
    try:
        r = db.get(T.ProcurementRequest, uuid.UUID(rid))
    except ValueError:
        r = None
    if not r or r.organization_id != c.org_id:
        raise HTTPException(404, "Not found")
    return _row(db, r, rate_table(db))[0]
