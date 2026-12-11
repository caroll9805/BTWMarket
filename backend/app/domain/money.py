"""Deterministic money handling. All financial arithmetic in BTWMarket goes through here.

LLMs never perform arithmetic: they only extract numbers as strings, which are parsed here.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

# ISO 4217 minor units. UZS is officially 2 decimals but is used in whole som in practice;
# we keep 2 for auditability and round for display only.
MINOR_UNITS = {"UZS": 2, "USD": 2, "EUR": 2, "CNY": 2, "TRY": 2, "RUB": 2, "INR": 2, "AED": 2, "PLN": 2, "JPY": 0}


class MoneyError(ValueError):
    pass


def to_decimal(value) -> Decimal:
    if isinstance(value, Decimal):
        return value
    if isinstance(value, float):
        # floats are never trusted for money; go via repr string
        value = repr(value)
    try:
        d = Decimal(str(value).replace(",", "").strip())
    except (InvalidOperation, AttributeError) as exc:
        raise MoneyError(f"Not a valid amount: {value!r}") from exc
    if not d.is_finite():
        raise MoneyError(f"Not a finite amount: {value!r}")
    return d


@dataclass(frozen=True)
class Money:
    amount: Decimal
    currency: str

    def __post_init__(self):
        object.__setattr__(self, "amount", to_decimal(self.amount))
        cur = (self.currency or "").upper()
        if len(cur) != 3:
            raise MoneyError(f"Invalid currency code: {self.currency!r}")
        object.__setattr__(self, "currency", cur)

    def _check(self, other: "Money"):
        if other.currency != self.currency:
            raise MoneyError(f"Currency mismatch: {self.currency} vs {other.currency}")

    def __add__(self, other: "Money") -> "Money":
        self._check(other)
        return Money(self.amount + other.amount, self.currency)

    def __sub__(self, other: "Money") -> "Money":
        self._check(other)
        return Money(self.amount - other.amount, self.currency)

    def times(self, factor) -> "Money":
        return Money(self.amount * to_decimal(factor), self.currency)

    def rounded(self) -> "Money":
        places = MINOR_UNITS.get(self.currency, 2)
        q = Decimal(1).scaleb(-places)
        return Money(self.amount.quantize(q, rounding=ROUND_HALF_UP), self.currency)

    @staticmethod
    def zero(currency: str) -> "Money":
        return Money(Decimal(0), currency)

    def __str__(self):
        return f"{self.rounded().amount} {self.currency}"


@dataclass(frozen=True)
class ExchangeRate:
    base: str
    quote: str
    rate: Decimal  # 1 base = rate quote
    source: str
    as_of: datetime


class RateTable:
    """Holds exchange rates; conversion always records which rate was used."""

    def __init__(self, rates: list[ExchangeRate] | None = None):
        self._rates: dict[tuple[str, str], ExchangeRate] = {}
        for r in rates or []:
            self.add(r)

    def add(self, rate: ExchangeRate):
        self._rates[(rate.base.upper(), rate.quote.upper())] = rate

    def get(self, base: str, quote: str) -> ExchangeRate:
        base, quote = base.upper(), quote.upper()
        if base == quote:
            return ExchangeRate(base, quote, Decimal(1), "identity", datetime.min)
        if (base, quote) in self._rates:
            return self._rates[(base, quote)]
        if (quote, base) in self._rates:
            r = self._rates[(quote, base)]
            return ExchangeRate(base, quote, Decimal(1) / r.rate, f"inverse:{r.source}", r.as_of)
        raise MoneyError(f"No exchange rate available for {base}->{quote}")

    def convert(self, money: Money, to_currency: str) -> tuple[Money, ExchangeRate]:
        rate = self.get(money.currency, to_currency)
        return Money(money.amount * rate.rate, to_currency.upper()), rate
