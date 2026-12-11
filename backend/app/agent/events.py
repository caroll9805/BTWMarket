"""The deal event stream (deal_events) and the buyer-facing stage of a deal."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import tables as T
from ..services import _jsonable

ORDERED = {"contract_preparation", "awaiting_signature", "awaiting_payment", "payment_confirmed", "production", "ready_for_shipment"}
DELIVERING = {"in_transit", "customs_processing", "out_for_delivery", "delivered", "inspection", "disputed"}


def stage_of(req: T.ProcurementRequest) -> str:
    """Ten simple stages over the internal order statuses (see docs/agent-architecture.md)."""
    s = req.status
    if s in ("cancelled", "refunded"):
        return "cancelled"
    if s == "completed":
        return "done"
    if s in DELIVERING:
        return "delivering"
    if s in ORDERED:
        return "ordered"
    if s == "awaiting_buyer_selection":
        return "awaiting_approval"
    return req.deal_stage or ("clarifying" if s == "draft" else "sourcing")


def emit(db: Session, req: T.ProcurementRequest, type_: str, **data) -> T.DealEvent:
    ev = T.DealEvent(request_id=req.id, type=type_, data=_jsonable(data))
    db.add(ev)
    db.flush()
    return ev


def set_stage(db: Session, req: T.ProcurementRequest, stage: str):
    if req.deal_stage != stage:
        req.deal_stage = stage
        emit(db, req, "stage", stage=stage)


def events_after(db: Session, request_id, after: int = 0, limit: int = 500) -> list[dict]:
    rows = db.scalars(select(T.DealEvent).where(T.DealEvent.request_id == request_id, T.DealEvent.id > after)
                      .order_by(T.DealEvent.id).limit(limit)).all()
    return [{"seq": e.id, "type": e.type, "at": e.created_at.isoformat() if e.created_at else None, **(e.data or {})} for e in rows]
