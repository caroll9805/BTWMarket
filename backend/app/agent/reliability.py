"""Supplier reliability learned from real deals on the platform: on-time delivery, accepted quality, disputes.

The profile-based assessment (documents, registry, years in business) is where a new supplier starts. Each delivered
order then moves the score toward what actually happened: after five orders the track record carries 70% of it.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import tables as T


@dataclass
class TrackRecord:
    orders: int = 0
    delivered: int = 0
    on_time: int = 0
    accepted: int = 0
    rejected: int = 0
    disputes: int = 0

    @property
    def score(self) -> float | None:
        """0..5 from deliveries, or None before the first delivery."""
        if not self.delivered and not self.disputes:
            return None
        on_time = self.on_time / self.delivered if self.delivered else 0.0
        checked = self.accepted + self.rejected
        quality = self.accepted / checked if checked else 1.0
        dispute_free = 1 - min(1.0, self.disputes / max(self.orders, 1))
        return round(5 * (0.5 * on_time + 0.3 * quality + 0.2 * dispute_free), 2)

    def as_dict(self) -> dict:
        return {**asdict(self), "score": self.score}


def track_record(db: Session, supplier_id) -> TrackRecord:
    tr = TrackRecord()
    rows = db.execute(select(T.ProcurementRequest, T.Quotation).join(T.Quotation, T.Quotation.id == T.ProcurementRequest.selected_quotation_id)
                      .where(T.Quotation.supplier_id == supplier_id)).all()
    for req, q in rows:
        if req.status in ("cancelled", "refunded", "awaiting_buyer_selection"):
            continue
        tr.orders += 1
        for sh in db.scalars(select(T.Shipment).where(T.Shipment.request_id == req.id)).all():
            ev = db.scalar(select(T.ShipmentEvent).where(T.ShipmentEvent.shipment_id == sh.id, T.ShipmentEvent.status == "delivered")
                           .order_by(T.ShipmentEvent.occurred_at))
            if ev:
                tr.delivered += 1
                if q.estimated_arrival is None or ev.occurred_at.date() <= q.estimated_arrival:
                    tr.on_time += 1
            for dc in db.scalars(select(T.DeliveryConfirmation).where(T.DeliveryConfirmation.shipment_id == sh.id)).all():
                tr.accepted += int(dc.accepted)
                tr.rejected += int(not dc.accepted)
        tr.rejected += db.scalar(select(T.Inspection.id).where(T.Inspection.request_id == req.id, T.Inspection.result == "failed").limit(1)) is not None
        tr.disputes += len(db.scalars(select(T.Dispute.id).where(T.Dispute.request_id == req.id, T.Dispute.kind != "refund")).all())
    return tr


def blended(profile_score: float, tr: TrackRecord) -> float:
    """Profile score (0..5) moved toward the track record as real orders accumulate."""
    if tr.score is None:
        return round(profile_score, 1)
    w = 0.7 * min(tr.orders, 5) / 5
    return round((1 - w) * profile_score + w * tr.score, 1)
