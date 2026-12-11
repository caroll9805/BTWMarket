"""Dynamic specification engine: arbitrary products, no schema change per category.

A spec is a list of typed attributes stored as rows in `specification_attributes`.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from decimal import Decimal

ALLOWED_TYPES = {"text", "number", "boolean", "enum", "list", "date", "dimension"}


@dataclass
class SpecAttribute:
    key: str
    value: object
    type: str = "text"
    unit: str | None = None
    mandatory: bool = True
    match_kind: str = "equals"  # equals | min | max | contains
    source: str = "buyer"  # buyer | ai_extracted | supplier
    confirmed: bool = False

    def validate(self):
        if not self.key or not self.key.replace("_", "").isalnum():
            raise ValueError(f"Invalid attribute key: {self.key!r}")
        if self.type not in ALLOWED_TYPES:
            raise ValueError(f"Invalid attribute type: {self.type}")
        if self.type == "number":
            Decimal(str(self.value))
        if self.match_kind not in {"equals", "min", "max", "contains"}:
            raise ValueError(f"Invalid match kind: {self.match_kind}")
        return self


@dataclass
class ProcurementBrief:
    product: str
    quantity: int
    attributes: list[SpecAttribute] = field(default_factory=list)
    quantity_unit: str = "pcs"
    destination_city: str | None = None
    destination_country: str = "UZ"
    required_arrival: str | None = None  # ISO date
    budget_amount: str | None = None
    budget_currency: str | None = None
    preferred_origins: list[str] = field(default_factory=list)
    excluded_origins: list[str] = field(default_factory=list)
    customization: str | None = None
    packaging: str | None = None
    required_documents: list[str] = field(default_factory=list)
    certifications: list[str] = field(default_factory=list)
    additional_conditions: list[str] = field(default_factory=list)
    language: str = "en"

    def validate(self):
        if not self.product:
            raise ValueError("product is required")
        if int(self.quantity) <= 0:
            raise ValueError("quantity must be positive")
        keys = set()
        for a in self.attributes:
            a.validate()
            if a.key in keys:
                raise ValueError(f"Duplicate attribute: {a.key}")
            keys.add(a.key)
        return self

    def to_dict(self):
        return asdict(self)

    @staticmethod
    def from_dict(d: dict) -> "ProcurementBrief":
        d = dict(d)
        d["attributes"] = [SpecAttribute(**a) for a in d.get("attributes", [])]
        return ProcurementBrief(**d)

    def missing_fields(self) -> list[str]:
        missing = []
        if not self.destination_city:
            missing.append("destination_city")
        if not self.required_arrival:
            missing.append("required_arrival")
        return missing
