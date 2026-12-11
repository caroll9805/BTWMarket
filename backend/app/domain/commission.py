"""Configurable platform commission and transparent fee breakdown."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from .money import Money


@dataclass
class CommissionRule:
    """Rules are loaded from the DB (commission_rules); most specific match wins."""
    id: str
    percent: Decimal = Decimal("0")
    fixed: Decimal = Decimal("0")
    currency: str = "USD"
    min_fee: Decimal | None = None
    max_fee: Decimal | None = None
    plan: str | None = None
    category: str | None = None
    min_order_value: Decimal | None = None

    def specificity(self):
        return sum(x is not None for x in (self.plan, self.category, self.min_order_value))


def select_rule(rules: list[CommissionRule], plan: str, category: str | None, order_value: Decimal) -> CommissionRule | None:
    eligible = [r for r in rules
                if (r.plan is None or r.plan == plan)
                and (r.category is None or r.category == category)
                and (r.min_order_value is None or order_value >= r.min_order_value)]
    if not eligible:
        return None
    return sorted(eligible, key=lambda r: (r.specificity(), r.min_order_value or 0), reverse=True)[0]


def compute_commission(rule: CommissionRule, subtotal: Money) -> Money:
    if rule.currency != subtotal.currency and rule.fixed:
        raise ValueError("Fixed commission currency must match subtotal currency (convert first)")
    fee = subtotal.amount * rule.percent / Decimal(100) + rule.fixed
    if rule.min_fee is not None:
        fee = max(fee, rule.min_fee)
    if rule.max_fee is not None:
        fee = min(fee, rule.max_fee)
    return Money(fee.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP), subtotal.currency)


def fee_breakdown(product: Money, shipping: Money | None, insurance: Money | None, customs: Money | None,
                  platform_fee: Money, processing_fee: Money | None, other: Money | None = None) -> dict:
    cur = product.currency
    items = [("product_subtotal", product), ("shipping", shipping), ("insurance", insurance),
             ("customs_and_taxes", customs), ("platform_service_fee", platform_fee),
             ("payment_processing_fee", processing_fee), ("other", other)]
    total = Money.zero(cur)
    rows = []
    for name, m in items:
        if m is None:
            rows.append({"item": name, "amount": None, "status": "not_yet_available"})
            continue
        total = total + m
        rows.append({"item": name, "amount": str(m.rounded().amount), "currency": cur})
    return {"rows": rows, "estimated_payable": str(total.rounded().amount), "currency": cur,
            "complete": all(r["amount"] is not None for r in rows if r["item"] != "other")}
