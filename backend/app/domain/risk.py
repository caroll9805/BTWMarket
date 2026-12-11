"""Supplier verification & risk engine. Produces explainable signals, never an unexplained score."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .ranking import VERIFICATION_LEVELS

FREE_MAIL = {"gmail.com", "yahoo.com", "hotmail.com", "outlook.com", "qq.com", "163.com", "126.com", "mail.ru", "yandex.ru"}


@dataclass
class SupplierEvidence:
    name: str
    website: str | None = None
    email: str | None = None
    address: str | None = None
    registration_number: str | None = None
    registration_verified_source: str | None = None  # e.g. official registry URL checked by an admin
    documents_reviewed: list[str] = field(default_factory=list)  # e.g. business_license, iso9001
    factory_evidence: list[str] = field(default_factory=list)  # audit report, factory photos w/ source
    completed_platform_orders: int = 0
    disputes_lost: int = 0
    claims_manufacturer: bool = False
    years_in_business: int | None = None
    sanctions_screened: bool = False
    sanctions_hit: bool = False
    message_flags: list[str] = field(default_factory=list)


def _domain(url_or_email: str | None) -> str | None:
    if not url_or_email:
        return None
    s = url_or_email.lower()
    if "@" in s:
        return s.split("@", 1)[1]
    s = re.sub(r"^https?://", "", s)
    return s.split("/")[0].removeprefix("www.")


def verification_level(e: SupplierEvidence) -> tuple[str, list[str]]:
    """Return highest level fully supported by evidence, plus the evidence trail."""
    trail = []
    level = "unverified"
    if e.website and e.address and e.email:
        level = "basic_info_checked"
        trail.append("Website, address and email present")
    if level == "basic_info_checked" and e.registration_number and e.registration_verified_source:
        level = "business_identity_checked"
        trail.append(f"Registration {e.registration_number} checked at {e.registration_verified_source}")
    if level == "business_identity_checked" and e.documents_reviewed:
        level = "documents_reviewed"
        trail.append("Documents reviewed: " + ", ".join(e.documents_reviewed))
    if level == "documents_reviewed" and e.claims_manufacturer and e.factory_evidence:
        level = "verified_manufacturer"
        trail.append("Factory evidence: " + ", ".join(e.factory_evidence))
    if VERIFICATION_LEVELS.index(level) >= VERIFICATION_LEVELS.index("business_identity_checked") and e.completed_platform_orders >= 3:
        level = "transaction_history_established"
        trail.append(f"{e.completed_platform_orders} completed platform orders")
    return level, trail


def assess(e: SupplierEvidence) -> dict:
    signals = []  # (severity, code, explanation)
    if e.sanctions_hit:
        signals.append(("blocker", "sanctions_match", "Potential match on a sanctions / restricted-party list. Transaction must not proceed until compliance review clears it."))
    if not e.sanctions_screened:
        signals.append(("medium", "not_screened", "Sanctions screening has not been performed (no screening provider configured or not yet run)."))
    if _domain(e.email) in FREE_MAIL:
        signals.append(("medium", "free_email", "Supplier uses a free webmail address rather than a company domain."))
    if e.email and e.website and _domain(e.email) not in FREE_MAIL and _domain(e.email) != _domain(e.website):
        signals.append(("low", "domain_mismatch", "Email domain differs from website domain."))
    if e.claims_manufacturer and not e.factory_evidence:
        signals.append(("medium", "unproven_manufacturer", "Claims to be a manufacturer but no factory evidence has been provided."))
    if e.disputes_lost:
        signals.append(("high", "lost_disputes", f"{e.disputes_lost} dispute(s) resolved against this supplier on the platform."))
    if e.years_in_business is not None and e.years_in_business < 1:
        signals.append(("medium", "new_company", "Company appears to be less than one year old."))
    for f in e.message_flags:
        signals.append(("high", "message_flag", f))
    weights = {"blocker": 1.0, "high": 0.25, "medium": 0.1, "low": 0.03}
    penalty = min(1.0, sum(weights[s[0]] for s in signals))
    level, trail = verification_level(e)
    level_bonus = VERIFICATION_LEVELS.index(level) / (len(VERIFICATION_LEVELS) - 1)
    reliability = max(0.0, round(0.5 * level_bonus + 0.5 * (1 - penalty), 4))
    if any(s[0] == "blocker" for s in signals):
        reliability = 0.0
    risk = "blocked" if reliability == 0 else "high" if reliability < 0.35 else "medium" if reliability < 0.65 else "low"
    return {
        "verification_level": level,
        "evidence_trail": trail,
        "reliability": reliability,
        "risk_level": risk,
        "signals": [{"severity": s, "code": c, "explanation": x} for s, c, x in signals],
        "blocked": risk == "blocked",
    }


SUSPICIOUS_MESSAGE_PATTERNS = [
    (r"(new|changed|updated)\s+(bank|account|beneficiary)", "Supplier requests payment to a new/changed bank account — classic payment-diversion fraud indicator."),
    (r"(western union|moneygram|gift card|crypto|bitcoin|usdt)", "Supplier requests an unusual, hard-to-reverse payment method."),
    (r"(personal account|private account)", "Supplier requests payment to a personal account."),
    (r"100%\s*(advance|prepayment|upfront)", "Supplier demands 100% prepayment."),
]


def scan_message_for_fraud(text: str) -> list[str]:
    t = text.lower()
    return [msg for pat, msg in SUSPICIOUS_MESSAGE_PATTERNS if re.search(pat, t)]
