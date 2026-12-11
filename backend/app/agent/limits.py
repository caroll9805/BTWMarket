"""Hard per-deal limits set by the buyer. Pure functions, no database: the orchestrator, the negotiation guard and the
analyst all call these, and the tests prove that nothing outside the limits is ever proposed, accepted or recommended.

Fail closed: when a limit is set and an offer can't be checked against it (unknown arrival date, no exchange rate),
the offer counts as outside the limits.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from ..domain.money import Money, MoneyError, RateTable

PRICE = "price_above_max"
LATE = "arrives_after_deadline"
ARRIVAL_UNKNOWN = "arrival_unknown"
COUNTRY = "country_not_allowed"
DEPOSIT = "prepayment_above_max"
CURRENCY = "no_exchange_rate"


@dataclass
class DealLimits:
    max_unit_price: Decimal | None = None
    currency: str = "UZS"
    latest_delivery: date | None = None
    allowed_countries: list[str] = field(default_factory=list)  # ISO-2; empty = any country
    max_deposit_percent: Decimal | None = None

    @staticmethod
    def from_policy(policy: dict, required_arrival: str | None = None) -> "DealLimits":
        p = policy or {}
        latest = p.get("latest_delivery") or required_arrival
        return DealLimits(
            max_unit_price=Decimal(str(p["max_unit_price"])) if p.get("max_unit_price") not in (None, "") else None,
            currency=(p.get("currency") or "UZS").upper(),
            latest_delivery=date.fromisoformat(str(latest)[:10]) if latest else None,
            allowed_countries=[c.upper() for c in (p.get("allowed_countries") or [])],
            max_deposit_percent=Decimal(str(p["max_deposit_percent"])) if p.get("max_deposit_percent") not in (None, "") else None,
        )

    def as_dict(self) -> dict:
        return {"max_unit_price": str(self.max_unit_price) if self.max_unit_price is not None else None, "currency": self.currency,
                "latest_delivery": self.latest_delivery.isoformat() if self.latest_delivery else None,
                "allowed_countries": self.allowed_countries,
                "max_deposit_percent": str(self.max_deposit_percent) if self.max_deposit_percent is not None else None}


@dataclass
class OfferTerms:
    unit_price: Decimal | None
    currency: str
    arrival: date | None = None
    origin_country: str | None = None
    deposit_percent: Decimal | None = None


def to_limit_currency(amount: Decimal, currency: str, limits: DealLimits, rates: RateTable | None) -> Decimal | None:
    if currency.upper() == limits.currency:
        return amount
    if rates is None:
        return None
    try:
        return rates.convert(Money(amount, currency), limits.currency)[0].amount
    except MoneyError:
        return None


def violations(o: OfferTerms, limits: DealLimits, rates: RateTable | None = None) -> list[str]:
    """Every limit this offer breaks (empty list = inside the buyer's limits)."""
    out: list[str] = []
    if limits.max_unit_price is not None:
        if o.unit_price is None:
            out.append(PRICE)
        else:
            p = to_limit_currency(Decimal(o.unit_price), o.currency, limits, rates)
            if p is None:
                out.append(CURRENCY)
            elif p > limits.max_unit_price:
                out.append(PRICE)
    if limits.latest_delivery is not None:
        if o.arrival is None:
            out.append(ARRIVAL_UNKNOWN)
        elif o.arrival > limits.latest_delivery:
            out.append(LATE)
    if limits.allowed_countries and (o.origin_country or "").upper() not in limits.allowed_countries:
        out.append(COUNTRY)
    if limits.max_deposit_percent is not None and o.deposit_percent is not None and Decimal(o.deposit_percent) > limits.max_deposit_percent:
        out.append(DEPOSIT)
    return out


def within(o: OfferTerms, limits: DealLimits, rates: RateTable | None = None) -> bool:
    return not violations(o, limits, rates)


def counter_allowed(proposed_unit_price: Decimal, currency: str, limits: DealLimits, rates: RateTable | None = None) -> bool:
    """The agent may only propose (and so commit the buyer to) a price at or below the buyer's maximum."""
    if limits.max_unit_price is None:
        return True
    p = to_limit_currency(Decimal(proposed_unit_price), currency, limits, rates)
    return p is not None and p <= limits.max_unit_price


def clamp_counter(proposed_unit_price: Decimal, currency: str, limits: DealLimits, rates: RateTable | None = None) -> Decimal | None:
    """A counter-offer the agent wants to send, made safe: unchanged when allowed, otherwise None (do not send)."""
    return Decimal(proposed_unit_price) if counter_allowed(proposed_unit_price, currency, limits, rates) else None
