"""Transparent offer ranking. Produces explanations, never silently drops offers."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal

VERIFICATION_LEVELS = [
    "unverified",
    "basic_info_checked",
    "business_identity_checked",
    "documents_reviewed",
    "verified_manufacturer",
    "transaction_history_established",
]

PAYMENT_RISK = {"low": 0.0, "medium": 0.5, "high": 1.0, "unknown": 0.7}

DEFAULT_WEIGHTS = {"cost": 0.40, "reliability": 0.20, "compliance": 0.20, "delivery": 0.10, "payment_risk": 0.05, "freshness": 0.05}


@dataclass
class Offer:
    quotation_id: str
    supplier_name: str
    eligibility: str  # fully_eligible | conditionally_eligible | ineligible
    landed_total: Decimal  # in buyer target currency, known part
    landed_complete: bool
    reliability: float  # 0..1 from risk engine
    compliance: float  # 0..1
    arrival: date | None
    payment_risk: str = "unknown"
    quoted_at: datetime | None = None
    valid_until: date | None = None
    verification_level: str = "unverified"
    supplier_type: str = "unknown"
    extra: dict = field(default_factory=dict)


def _norm(values: list[float], invert=False) -> list[float]:
    lo, hi = min(values), max(values)
    if hi == lo:
        return [1.0 for _ in values]
    out = [(v - lo) / (hi - lo) for v in values]
    return [1 - o for o in out] if invert else out


def rank_offers(offers: list[Offer], today: date, weights: dict | None = None, limit: int = 5) -> dict:
    weights = weights or DEFAULT_WEIGHTS
    excluded = []
    candidates = []
    for o in offers:
        if o.eligibility == "ineligible":
            excluded.append({"quotation_id": o.quotation_id, "supplier": o.supplier_name, "reason": "Fails a mandatory requirement"})
        elif o.valid_until and o.valid_until < today:
            excluded.append({"quotation_id": o.quotation_id, "supplier": o.supplier_name, "reason": f"Quotation expired on {o.valid_until}"})
        else:
            candidates.append(o)
    if not candidates:
        return {"ranked": [], "highlights": {}, "excluded": excluded, "weights": weights}

    costs = [float(o.landed_total) for o in candidates]
    days = [((o.arrival - today).days if o.arrival else 10_000) for o in candidates]
    age = [((datetime.combine(today, datetime.min.time()) - o.quoted_at).days if o.quoted_at else 365) for o in candidates]
    n_cost, n_del, n_fresh = _norm(costs, invert=True), _norm(days, invert=True), _norm(age, invert=True)

    scored = []
    for i, o in enumerate(candidates):
        parts = {
            "cost": n_cost[i],
            "reliability": o.reliability,
            "compliance": o.compliance,
            "delivery": n_del[i] if o.arrival else 0.0,
            "payment_risk": 1 - PAYMENT_RISK.get(o.payment_risk, 0.7),
            "freshness": n_fresh[i],
        }
        score = sum(weights[k] * v for k, v in parts.items())
        reasons = []
        if not o.landed_complete:
            reasons.append("Landed cost incomplete: some components not yet quoted")
        if o.eligibility == "conditionally_eligible":
            reasons.append("Some mandatory requirements are not yet confirmed by the supplier")
        if o.verification_level == "unverified":
            reasons.append("Supplier identity not verified")
        scored.append({"offer": o, "score": round(score, 4), "parts": {k: round(v, 4) for k, v in parts.items()}, "warnings": reasons})

    # Primary order: lowest landed cost among FULLY eligible first, then conditional; tie-break by overall score.
    scored.sort(key=lambda s: (s["offer"].eligibility != "fully_eligible", s["offer"].landed_total, -s["score"]))
    top = scored[:limit]

    def pick(key, reverse=False, filt=lambda s: True):
        pool = [s for s in scored if filt(s)]
        if not pool:
            return None
        return sorted(pool, key=key, reverse=reverse)[0]["offer"].quotation_id

    highlights = {
        "cheapest_eligible": pick(lambda s: s["offer"].landed_total),
        "best_overall": pick(lambda s: s["score"], reverse=True),
        "fastest_eligible": pick(lambda s: s["offer"].arrival or date.max, filt=lambda s: s["offer"].arrival is not None),
        "highest_verified": pick(lambda s: (VERIFICATION_LEVELS.index(s["offer"].verification_level), s["score"]), reverse=True),
        "best_value": pick(lambda s: s["parts"]["compliance"] * 0.5 + s["parts"]["reliability"] * 0.3 + s["parts"]["cost"] * 0.2, reverse=True),
    }

    # Guarantee highlighted (safest / fastest / best value) offers are shown even if they are pricier.
    hl_ids = {v for v in highlights.values() if v}
    for qid in hl_ids:
        if any(s["offer"].quotation_id == qid for s in top):
            continue
        s_new = next(s for s in scored if s["offer"].quotation_id == qid)
        if len(top) < limit:
            top.append(s_new)
        else:
            for idx in range(len(top) - 1, -1, -1):
                if top[idx]["offer"].quotation_id not in hl_ids:
                    top[idx] = s_new
                    break
    order = {s["offer"].quotation_id: i for i, s in enumerate(scored)}
    top.sort(key=lambda s: order[s["offer"].quotation_id])
    shown = {s["offer"].quotation_id for s in top}

    ranked = []
    for pos, s in enumerate(top, 1):
        o = s["offer"]
        why = [f"Landed cost {o.landed_total} ({'complete' if o.landed_complete else 'partial'})",
               f"Overall score {s['score']} (cost {s['parts']['cost']}, reliability {s['parts']['reliability']}, compliance {s['parts']['compliance']})"]
        ranked.append({
            "position": pos,
            "quotation_id": o.quotation_id,
            "supplier": o.supplier_name,
            "eligibility": o.eligibility,
            "landed_total": str(o.landed_total),
            "arrival": o.arrival.isoformat() if o.arrival else None,
            "verification_level": o.verification_level,
            "supplier_type": o.supplier_type,
            "score": s["score"],
            "score_parts": s["parts"],
            "why": why,
            "warnings": s["warnings"],
            "labels": [k for k, v in highlights.items() if v == o.quotation_id],
        })
    # Never silently drop: offers beyond limit are reported
    beyond = [{"quotation_id": s["offer"].quotation_id, "supplier": s["offer"].supplier_name, "reason": f"Outside top {limit}"} for s in scored if s["offer"].quotation_id not in shown]
    return {"ranked": ranked, "highlights": highlights, "excluded": excluded, "not_shown": beyond, "weights": weights}
