"""Procurement order state machine. Persisted via workflow_instances / workflow_events tables."""
from __future__ import annotations

from enum import Enum


class OrderStatus(str, Enum):
    DRAFT = "draft"
    REQUIREMENTS_APPROVED = "requirements_approved"
    SOURCING = "sourcing"
    SUPPLIER_CONTACTED = "supplier_contacted"
    NEGOTIATION = "negotiation"
    QUOTATIONS_RECEIVED = "quotations_received"
    AWAITING_SELECTION = "awaiting_buyer_selection"
    CONTRACT_PREPARATION = "contract_preparation"
    AWAITING_SIGNATURE = "awaiting_signature"
    AWAITING_PAYMENT = "awaiting_payment"
    PAYMENT_CONFIRMED = "payment_confirmed"
    PRODUCTION = "production"
    READY_FOR_SHIPMENT = "ready_for_shipment"
    IN_TRANSIT = "in_transit"
    CUSTOMS = "customs_processing"
    OUT_FOR_DELIVERY = "out_for_delivery"
    DELIVERED = "delivered"
    INSPECTION = "inspection"
    COMPLETED = "completed"
    DISPUTED = "disputed"
    CANCELLED = "cancelled"
    REFUNDED = "refunded"


S = OrderStatus
TRANSITIONS: dict[OrderStatus, set[OrderStatus]] = {
    S.DRAFT: {S.REQUIREMENTS_APPROVED, S.CANCELLED},
    S.REQUIREMENTS_APPROVED: {S.SOURCING, S.DRAFT, S.CANCELLED},
    S.SOURCING: {S.SUPPLIER_CONTACTED, S.QUOTATIONS_RECEIVED, S.CANCELLED},
    S.SUPPLIER_CONTACTED: {S.NEGOTIATION, S.QUOTATIONS_RECEIVED, S.CANCELLED},
    S.NEGOTIATION: {S.QUOTATIONS_RECEIVED, S.CANCELLED},
    S.QUOTATIONS_RECEIVED: {S.NEGOTIATION, S.AWAITING_SELECTION, S.CANCELLED},
    S.AWAITING_SELECTION: {S.CONTRACT_PREPARATION, S.NEGOTIATION, S.CANCELLED},
    S.CONTRACT_PREPARATION: {S.AWAITING_SIGNATURE, S.AWAITING_SELECTION, S.CANCELLED},
    S.AWAITING_SIGNATURE: {S.AWAITING_PAYMENT, S.CONTRACT_PREPARATION, S.CANCELLED},
    S.AWAITING_PAYMENT: {S.PAYMENT_CONFIRMED, S.CANCELLED},
    S.PAYMENT_CONFIRMED: {S.PRODUCTION, S.READY_FOR_SHIPMENT, S.DISPUTED, S.REFUNDED},
    S.PRODUCTION: {S.READY_FOR_SHIPMENT, S.DISPUTED},
    S.READY_FOR_SHIPMENT: {S.IN_TRANSIT, S.DISPUTED},
    S.IN_TRANSIT: {S.CUSTOMS, S.OUT_FOR_DELIVERY, S.DELIVERED, S.DISPUTED},
    S.CUSTOMS: {S.OUT_FOR_DELIVERY, S.DELIVERED, S.DISPUTED},
    S.OUT_FOR_DELIVERY: {S.DELIVERED, S.DISPUTED},
    S.DELIVERED: {S.INSPECTION, S.COMPLETED, S.DISPUTED},
    S.INSPECTION: {S.COMPLETED, S.DISPUTED},
    S.DISPUTED: {S.COMPLETED, S.REFUNDED, S.INSPECTION},
    S.COMPLETED: set(),
    S.CANCELLED: set(),
    S.REFUNDED: set(),
}

# Transitions that can only be triggered by a human/verified external event, never by an agent.
HUMAN_GATED = {
    (S.DRAFT, S.REQUIREMENTS_APPROVED): "buyer",
    (S.AWAITING_SELECTION, S.CONTRACT_PREPARATION): "buyer",
    (S.AWAITING_SIGNATURE, S.AWAITING_PAYMENT): "signature_provider",
    (S.AWAITING_PAYMENT, S.PAYMENT_CONFIRMED): "payment_provider",
    (S.DELIVERED, S.COMPLETED): "buyer",
    (S.INSPECTION, S.COMPLETED): "buyer",
}

ACTOR_TYPES = {"buyer", "agent", "admin", "payment_provider", "signature_provider", "logistics_partner", "system"}


class TransitionError(Exception):
    pass


def can_transition(current: OrderStatus, target: OrderStatus, actor: str) -> tuple[bool, str]:
    if actor not in ACTOR_TYPES:
        return False, f"Unknown actor type '{actor}'"
    if target not in TRANSITIONS.get(current, set()):
        return False, f"Transition {current.value} -> {target.value} is not allowed"
    gate = HUMAN_GATED.get((current, target))
    if gate and actor not in (gate, "admin"):
        return False, f"Transition {current.value} -> {target.value} must be performed by {gate}"
    if target == S.COMPLETED and actor == "logistics_partner":
        return False, "Order cannot be completed by a shipping update; buyer acceptance required"
    return True, "ok"


def transition(current: OrderStatus, target: OrderStatus, actor: str) -> OrderStatus:
    ok, msg = can_transition(current, target, actor)
    if not ok:
        raise TransitionError(msg)
    return target


SHIPMENT_TRANSITIONS = {
    "created": {"pickup_confirmed", "exception"},
    "pickup_confirmed": {"export_departed", "in_transit", "exception"},
    "export_departed": {"in_transit", "exception"},
    "in_transit": {"in_transit", "customs_processing", "arrived", "exception"},
    "customs_processing": {"arrived", "exception"},
    "arrived": {"out_for_delivery", "delivered", "exception"},
    "out_for_delivery": {"delivered", "exception"},
    "exception": {"in_transit", "customs_processing", "arrived", "out_for_delivery", "delivered"},
    "delivered": set(),
}


def can_shipment_transition(current: str, target: str) -> bool:
    return target in SHIPMENT_TRANSITIONS.get(current, set())
