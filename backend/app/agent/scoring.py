"""Multi-criteria scoring of supplier offers that are already inside the buyer's hard limits.

Price matters most, but not alone: a 6% cheaper offer that arrives one day before the deadline from across a border,
from a supplier with no track record, should not beat a local, fast, preferred one. Every factor is normalised to 0..1
across the offers being compared, then weighted. The weights are plain constants so the result is explainable.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal

WEIGHTS = {"price": 0.45, "speed": 0.20, "reliability": 0.15, "local": 0.08, "deposit": 0.07, "preferred": 0.05}
# The buyer can tilt the balance: "cheapest" / "fastest" in the request moves weight from the other factors.
TILTS = {"price": {"price": 0.65, "speed": 0.12, "reliability": 0.10, "local": 0.05, "deposit": 0.05, "preferred": 0.03},
         "speed": {"price": 0.30, "speed": 0.40, "reliability": 0.12, "local": 0.08, "deposit": 0.05, "preferred": 0.05}}
TIGHT_DAYS = 2  # arriving this close to the deadline is a risk, not a plan


@dataclass
class Offer:
    key: str
    price: Decimal              # per unit, in the limit currency
    days: int | None            # days until it arrives
    margin: int | None          # days left before the buyer's deadline when it arrives
    reliability: float          # 0..1
    local: bool                 # ships from the destination country (no customs)
    deposit: float              # % prepaid
    preferred: bool
    on_platform: bool = True    # a registered BTWMarket seller (vs. a company found on the web, not verified)


@dataclass
class Scored:
    offer: Offer
    total: float
    parts: dict[str, float] = field(default_factory=dict)
    strengths: list[str] = field(default_factory=list)   # factor names where this offer is the best or near it


def weights_for(conditions: list[str] | None) -> dict[str, float]:
    t = " ".join(conditions or []).lower()
    if any(w in t for w in ("cheapest", "arzon", "дешев", "lowest price")):
        return TILTS["price"]
    if any(w in t for w in ("fastest", "urgent", "tez", "срочно", "быстр", "shoshilinch")):
        return TILTS["speed"]
    return WEIGHTS


def score(offers: list[Offer], weights: dict[str, float] | None = None) -> list[Scored]:
    """Highest total first. Ties keep the cheaper offer first."""
    if not offers:
        return []
    w = weights or WEIGHTS
    lo = min(o.price for o in offers)
    known_days = [o.days for o in offers if o.days is not None]
    d_lo, d_hi = (min(known_days), max(known_days)) if known_days else (0, 0)
    out = []
    for o in offers:
        # Both on one scale: each % above the cheapest costs 3 points of 100 (33% dearer scores 0); each day slower than
        # the fastest costs its share of the slowest delivery (2 vs 12 days: 1.0 vs 0.17).
        speed = 0.5 if o.days is None else (1.0 if d_hi <= 0 else max(0.0, 1 - (o.days - d_lo) / d_hi))
        if o.margin is not None and o.margin <= TIGHT_DAYS:
            speed *= 0.5  # cutting it fine with the deadline halves the delivery score
        parts = {
            "price": max(0.0, 1 - (float(o.price / lo) - 1) * 3) if o.price and lo else 0.0,
            "speed": speed,
            "reliability": max(0.0, min(1.0, o.reliability)),
            "local": 1.0 if o.local else 0.0,
            "deposit": max(0.0, 1 - o.deposit / 100),
            "preferred": 1.0 if o.preferred else 0.0,
        }
        total = sum(parts[k] * w[k] for k in w)
        out.append(Scored(o, round(total, 4), {k: round(v, 3) for k, v in parts.items()}))
    best_of = {k: max(s.parts[k] for s in out) for k in w}
    spread = {k: best_of[k] - min(s.parts[k] for s in out) for k in w}
    for s in out:  # a strength is where this offer leads; a factor on which all offers are equal says nothing
        s.strengths = [k for k in ("price", "speed", "reliability", "local", "preferred")
                       if spread[k] > 0.02 and s.parts[k] >= best_of[k] - 0.02]
    return sorted(out, key=lambda s: (-s.total, s.offer.price))
