"""Agent-first deals: the buyer talks, the agent buys. A deal is a procurement request driven by app/agent/orchestrator.py.

The web Deal panel is rendered from the event stream (GET /events, or the streaming GET /stream), so a reload
replays exactly what the buyer saw live.
"""
from __future__ import annotations

import asyncio
import json
from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..agent import orchestrator as O
from ..agent.events import events_after, stage_of
from ..agent.limits import DealLimits
from ..agent.tools import limits_of
from ..core import engine, get_db
from ..domain.specs import ProcurementBrief as BriefDC
from ..models import tables as T
from ..services import ServiceError, audit, enforce_active_request_limit
from .deps import Ctx, buyer, buyer_approver, owned

router = APIRouter(prefix="/api/deals", tags=["deals"])

STAGES = ["draft", "clarifying", "sourcing", "contacting", "negotiating", "offers_ready", "awaiting_approval", "ordered", "delivering", "done"]


class LimitsModel(BaseModel):
    max_unit_price: Decimal | None = Field(default=None, gt=0)
    currency: str = Field(default="UZS", pattern="^[A-Z]{3}$")
    latest_delivery: date | None = None
    allowed_countries: list[str] = Field(default_factory=list)
    max_deposit_percent: Decimal | None = Field(default=None, ge=0, le=100)


class DealSummary(BaseModel):
    id: str
    title: str
    product: str
    stage: str
    status: str
    progress: float
    paused: bool
    offers: int
    best_unit_price: float | None
    currency: str
    quantity: int
    unit: str
    created_at: str | None


class DealOut(DealSummary):
    language: str
    limits: LimitsModel
    events: list[dict]
    last_seq: int


class NewDealIn(BaseModel):
    text: str = Field(min_length=3, max_length=8000)
    currency: str = Field(default="UZS", pattern="^[A-Z]{3}$")


class BulkIn(BaseModel):
    lines: list[str] = Field(min_length=1, max_length=50)


class BulkFailed(BaseModel):
    line: str
    error: str


class BulkOut(BaseModel):
    created: list[DealSummary]
    failed: list[BulkFailed]


class ReorderIn(BaseModel):
    key: str = Field(min_length=1, max_length=300, description="A usual product key from GET /api/agent/memory")


class MessageIn(BaseModel):
    text: str = Field(min_length=1, max_length=4000)


class ApproveIn(BaseModel):
    supplier_id: str = Field(description="The deal's supplier row id (its conversation id) from the event stream")


def _err(e: ServiceError):
    raise HTTPException(e.status, str(e))


def _brief_row(db: Session, req: T.ProcurementRequest):
    return db.scalar(select(T.ProcurementBrief).where(T.ProcurementBrief.request_id == req.id).order_by(T.ProcurementBrief.version.desc()))


def _summary(db: Session, req: T.ProcurementRequest) -> dict:
    b = _brief_row(db, req)
    brief = BriefDC.from_dict(b.data) if b else None
    st = stage_of(req)
    lim = limits_of(db, req) if b else DealLimits()
    offers = db.scalars(select(T.DealEvent).where(T.DealEvent.request_id == req.id, T.DealEvent.type.in_(["offer", "price"]))).all()
    latest: dict[str, float] = {}
    for e in offers:
        d = e.data or {}
        if d.get("unitPrice") is not None and not d.get("outside"):
            latest[d["supplierId"]] = d["unitPrice"]
        elif d.get("outside"):
            latest.pop(d.get("supplierId"), None)
    n_offers = len({(e.data or {}).get("supplierId") for e in offers if e.type == "offer"})
    return {"id": str(req.id), "title": req.title or req.original_text[:80], "product": brief.product if brief else "", "stage": st, "status": req.status,
            "progress": (STAGES.index(st) / (len(STAGES) - 1)) if st in STAGES else 0.0, "paused": bool(req.paused), "offers": n_offers,
            "best_unit_price": min(latest.values()) if latest else None, "currency": lim.currency,
            "quantity": brief.quantity if brief else 0, "unit": brief.quantity_unit if brief else "pcs",
            "created_at": req.created_at.isoformat() if req.created_at else None}


def _out(db: Session, req: T.ProcurementRequest) -> DealOut:
    ev = events_after(db, req.id, 0, 2000)
    lim = limits_of(db, req) if _brief_row(db, req) else DealLimits()
    return DealOut(**_summary(db, req), language=req.language, limits=LimitsModel(**{**lim.as_dict(), "currency": lim.currency}),
                   events=ev, last_seq=ev[-1]["seq"] if ev else 0)


def _deal(db, rid, c: Ctx) -> T.ProcurementRequest:
    req = owned(db, T.ProcurementRequest, rid, c.org_id)
    if not req.deal_stage:
        raise HTTPException(404, "Not an agent deal")
    return req


@router.post("", response_model=DealOut)
def create_deal(body: NewDealIn, c: Ctx = Depends(buyer), db: Session = Depends(get_db)):
    try:
        enforce_active_request_limit(db, c.org_id)
        req = O.start_deal(db, c.org_id, c.user.id, body.text, body.currency)
    except ServiceError as e:
        _err(e)
    audit(db, "deal.create", "procurement_request", req.id, c.org_id, c.user.id)
    db.commit()
    O.flush_pending(req.id)
    db.refresh(req)
    return _out(db, req)


def _start(db: Session, c: Ctx, text: str) -> T.ProcurementRequest:
    enforce_active_request_limit(db, c.org_id)
    req = O.start_deal(db, c.org_id, c.user.id, text)
    audit(db, "deal.create", "procurement_request", req.id, c.org_id, c.user.id)
    db.commit()
    O.flush_pending(req.id)
    db.refresh(req)
    return req


@router.post("/bulk", response_model=BulkOut)
def create_bulk(body: BulkIn, c: Ctx = Depends(buyer), db: Session = Depends(get_db)):
    """A purchase list (Excel/CSV rows from POST /api/agent/extract): one deal per line, each with its own limits."""
    created, failed = [], []
    for line in body.lines:
        text = (line or "").strip()
        if len(text) < 3:
            continue
        try:
            created.append(_summary(db, _start(db, c, text[:8000])))
        except ServiceError as e:
            db.rollback()
            failed.append({"line": text, "error": str(e)})
            if e.status == 402:  # plan limit: the rest would fail the same way
                failed += [{"line": x, "error": str(e)} for x in body.lines[body.lines.index(line) + 1:] if x.strip()]
                break
    return BulkOut(created=created, failed=failed)


@router.post("/reorder", response_model=DealOut)
def reorder(body: ReorderIn, c: Ctx = Depends(buyer), db: Session = Depends(get_db)):
    """Repeat a usual product: the buyer's own words from the last deal, with fresh dates and fresh offers."""
    from ..agent import memory
    row = next((u for u in memory.usual_products(db, c.org_id) if u["key"] == body.key), None)
    if not row or not row.get("repeat_text"):
        raise HTTPException(404, "Nothing to repeat for this product")
    try:
        return _out(db, _start(db, c, row["repeat_text"]))
    except ServiceError as e:
        _err(e)


@router.post("/{rid}/repeat", response_model=DealOut)
def repeat_deal(rid: str, c: Ctx = Depends(buyer), db: Session = Depends(get_db)):
    from ..agent.memory import _user_text
    src = _deal(db, rid, c)
    try:
        return _out(db, _start(db, c, _user_text(db, src)))
    except ServiceError as e:
        _err(e)


@router.get("", response_model=list[DealSummary])
def list_deals(c: Ctx = Depends(buyer), db: Session = Depends(get_db)):
    rows = db.scalars(select(T.ProcurementRequest).where(T.ProcurementRequest.organization_id == c.org_id, T.ProcurementRequest.deal_stage.is_not(None))
                      .order_by(T.ProcurementRequest.created_at.desc())).all()
    return [_summary(db, r) for r in rows]


@router.get("/{rid}", response_model=DealOut)
def get_deal(rid: str, c: Ctx = Depends(buyer), db: Session = Depends(get_db)):
    return _out(db, _deal(db, rid, c))


@router.get("/{rid}/events")
def deal_events(rid: str, after: int = 0, c: Ctx = Depends(buyer), db: Session = Depends(get_db)) -> list[dict]:
    req = _deal(db, rid, c)
    return events_after(db, req.id, after)


@router.get("/{rid}/stream")
async def deal_stream(rid: str, request: Request, after: int = 0, c: Ctx = Depends(buyer), db: Session = Depends(get_db)):
    """Server-sent events (text/event-stream). Read with fetch() so the Authorization header can be sent."""
    req = _deal(db, rid, c)
    req_id = req.id

    async def gen():
        last, idle = after, 0
        yield "retry: 2000\n\n"
        for _ in range(1800):  # ~15 minutes, then the client reconnects with ?after=
            if await request.is_disconnected():
                return
            with Session(engine()) as s:
                rows = events_after(s, req_id, last)
            for e in rows:
                last = e["seq"]
                yield f"id: {last}\ndata: {json.dumps(e, ensure_ascii=False)}\n\n"
            idle = 0 if rows else idle + 1
            if idle and idle % 30 == 0:
                yield ": keep-alive\n\n"
            await asyncio.sleep(0.5)

    return StreamingResponse(gen(), media_type="text/event-stream", headers={"cache-control": "no-cache", "x-accel-buffering": "no"})


@router.post("/{rid}/messages", response_model=DealOut)
def post_message(rid: str, body: MessageIn, c: Ctx = Depends(buyer), db: Session = Depends(get_db)):
    req = _deal(db, rid, c)
    try:
        O.buyer_message(db, req, c.user.id, body.text)
    except ServiceError as e:
        _err(e)
    db.commit()
    O.flush_pending(req.id)
    db.refresh(req)
    return _out(db, req)


@router.put("/{rid}/limits", response_model=DealOut)
def put_limits(rid: str, body: LimitsModel, c: Ctx = Depends(buyer_approver), db: Session = Depends(get_db)):
    req = _deal(db, rid, c)
    if stage_of(req) in ("ordered", "delivering", "done", "cancelled"):
        raise HTTPException(409, "Limits can't change after the order")
    O.set_limits(db, req, c.user.id, DealLimits(body.max_unit_price, body.currency, body.latest_delivery,
                                                [x.upper()[:2] for x in body.allowed_countries], body.max_deposit_percent))
    audit(db, "deal.limits", "procurement_request", req.id, c.org_id, c.user.id, data=body.model_dump(mode="json"))
    db.commit()
    O.flush_pending(req.id)
    return _out(db, req)


@router.post("/{rid}/approve", response_model=DealOut)
def approve_deal(rid: str, body: ApproveIn, c: Ctx = Depends(buyer_approver), db: Session = Depends(get_db)):
    """The buyer's one tap. Only this action issues the token that lets the agent place the order."""
    req = _deal(db, rid, c)
    if stage_of(req) not in ("awaiting_approval", "offers_ready"):
        raise HTTPException(409, "There is nothing to approve yet")
    try:
        O.approve(db, req, c.user.id, body.supplier_id)
    except ServiceError as e:
        _err(e)
    except O.ToolDenied as e:
        raise HTTPException(409, str(e))
    audit(db, "deal.approve", "procurement_request", req.id, c.org_id, c.user.id, data={"supplier_id": body.supplier_id})
    db.commit()
    return _out(db, req)


@router.post("/{rid}/leads/{sid}/contact", response_model=DealOut)
def contact_lead(rid: str, sid: str, c: Ctx = Depends(buyer_approver), db: Session = Depends(get_db)):
    """Ask a company the agent found on the web for a quote, by email. Only on the buyer's request: web leads never
    agreed to be contacted by an agent, so it never writes to them on its own."""
    req = _deal(db, rid, c)
    try:
        O.contact_lead(db, req, c.user.id, sid)
    except ServiceError as e:
        _err(e)
    except O.ToolDenied as e:
        raise HTTPException(409, str(e))
    audit(db, "deal.contact_lead", "procurement_request", req.id, c.org_id, c.user.id, data={"supplier_id": sid})
    db.commit()
    return _out(db, req)


@router.post("/{rid}/pause", response_model=DealOut)
def pause_deal(rid: str, c: Ctx = Depends(buyer), db: Session = Depends(get_db)):
    req = _deal(db, rid, c)
    O.pause(db, req, True)
    db.commit()
    return _out(db, req)


@router.post("/{rid}/resume", response_model=DealOut)
def resume_deal(rid: str, c: Ctx = Depends(buyer), db: Session = Depends(get_db)):
    req = _deal(db, rid, c)
    O.pause(db, req, False)
    db.commit()
    O.flush_pending(req.id)
    return _out(db, req)


@router.post("/{rid}/cancel", response_model=DealOut)
def cancel_deal(rid: str, c: Ctx = Depends(buyer), db: Session = Depends(get_db)):
    req = _deal(db, rid, c)
    if stage_of(req) in ("ordered", "delivering", "done"):
        raise HTTPException(409, "The order is placed; cancel it from the order page")
    try:
        O.cancel(db, req, c.user.id)
    except ServiceError as e:
        _err(e)
    db.commit()
    return _out(db, req)
