"""Total Landed Cost calculation — deterministic, auditable, status-aware."""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from enum import Enum

from .incoterms import INCOTERMS, components_buyer_pays
from .money import Money, RateTable


class CostStatus(str, Enum):
    CONFIRMED = "confirmed"      # stated in a written supplier/provider quotation
    ESTIMATED = "estimated"      # computed from rules/rates, not confirmed by provider
    UNAVAILABLE = "unavailable"  # not known yet
    INCLUDED = "included"        # included in another line per the quotation/Incoterm


class CostComponent(str, Enum):
    PRODUCT = "product"
    CUSTOMIZATION = "customization"
    PACKAGING = "packaging"
    ORIGIN_TRANSPORT = "origin_transport"
    INTERNATIONAL_FREIGHT = "international_freight"
    INSURANCE = "insurance"
    CUSTOMS_DUTY = "customs_duty"
    IMPORT_VAT = "import_vat"
    CUSTOMS_BROKERAGE = "customs_brokerage"
    LOCAL_DELIVERY = "local_delivery"
    PLATFORM_FEE = "platform_fee"
    PAYMENT_PROCESSING = "payment_processing"
    OTHER = "other"


@dataclass
class CostLine:
    component: CostComponent
    status: CostStatus
    amount: Money | None = None
    note: str = ""
    source_ref: str | None = None  # message id / document id that confirms the line


@dataclass
class LandedCostResult:
    target_currency: str
    lines: list[dict]
    total_known: Money
    confirmed_total: Money
    estimated_total: Money
    missing_components: list[str]
    is_complete: bool
    rates_used: list[dict] = field(default_factory=list)

    def as_dict(self):
        return {
            "target_currency": self.target_currency,
            "lines": self.lines,
            "total_known": str(self.total_known.rounded().amount),
            "confirmed_total": str(self.confirmed_total.rounded().amount),
            "estimated_total": str(self.estimated_total.rounded().amount),
            "missing_components": self.missing_components,
            "is_complete": self.is_complete,
            "rates_used": self.rates_used,
        }


def calculate_landed_cost(
    lines: list[CostLine],
    incoterm: str,
    target_currency: str,
    rates: RateTable,
) -> LandedCostResult:
    if incoterm.upper() not in INCOTERMS:
        raise ValueError(f"Unsupported Incoterm: {incoterm}")
    required = components_buyer_pays(incoterm)
    zero = Money.zero(target_currency)
    total, confirmed, estimated = zero, zero, zero
    out_lines, rates_used = [], []
    present = set()

    for line in lines:
        present.add(line.component.value)
        converted = None
        if line.amount is not None and line.status in (CostStatus.CONFIRMED, CostStatus.ESTIMATED):
            converted, rate = rates.convert(line.amount, target_currency)
            rates_used.append({"from": line.amount.currency, "to": target_currency, "rate": str(rate.rate),
                               "source": rate.source, "as_of": rate.as_of.isoformat()})
            total = total + converted
            if line.status == CostStatus.CONFIRMED:
                confirmed = confirmed + converted
            else:
                estimated = estimated + converted
        out_lines.append({
            "component": line.component.value,
            "status": line.status.value,
            "original_amount": str(line.amount.amount) if line.amount else None,
            "original_currency": line.amount.currency if line.amount else None,
            "converted_amount": str(converted.rounded().amount) if converted else None,
            "note": line.note,
            "source_ref": line.source_ref,
        })

    missing = []
    for comp in required:
        matches = [l for l in lines if l.component.value == comp]
        if not matches or all(l.status == CostStatus.UNAVAILABLE for l in matches):
            missing.append(comp)

    return LandedCostResult(
        target_currency=target_currency.upper(),
        lines=out_lines,
        total_known=total,
        confirmed_total=confirmed,
        estimated_total=estimated,
        missing_components=missing,
        is_complete=not missing,
        rates_used=rates_used,
    )


def unit_cost(total: Money, quantity: int) -> Money:
    if quantity <= 0:
        raise ValueError("quantity must be positive")
    return Money(total.amount / Decimal(quantity), total.currency)
