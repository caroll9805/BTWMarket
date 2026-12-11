"""Negotiation strategy for one supplier: anchor → volume → faster-payment trade-off → best and final.

Pure and deterministic, so it is easy to test. Every number is in the supplier's currency. The orchestrator converts
the buyer's cap into that currency, and still runs the guard (limits.counter_allowed) before anything is sent, so a
proposal above the buyer's max price can never leave the platform even if this module had a bug.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

TACTICS = ("anchor", "volume", "payment", "bafo")
ANCHOR_FLOOR = Decimal("0.85")  # never open lower than 85% of the supplier's price: an insult ends talks
UNDERCUT = Decimal("0.98")  # aim just under the best competing offer
NO_COMPETITION = Decimal("0.92")  # without a competing offer, aim 8% below
CAP_HEADROOM = Decimal("0.95")  # and leave room under the buyer's cap


def _q(x: Decimal) -> Decimal:
    return x.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


@dataclass
class Situation:
    round_no: int  # agent moves already sent to this supplier
    price: Decimal  # supplier's current unit price
    currency: str
    quantity: int
    cap: Decimal | None = None  # buyer's max unit price in this currency
    best_other: Decimal | None = None  # best competing price inside the limits, in this currency
    seller_deposit: Decimal | None = None
    buyer_max_deposit: Decimal | None = None  # only a limit the buyer set allows offering more prepayment
    last_proposed: Decimal | None = None
    bafo_done: bool = False


@dataclass
class Move:
    tactic: str
    proposed: Decimal | None
    parts: list
    reason: str
    deposit_offer: Decimal | None = None
    fast_payment: bool = False

    @property
    def action(self) -> str:
        return "request_bafo" if self.tactic == "bafo" else ("counter_offer" if self.proposed is not None else "request_discount")


def goal_price(s: Situation) -> Decimal:
    """Where the agent wants to land: just under the best rival, or 8% off, and comfortably inside the cap."""
    goal = s.best_other * UNDERCUT if s.best_other is not None and s.best_other < s.price else s.price * NO_COMPETITION
    if s.cap is not None:
        goal = min(goal, s.cap * CAP_HEADROOM)
    return max(goal, s.price * ANCHOR_FLOOR)


def _within(p: Decimal | None, s: Situation) -> Decimal | None:
    """A proposal must be below the current price and never above the buyer's cap; otherwise ask without a number."""
    if p is None:
        return None
    if s.cap is not None:
        p = min(p, s.cap)
    p = _q(p)
    return p if p < s.price else None


def next_move(s: Situation) -> Move | None:
    """The next tactic, or None when the negotiation with this supplier is over."""
    if s.bafo_done or s.round_no >= len(TACTICS):
        return None
    tactic = TACTICS[s.round_no]
    goal = goal_price(s)
    qty = s.quantity
    if tactic == "anchor":
        p = _within(goal, s)
        why = (f"anchor just under the best competing offer ({s.best_other} {s.currency})" if s.best_other is not None and s.best_other < s.price
               else "anchor 8% below the opening price; no cheaper competitor yet")
        if p is None:
            return Move("anchor", None, [("discount", {"qty": qty})], "price already at the goal; asking for any flexibility")
        return Move("anchor", p, [("anchor", {"qty": qty, "price": p, "cur": s.currency})], why)
    if tactic == "volume":
        base = s.last_proposed if s.last_proposed is not None else goal
        p = _within((base + s.price) / 2, s)
        if p is None:
            return Move("volume", None, [("tiers", {"t1": int(qty * 1.5), "t2": qty * 2})], "asking for volume tiers")
        return Move("volume", p, [("volume", {"qty": qty, "price": p, "cur": s.currency})], "the whole order with one supplier: volume discount")
    if tactic == "payment":
        base = s.last_proposed if s.last_proposed is not None else goal
        p = _within((base + s.price) / 2, s) or _within(s.price * Decimal("0.99"), s)
        if p is None:
            return Move("bafo", None, [("bafo", {})], "no room left on price; asking for best and final")
        prepay = (s.buyer_max_deposit is not None and s.seller_deposit is not None and s.buyer_max_deposit > s.seller_deposit)
        if prepay:
            pct = format(s.buyer_max_deposit.normalize(), "f")
            return Move("payment", p, [("prepay", {"pct": pct, "price": p, "cur": s.currency})],
                        f"offering {pct}% prepayment (inside the buyer's limit) for a lower price", deposit_offer=s.buyer_max_deposit)
        return Move("payment", p, [("fastpay", {"price": p, "cur": s.currency})], "offering fast payment on delivery for a lower price",
                    fast_payment=True)
    return Move("bafo", None, [("bafo", {})], "rounds done: best and final offer")
