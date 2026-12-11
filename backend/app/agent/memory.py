"""What the agent remembers about a buyer, built from the buyer's own deals (nothing is guessed).

- usual products: what they buy, how much, where to, the last price limit they set and the last price they paid;
- reorders: when a product was ordered at least twice, the usual interval predicts the next order;
- preferences (set by the buyer in Settings, stored on the organization): default limits, preferred suppliers,
  channels and quality notes. The agent applies them to every new deal.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..domain.matching import tokens
from ..domain.specs import ProcurementBrief as BriefDC
from ..models import tables as T

DUE_AHEAD_DAYS = 3
ORDERED_STATUSES = {"contract_preparation", "awaiting_signature", "awaiting_payment", "payment_confirmed", "production", "ready_for_shipment",
                    "in_transit", "customs_processing", "out_for_delivery", "delivered", "inspection", "completed", "disputed"}


@dataclass
class Preferences:
    allowed_countries: list[str] = field(default_factory=list)
    max_deposit_percent: Decimal | None = None
    currency: str = "UZS"
    preferred_suppliers: list[str] = field(default_factory=list)  # supplier ids
    channels: dict = field(default_factory=lambda: {"web": True, "telegram": True, "email": False})
    quality_notes: str = ""
    forgotten: list[str] = field(default_factory=list)  # product keys the buyer asked the agent to forget

    @staticmethod
    def of(org: T.Organization | None) -> "Preferences":
        d = (org.preferences if org else None) or {}
        lim = d.get("default_limits") or {}
        return Preferences(
            allowed_countries=[c.upper()[:2] for c in lim.get("allowed_countries") or []],
            max_deposit_percent=Decimal(str(lim["max_deposit_percent"])) if lim.get("max_deposit_percent") not in (None, "") else None,
            currency=(lim.get("currency") or "UZS").upper(),
            preferred_suppliers=[str(x) for x in d.get("preferred_suppliers") or []],
            channels={**{"web": True, "telegram": True, "email": False}, **(d.get("channels") or {})},
            quality_notes=(d.get("quality_notes") or "")[:500],
            forgotten=list(d.get("forgotten") or []),
        )

    def as_dict(self) -> dict:
        return {"default_limits": {"allowed_countries": self.allowed_countries, "currency": self.currency,
                                   "max_deposit_percent": str(self.max_deposit_percent) if self.max_deposit_percent is not None else None},
                "preferred_suppliers": self.preferred_suppliers, "channels": self.channels, "quality_notes": self.quality_notes,
                "forgotten": self.forgotten}


def product_key(product: str) -> str:
    return " ".join(sorted(tokens(product or ""))) or (product or "").strip().lower()


def _similar(a: str, b: str) -> float:
    ta, tb = set(a.split()), set(b.split())
    return len(ta & tb) / len(ta | tb) if ta and tb else 0.0


def _user_text(db: Session, req: T.ProcurementRequest) -> str:
    """The buyer's own words for this deal: the request plus the answers to clarifying questions."""
    msgs = db.scalars(select(T.ChatMessage.content).where(T.ChatMessage.request_id == req.id, T.ChatMessage.role == "user")
                      .order_by(T.ChatMessage.created_at)).all()
    return ". ".join(m.strip().rstrip(".") for m in msgs if m and m.strip()) or req.original_text


def usual_products(db: Session, org_id, today: date | None = None) -> list[dict]:
    today = today or date.today()
    org = db.get(T.Organization, org_id)
    prefs = Preferences.of(org)
    reqs = db.scalars(select(T.ProcurementRequest).where(T.ProcurementRequest.organization_id == org_id)
                      .order_by(T.ProcurementRequest.created_at)).all()
    groups: dict[str, dict] = {}
    for r in reqs:
        b = db.scalar(select(T.ProcurementBrief).where(T.ProcurementBrief.request_id == r.id).order_by(T.ProcurementBrief.version.desc()))
        if not b or r.status in ("draft", "cancelled"):
            continue
        brief = BriefDC.from_dict(b.data)
        if not brief.product or not brief.quantity:
            continue
        key = product_key(brief.product)
        if key in prefs.forgotten:
            continue
        g = groups.setdefault(key, {"key": key, "product": brief.product, "deals": 0, "orders": [], "last": None})
        g["deals"] += 1
        pol = r.agent_policy or {}
        row = {"deal_id": str(r.id), "at": (r.created_at.date() if r.created_at else today), "quantity": brief.quantity, "unit": brief.quantity_unit,
               "city": brief.destination_city, "cap": pol.get("max_unit_price"), "cap_currency": pol.get("currency") or r.target_currency,
               "agent": bool(r.deal_stage), "text": None}
        q = db.get(T.Quotation, r.selected_quotation_id) if r.selected_quotation_id else None
        if q and r.status in ORDERED_STATUSES:
            s = db.get(T.Supplier, q.supplier_id)
            row.update(price=str(q.unit_price) if q.unit_price is not None else None, price_currency=q.currency, supplier=s.name if s else None,
                       supplier_id=str(q.supplier_id))
            g["orders"].append(row)
        g["last"] = row
        g["product"] = brief.product
    out = []
    for g in groups.values():
        last, orders = g["last"], g["orders"]
        last_order = orders[-1] if orders else None
        interval = None
        if len(orders) >= 2:
            gaps = [(b["at"] - a["at"]).days for a, b in zip(orders, orders[1:])]
            gaps = [x for x in gaps if x > 0]
            interval = round(sum(gaps) / len(gaps)) if gaps else None
        next_due = last_order["at"] + timedelta(days=interval) if (interval and last_order) else None
        src = db.get(T.ProcurementRequest, uuid.UUID(last["deal_id"]))
        out.append({
            "key": g["key"], "product": g["product"], "deals": g["deals"], "orders": len(orders),
            "last_quantity": last["quantity"], "unit": last["unit"], "city": last["city"],
            "last_cap": last["cap"], "cap_currency": last["cap_currency"],
            "last_price": last_order.get("price") if last_order else None, "price_currency": last_order.get("price_currency") if last_order else None,
            "last_supplier": last_order.get("supplier") if last_order else None, "last_supplier_id": last_order.get("supplier_id") if last_order else None,
            "last_order_at": last_order["at"].isoformat() if last_order else None, "last_deal_id": last["deal_id"],
            "interval_days": interval, "next_due": next_due.isoformat() if next_due else None,
            "due": bool(next_due and next_due <= today + timedelta(days=DUE_AHEAD_DAYS)),
            "repeat_text": _user_text(db, src) if src else None,
        })
    out.sort(key=lambda x: (-x["orders"], -x["deals"], x["product"]))
    return out


def remembered(db: Session, org_id, product: str) -> dict | None:
    """The closest usual product to what the buyer just asked for (same words), or None."""
    key = product_key(product)
    best, score = None, 0.0
    for row in usual_products(db, org_id):
        sc = _similar(key, row["key"])
        if sc > score:
            best, score = row, sc
    return best if score >= 0.5 else None


def reorders_due(db: Session, org_id, today: date | None = None) -> list[dict]:
    return [r for r in usual_products(db, org_id, today) if r["due"]]
