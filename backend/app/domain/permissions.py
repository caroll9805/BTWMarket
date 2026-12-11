"""Agent authority model. Every agent action is checked here BEFORE execution."""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from enum import IntEnum


class AutonomyMode(IntEnum):
    RESEARCH_ONLY = 1
    CONTACT_SUPPLIERS = 2
    NEGOTIATE = 3
    NEGOTIATE_WITHIN_RANGE = 4
    PREPARE_AGREEMENT = 5


# Minimum mode required for each agent action
ACTION_MIN_MODE = {
    "search_suppliers": AutonomyMode.RESEARCH_ONLY,
    "analyze_products": AutonomyMode.RESEARCH_ONLY,
    "send_rfq": AutonomyMode.CONTACT_SUPPLIERS,
    "send_clarification": AutonomyMode.CONTACT_SUPPLIERS,
    "request_discount": AutonomyMode.NEGOTIATE,
    "counter_offer": AutonomyMode.NEGOTIATE_WITHIN_RANGE,
    "draft_contract": AutonomyMode.PREPARE_AGREEMENT,
    "prepare_payment_instructions": AutonomyMode.PREPARE_AGREEMENT,
}

# Never permitted to the agent, at any mode. Require explicit human action.
FORBIDDEN_FOR_AGENT = {
    "accept_contract", "sign_contract", "commit_funds", "execute_payment",
    "agree_unapproved_price", "change_essential_spec", "make_legal_representation",
    "accept_material_term_change",
}


@dataclass
class AgentPolicy:
    mode: AutonomyMode = AutonomyMode.RESEARCH_ONLY
    max_unit_price: Decimal | None = None
    target_unit_price: Decimal | None = None
    currency: str = "USD"
    allowed_payment_terms: list[str] = field(default_factory=list)
    max_messages_per_supplier: int = 6
    require_approval_for_first_contact: bool = True
    paused: bool = False


@dataclass
class Decision:
    allowed: bool
    reason: str
    needs_human_approval: bool = False


def check_action(policy: AgentPolicy, action: str, context: dict | None = None) -> Decision:
    context = context or {}
    if action in FORBIDDEN_FOR_AGENT:
        return Decision(False, f"'{action}' is a binding commitment and always requires the buyer", needs_human_approval=True)
    if policy.paused:
        return Decision(False, "Workflow is paused by the buyer")
    if action not in ACTION_MIN_MODE:
        return Decision(False, f"Unknown action '{action}' — denied by default")
    required = ACTION_MIN_MODE[action]
    if policy.mode < required:
        return Decision(False, f"'{action}' requires mode {required.name}, current mode is {policy.mode.name}")

    if action in ("send_rfq", "send_clarification"):
        if context.get("messages_sent", 0) >= policy.max_messages_per_supplier:
            return Decision(False, "Per-supplier message limit reached")
        if policy.require_approval_for_first_contact and context.get("first_contact") and not context.get("approved_by_buyer"):
            return Decision(False, "First contact with supplier requires buyer approval", needs_human_approval=True)

    if action == "counter_offer":
        price = context.get("proposed_unit_price")
        if price is None or policy.max_unit_price is None:
            return Decision(False, "Counter-offers need an approved price ceiling")
        if Decimal(str(price)) > policy.max_unit_price:
            return Decision(False, f"Proposed price {price} exceeds approved ceiling {policy.max_unit_price}", needs_human_approval=True)
        if context.get("currency", policy.currency) != policy.currency:
            return Decision(False, "Counter-offer currency differs from approved currency")
        term = context.get("payment_terms")
        if term and policy.allowed_payment_terms and term not in policy.allowed_payment_terms:
            return Decision(False, f"Payment term '{term}' not in approved list", needs_human_approval=True)

    return Decision(True, "Allowed by policy")
