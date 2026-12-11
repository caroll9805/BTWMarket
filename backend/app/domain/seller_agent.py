"""Seller-side negotiation agent for registered BTWMarket sellers.

It answers the buyer's agent instantly, inside rules the seller set:
- never below the seller's floor price (per product, or list/tier price minus max_discount_percent);
- concedes gradually toward the floor over rounds;
- never accepts a deposit below the seller's minimum;
- keeps MOQ unless the seller allows smaller orders.
Neither agent can sign: the result is an offer the buyer selects and the seller confirms.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal

STEPS = [Decimal("0.35"), Decimal("0.65"), Decimal("0.9"), Decimal("1")]  # share of (current - floor) given per round


def _q(x: Decimal) -> Decimal:
    return x.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


@dataclass
class SellerRules:
    auto_negotiate: bool = True
    max_discount_percent: Decimal = Decimal("10")
    min_deposit_percent: Decimal = Decimal("30")
    allow_below_moq: bool = False
    payment_terms: str = "deposit, balance before shipment"
    quote_valid_days: int = 7
    # Faster-payment trade-off: extra discount below the floor when the buyer pays more up front (or pays fast on delivery: half)
    prepay_discount_percent: Decimal = Decimal("2")
    prepay_min_deposit_percent: Decimal = Decimal("50")

    @staticmethod
    def from_dict(d: dict | None) -> "SellerRules":
        d = d or {}
        return SellerRules(
            auto_negotiate=bool(d.get("auto_negotiate", True)),
            max_discount_percent=Decimal(str(d.get("max_discount_percent", 10))),
            min_deposit_percent=Decimal(str(d.get("min_deposit_percent", 30))),
            allow_below_moq=bool(d.get("allow_below_moq", False)),
            payment_terms=d.get("payment_terms") or "deposit, balance before shipment",
            quote_valid_days=int(d.get("quote_valid_days", 7)),
            prepay_discount_percent=Decimal(str(d.get("prepay_discount_percent", 2))),
            prepay_min_deposit_percent=Decimal(str(d.get("prepay_min_deposit_percent", 50))),
        )


@dataclass
class Catalog:
    list_price: Decimal
    currency: str
    moq: int = 1
    tiers: list = field(default_factory=list)  # [{"min_qty": int, "price": str}]
    floor_price: Decimal | None = None
    lead_days: int | None = None
    incoterm: str = "EXW"


def price_for_qty(c: Catalog, qty: int) -> Decimal:
    price = Decimal(c.list_price)
    for t in sorted(c.tiers or [], key=lambda t: int(t["min_qty"])):
        if qty >= int(t["min_qty"]):
            price = Decimal(str(t["price"]))
    return price


def floor_for_qty(c: Catalog, r: SellerRules, qty: int) -> Decimal:
    by_discount = price_for_qty(c, qty) * (Decimal(100) - r.max_discount_percent) / Decimal(100)
    if c.floor_price is not None:
        return _q(max(Decimal(c.floor_price), Decimal("0.01")))
    return _q(by_discount)


def opening_offer(c: Catalog, r: SellerRules, qty: int) -> dict:
    moq_ok = qty >= c.moq or r.allow_below_moq
    return {"unit_price": _q(price_for_qty(c, qty)), "currency": c.currency, "moq": c.moq, "deposit_percent": r.min_deposit_percent,
            "lead_days": c.lead_days, "incoterm": c.incoterm, "payment_terms": f"{format(r.min_deposit_percent.normalize(), "f")}% {r.payment_terms}",
            "moq_ok": moq_ok, "valid_days": r.quote_valid_days}


def payment_bonus(r: SellerRules, buyer_deposit: Decimal | None, fast_payment: bool = False) -> Decimal:
    """Percent the seller gives below its floor for faster money: full for a big prepayment, half for paying on delivery."""
    if buyer_deposit is not None and Decimal(buyer_deposit) >= r.prepay_min_deposit_percent:
        return r.prepay_discount_percent
    if fast_payment:
        return r.prepay_discount_percent / 2
    return Decimal(0)


def respond(c: Catalog, r: SellerRules, qty: int, current_price: Decimal, round_no: int,
            buyer_price: Decimal | None = None, buyer_deposit: Decimal | None = None, final: bool = False,
            fast_payment: bool = False) -> dict:
    """React to the buyer agent's message. Returns the seller's new terms and a decision."""
    bonus = payment_bonus(r, buyer_deposit, fast_payment)
    floor = _q(floor_for_qty(c, r, qty) * (Decimal(100) - bonus) / Decimal(100))
    current = Decimal(current_price)
    deposit = r.min_deposit_percent if buyer_deposit is None else max(Decimal(buyer_deposit), r.min_deposit_percent)
    base = {"currency": c.currency, "moq": c.moq if not r.allow_below_moq else min(c.moq, qty), "deposit_percent": deposit,
            "lead_days": c.lead_days, "incoterm": c.incoterm, "payment_terms": f"{format(deposit.normalize(), "f")}% {r.payment_terms}"}

    if buyer_price is not None and Decimal(buyer_price) >= floor:
        price = min(Decimal(buyer_price), current)
        return {**base, "decision": "accept", "unit_price": _q(price), "reason": "Buyer price is within the seller's limits"}
    if current <= floor:
        return {**base, "decision": "final", "unit_price": _q(current), "reason": "Already at the seller's lowest price"}
    step = Decimal(1) if final else STEPS[min(round_no, len(STEPS) - 1)]
    target = floor if buyer_price is None else max(floor, Decimal(buyer_price))
    new = _q(current - (current - target) * step)
    new = max(new, floor)
    return {**base, "decision": "final" if (final or new == floor) else "counter", "unit_price": new,
            "reason": "Best and final price" if final else "Counter-offer within the seller's limits"}


SELLER_TEXT = {
    "ru": {"accept": "Согласны на {price} {cur} за единицу.", "counter": "Можем предложить {price} {cur} за единицу.",
           "final": "Наша лучшая и окончательная цена — {price} {cur} за единицу.",
           "terms": "MOQ {moq}, предоплата {dep}%, срок {lead} дн., {inc}."},
    "uz": {"accept": "1 dona uchun {price} {cur} narxga roziymiz.", "counter": "1 dona uchun {price} {cur} taklif qila olamiz.",
           "final": "Eng yaxshi va yakuniy narximiz — 1 dona uchun {price} {cur}.",
           "terms": "Eng kam buyurtma {moq}, oldindan to‘lov {dep}%, muddat {lead} kun, {inc}."},
    "en": {"accept": "We accept {price} {cur} per unit.", "counter": "We can offer {price} {cur} per unit.",
           "final": "Our best and final price is {price} {cur} per unit.",
           "terms": "MOQ {moq}, deposit {dep}%, lead time {lead} days, {inc}."},
}


def seller_message(lang: str, resp: dict) -> str:
    L = SELLER_TEXT.get(lang, SELLER_TEXT["ru"])
    key = {"accept": "accept", "counter": "counter", "final": "final"}.get(resp.get("decision"), "counter")
    lead = resp.get("lead_days") if resp.get("lead_days") is not None else "?"
    return (L[key].format(price=resp["unit_price"], cur=resp["currency"]) + " " +
            L["terms"].format(moq=resp["moq"], dep=format(Decimal(resp["deposit_percent"]).normalize(), "f"), lead=lead, inc=resp["incoterm"]))
