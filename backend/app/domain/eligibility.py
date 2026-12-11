"""Requirement matching: classify each brief requirement against a quotation."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from enum import Enum


class MatchStatus(str, Enum):
    SATISFIED = "fully_satisfied"
    PARTIAL = "partially_satisfied"
    NOT_SATISFIED = "not_satisfied"
    NOT_CONFIRMED = "not_confirmed"


@dataclass
class Requirement:
    key: str
    value: object
    mandatory: bool = True
    kind: str = "equals"  # equals | min | max | contains | deadline


@dataclass
class RequirementMatch:
    key: str
    required: object
    offered: object
    status: MatchStatus
    mandatory: bool
    note: str = ""

    def as_dict(self):
        return {"key": self.key, "required": _s(self.required), "offered": _s(self.offered),
                "status": self.status.value, "mandatory": self.mandatory, "note": self.note}


def _s(v):
    if isinstance(v, (date, Decimal)):
        return str(v)
    return v


def _norm(v):
    return str(v).strip().lower() if v is not None else None


def match_requirement(req: Requirement, offered) -> RequirementMatch:
    if offered is None or offered == "":
        return RequirementMatch(req.key, req.value, offered, MatchStatus.NOT_CONFIRMED, req.mandatory,
                                "Supplier has not confirmed this requirement")
    if req.kind == "deadline":
        ok = offered <= req.value
        return RequirementMatch(req.key, req.value, offered,
                                MatchStatus.SATISFIED if ok else MatchStatus.NOT_SATISFIED, req.mandatory,
                                "" if ok else f"Estimated arrival {offered} is after required {req.value}")
    if req.kind == "min":
        ok = Decimal(str(offered)) >= Decimal(str(req.value))
        return RequirementMatch(req.key, req.value, offered, MatchStatus.SATISFIED if ok else MatchStatus.NOT_SATISFIED, req.mandatory)
    if req.kind == "max":
        ok = Decimal(str(offered)) <= Decimal(str(req.value))
        return RequirementMatch(req.key, req.value, offered, MatchStatus.SATISFIED if ok else MatchStatus.NOT_SATISFIED, req.mandatory)
    if req.kind == "contains":
        req_set = {_norm(x) for x in (req.value if isinstance(req.value, list) else [req.value])}
        off_set = {_norm(x) for x in (offered if isinstance(offered, list) else [offered])}
        if req_set <= off_set:
            st = MatchStatus.SATISFIED
        elif req_set & off_set:
            st = MatchStatus.PARTIAL
        else:
            st = MatchStatus.NOT_SATISFIED
        return RequirementMatch(req.key, req.value, offered, st, req.mandatory)
    ok = _norm(req.value) == _norm(offered)
    return RequirementMatch(req.key, req.value, offered, MatchStatus.SATISFIED if ok else MatchStatus.NOT_SATISFIED, req.mandatory)


def evaluate(requirements: list[Requirement], offered: dict) -> dict:
    matches = [match_requirement(r, offered.get(r.key)) for r in requirements]
    failed_mandatory = [m.key for m in matches if m.mandatory and m.status == MatchStatus.NOT_SATISFIED]
    unconfirmed_mandatory = [m.key for m in matches if m.mandatory and m.status in (MatchStatus.NOT_CONFIRMED, MatchStatus.PARTIAL)]
    scored = [m for m in matches]
    weights = {MatchStatus.SATISFIED: 1, MatchStatus.PARTIAL: 0.5, MatchStatus.NOT_CONFIRMED: 0.25, MatchStatus.NOT_SATISFIED: 0}
    score = sum(weights[m.status] for m in scored) / len(scored) if scored else 0
    if failed_mandatory:
        eligibility = "ineligible"
    elif unconfirmed_mandatory:
        eligibility = "conditionally_eligible"
    else:
        eligibility = "fully_eligible"
    return {
        "eligibility": eligibility,
        "compliance_score": round(score, 4),
        "failed_mandatory": failed_mandatory,
        "unconfirmed_mandatory": unconfirmed_mandatory,
        "matches": [m.as_dict() for m in matches],
    }
