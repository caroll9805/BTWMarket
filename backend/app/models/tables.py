"""SQLAlchemy 2.0 models. Money = NUMERIC(20,6) + ISO currency. Every tenant-owned row has organization_id."""
from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (JSON, Boolean, Date, DateTime, ForeignKey, Index, Integer, Numeric, String, Text, UniqueConstraint,
                        func)
from sqlalchemy import Uuid
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

JSONType = JSON().with_variant(JSONB(), "postgresql")
Money = Numeric(20, 6)


def uid():
    return uuid.uuid4()


class Base(DeclarativeBase):
    pass


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


def pk():
    return mapped_column(Uuid(as_uuid=True), primary_key=True, default=uid)


def fk(target, nullable=False, ondelete="CASCADE"):
    return mapped_column(Uuid(as_uuid=True), ForeignKey(target, ondelete=ondelete), nullable=nullable, index=True)


# ---------------- identity & tenancy ----------------
class User(Base, TimestampMixin):
    __tablename__ = "users"
    id: Mapped[uuid.UUID] = pk()
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True)
    full_name: Mapped[str] = mapped_column(String(200), default="")
    password_hash: Mapped[str] = mapped_column(String(300))
    locale: Mapped[str] = mapped_column(String(5), default="en")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    mfa_secret: Mapped[str | None] = mapped_column(String(64))
    platform_role: Mapped[str | None] = mapped_column(String(50))  # super_admin, finance_admin, ... (None = customer)
    telegram_chat_id: Mapped[str | None] = mapped_column(String(40), index=True)
    telegram_link_code: Mapped[str | None] = mapped_column(String(16), unique=True)
    telegram_state: Mapped[str | None] = mapped_column(String(80))


class Organization(Base, TimestampMixin):
    __tablename__ = "organizations"
    id: Mapped[uuid.UUID] = pk()
    name: Mapped[str] = mapped_column(String(200))
    country: Mapped[str] = mapped_column(String(2), default="UZ")
    tax_id: Mapped[str | None] = mapped_column(String(50))
    default_currency: Mapped[str] = mapped_column(String(3), default="UZS")
    kind: Mapped[str] = mapped_column(String(10), default="buyer")  # buyer | seller
    # What the agent should always apply for this buyer: default limits, preferred suppliers, channels, quality notes
    preferences: Mapped[dict | None] = mapped_column(JSONType, nullable=True)


class OrganizationMember(Base, TimestampMixin):
    __tablename__ = "organization_members"
    __table_args__ = (UniqueConstraint("organization_id", "user_id"),)
    id: Mapped[uuid.UUID] = pk()
    organization_id: Mapped[uuid.UUID] = fk("organizations.id")
    user_id: Mapped[uuid.UUID] = fk("users.id")
    role: Mapped[str] = mapped_column(String(30), default="owner")  # owner, admin, buyer, approver, viewer


class Role(Base):
    __tablename__ = "roles"
    id: Mapped[uuid.UUID] = pk()
    name: Mapped[str] = mapped_column(String(50), unique=True)
    scope: Mapped[str] = mapped_column(String(20), default="platform")  # platform | organization


class Permission(Base):
    __tablename__ = "permissions"
    __table_args__ = (UniqueConstraint("role_id", "code"),)
    id: Mapped[uuid.UUID] = pk()
    role_id: Mapped[uuid.UUID] = fk("roles.id")
    code: Mapped[str] = mapped_column(String(80))  # e.g. payments.confirm, suppliers.verify


# ---------------- subscriptions ----------------
class SubscriptionPlan(Base, TimestampMixin):
    __tablename__ = "subscription_plans"
    id: Mapped[uuid.UUID] = pk()
    code: Mapped[str] = mapped_column(String(30), unique=True)
    name: Mapped[str] = mapped_column(String(100))
    price_monthly: Mapped[Decimal] = mapped_column(Money, default=0)
    price_yearly: Mapped[Decimal] = mapped_column(Money, default=0)
    currency: Mapped[str] = mapped_column(String(3), default="USD")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)


class PlanFeature(Base):
    __tablename__ = "plan_features"
    __table_args__ = (UniqueConstraint("plan_id", "key"),)
    id: Mapped[uuid.UUID] = pk()
    plan_id: Mapped[uuid.UUID] = fk("subscription_plans.id")
    key: Mapped[str] = mapped_column(String(80))  # e.g. max_active_requests, max_agent_mode, ai_messages_per_month
    value: Mapped[dict] = mapped_column(JSONType)  # {"limit": 3} / {"enabled": true} / {"mode": 2}


class Subscription(Base, TimestampMixin):
    __tablename__ = "subscriptions"
    id: Mapped[uuid.UUID] = pk()
    organization_id: Mapped[uuid.UUID] = fk("organizations.id")
    plan_id: Mapped[uuid.UUID] = fk("subscription_plans.id", ondelete="RESTRICT")
    status: Mapped[str] = mapped_column(String(20), default="active")
    period: Mapped[str] = mapped_column(String(10), default="monthly")
    current_period_end: Mapped[date | None] = mapped_column(Date)


class UsageRecord(Base):
    __tablename__ = "usage_records"
    __table_args__ = (Index("ix_usage_org_metric_period", "organization_id", "metric", "period"),)
    id: Mapped[uuid.UUID] = pk()
    organization_id: Mapped[uuid.UUID] = fk("organizations.id")
    metric: Mapped[str] = mapped_column(String(80))
    period: Mapped[str] = mapped_column(String(7))  # YYYY-MM
    quantity: Mapped[int] = mapped_column(Integer, default=0)


# ---------------- procurement ----------------
class ProcurementRequest(Base, TimestampMixin):
    __tablename__ = "procurement_requests"
    id: Mapped[uuid.UUID] = pk()
    organization_id: Mapped[uuid.UUID] = fk("organizations.id")
    created_by: Mapped[uuid.UUID] = fk("users.id", ondelete="RESTRICT")
    title: Mapped[str] = mapped_column(String(300))
    status: Mapped[str] = mapped_column(String(40), default="draft", index=True)
    original_text: Mapped[str] = mapped_column(Text)
    language: Mapped[str] = mapped_column(String(5), default="en")
    agent_mode: Mapped[int] = mapped_column(Integer, default=1)
    agent_policy: Mapped[dict] = mapped_column(JSONType, default=dict)  # max/target price, allowed terms (confidential)
    paused: Mapped[bool] = mapped_column(Boolean, default=False)
    target_currency: Mapped[str] = mapped_column(String(3), default="UZS")
    selected_quotation_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True))
    # Buyer-facing Deal stage (clarifying, contacting, …) maintained by the agent orchestrator; see app/agent.
    deal_stage: Mapped[str | None] = mapped_column(String(30), nullable=True)
    briefs = relationship("ProcurementBrief", back_populates="request", order_by="ProcurementBrief.version")


class ProcurementBrief(Base, TimestampMixin):
    __tablename__ = "procurement_briefs"
    __table_args__ = (UniqueConstraint("request_id", "version"),)
    id: Mapped[uuid.UUID] = pk()
    organization_id: Mapped[uuid.UUID] = fk("organizations.id")
    request_id: Mapped[uuid.UUID] = fk("procurement_requests.id")
    version: Mapped[int] = mapped_column(Integer, default=1)
    data: Mapped[dict] = mapped_column(JSONType)  # serialized domain.specs.ProcurementBrief
    extractor: Mapped[str] = mapped_column(String(80), default="")
    approved_by: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    request = relationship("ProcurementRequest", back_populates="briefs")


class SpecificationAttribute(Base):
    """Queryable projection of brief attributes (dynamic EAV spec engine)."""
    __tablename__ = "specification_attributes"
    id: Mapped[uuid.UUID] = pk()
    brief_id: Mapped[uuid.UUID] = fk("procurement_briefs.id")
    key: Mapped[str] = mapped_column(String(80), index=True)
    value: Mapped[dict] = mapped_column(JSONType)
    type: Mapped[str] = mapped_column(String(20))
    unit: Mapped[str | None] = mapped_column(String(20))
    mandatory: Mapped[bool] = mapped_column(Boolean, default=True)
    match_kind: Mapped[str] = mapped_column(String(20), default="equals")


class ChatMessage(Base, TimestampMixin):
    __tablename__ = "chat_messages"
    id: Mapped[uuid.UUID] = pk()
    organization_id: Mapped[uuid.UUID] = fk("organizations.id")
    request_id: Mapped[uuid.UUID | None] = fk("procurement_requests.id", nullable=True)
    role: Mapped[str] = mapped_column(String(20))  # user | assistant | system
    content: Mapped[str] = mapped_column(Text)
    meta: Mapped[dict] = mapped_column(JSONType, default=dict)


# ---------------- suppliers ----------------
class Supplier(Base, TimestampMixin):
    """Global supplier registry (not tenant-owned). Buyer-specific data lives in tenant tables."""
    __tablename__ = "suppliers"
    id: Mapped[uuid.UUID] = pk()
    name: Mapped[str] = mapped_column(String(300))
    primary_domain: Mapped[str | None] = mapped_column(String(255), unique=True)
    country: Mapped[str | None] = mapped_column(String(2), index=True)
    supplier_type: Mapped[str] = mapped_column(String(30), default="unknown")
    registration_number: Mapped[str | None] = mapped_column(String(100))
    verification_level: Mapped[str] = mapped_column(String(40), default="unverified")
    website: Mapped[str | None] = mapped_column(String(500))
    address: Mapped[str | None] = mapped_column(Text)
    profile: Mapped[dict] = mapped_column(JSONType, default=dict)
    # Set when the supplier has its own BTWMarket seller account (instant, in-platform negotiation)
    organization_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="SET NULL"), index=True)
    seller_rules: Mapped[dict] = mapped_column(JSONType, default=dict)


class SellerProduct(Base, TimestampMixin):
    """Catalog item published by a registered seller. floor_price is confidential to the seller agent."""
    __tablename__ = "seller_products"
    id: Mapped[uuid.UUID] = pk()
    supplier_id: Mapped[uuid.UUID] = fk("suppliers.id")
    title: Mapped[str] = mapped_column(String(300))
    category: Mapped[str] = mapped_column(String(120), default="", index=True)
    description: Mapped[str] = mapped_column(Text, default="")
    keywords: Mapped[str] = mapped_column(Text, default="")  # extra search words in any language
    attributes: Mapped[dict] = mapped_column(JSONType, default=dict)
    image_url: Mapped[str | None] = mapped_column(String(1000))
    currency: Mapped[str] = mapped_column(String(3), default="USD")
    list_price: Mapped[Decimal] = mapped_column(Money)
    floor_price: Mapped[Decimal | None] = mapped_column(Money)
    tiers: Mapped[list] = mapped_column(JSONType, default=list)  # [{"min_qty": 1000, "price": "2.10"}]
    moq: Mapped[int] = mapped_column(Integer, default=1)
    stock: Mapped[int | None] = mapped_column(Integer)
    lead_days: Mapped[int | None] = mapped_column(Integer)
    incoterm: Mapped[str] = mapped_column(String(3), default="EXW")
    ships_from: Mapped[str | None] = mapped_column(String(2))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    is_sponsored: Mapped[bool] = mapped_column(Boolean, default=False)


class SupplierContact(Base, TimestampMixin):
    __tablename__ = "supplier_contacts"
    id: Mapped[uuid.UUID] = pk()
    supplier_id: Mapped[uuid.UUID] = fk("suppliers.id")
    channel: Mapped[str] = mapped_column(String(20))  # email | contact_form | marketplace
    value: Mapped[str] = mapped_column(String(500))
    source_url: Mapped[str | None] = mapped_column(String(1000))
    opted_out: Mapped[bool] = mapped_column(Boolean, default=False)


class SupplierSource(Base, TimestampMixin):
    __tablename__ = "supplier_sources"
    id: Mapped[uuid.UUID] = pk()
    supplier_id: Mapped[uuid.UUID] = fk("suppliers.id")
    url: Mapped[str] = mapped_column(String(1000))
    provider: Mapped[str] = mapped_column(String(50))
    title: Mapped[str] = mapped_column(String(500), default="")
    snippet: Mapped[str] = mapped_column(Text, default="")
    hit_type: Mapped[str] = mapped_column(String(40), default="unknown")


class SupplierDocument(Base, TimestampMixin):
    __tablename__ = "supplier_documents"
    id: Mapped[uuid.UUID] = pk()
    supplier_id: Mapped[uuid.UUID] = fk("suppliers.id")
    doc_type: Mapped[str] = mapped_column(String(50))
    storage_key: Mapped[str] = mapped_column(String(500))
    sha256: Mapped[str] = mapped_column(String(64))
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True))
    review_status: Mapped[str] = mapped_column(String(20), default="pending")


class SupplierVerificationRecord(Base, TimestampMixin):
    __tablename__ = "supplier_verification_records"
    id: Mapped[uuid.UUID] = pk()
    supplier_id: Mapped[uuid.UUID] = fk("suppliers.id")
    level: Mapped[str] = mapped_column(String(40))
    evidence: Mapped[dict] = mapped_column(JSONType)
    verified_by: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True))


class SupplierRiskAssessment(Base, TimestampMixin):
    __tablename__ = "supplier_risk_assessments"
    id: Mapped[uuid.UUID] = pk()
    supplier_id: Mapped[uuid.UUID] = fk("suppliers.id")
    result: Mapped[dict] = mapped_column(JSONType)
    reliability: Mapped[Decimal] = mapped_column(Numeric(6, 4))
    risk_level: Mapped[str] = mapped_column(String(20))


class SupplierDiscoveryResult(Base, TimestampMixin):
    __tablename__ = "supplier_discovery_results"
    __table_args__ = (UniqueConstraint("request_id", "supplier_id"),)
    id: Mapped[uuid.UUID] = pk()
    organization_id: Mapped[uuid.UUID] = fk("organizations.id")
    request_id: Mapped[uuid.UUID] = fk("procurement_requests.id")
    supplier_id: Mapped[uuid.UUID] = fk("suppliers.id")
    relevance: Mapped[Decimal] = mapped_column(Numeric(6, 4), default=0)
    status: Mapped[str] = mapped_column(String(20), default="candidate")  # candidate | shortlisted | excluded | contacted
    notes: Mapped[str] = mapped_column(Text, default="")


# ---------------- communication & negotiation ----------------
class RFQ(Base, TimestampMixin):
    __tablename__ = "rfqs"
    id: Mapped[uuid.UUID] = pk()
    organization_id: Mapped[uuid.UUID] = fk("organizations.id")
    request_id: Mapped[uuid.UUID] = fk("procurement_requests.id")
    brief_id: Mapped[uuid.UUID] = fk("procurement_briefs.id", ondelete="RESTRICT")
    reference: Mapped[str] = mapped_column(String(40), unique=True)
    subject: Mapped[str] = mapped_column(String(500))
    body: Mapped[str] = mapped_column(Text)
    language: Mapped[str] = mapped_column(String(5))
    approved_by: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True))
    respond_by: Mapped[date | None] = mapped_column(Date)


class RFQRecipient(Base, TimestampMixin):
    __tablename__ = "rfq_recipients"
    __table_args__ = (UniqueConstraint("rfq_id", "supplier_id"),)
    id: Mapped[uuid.UUID] = pk()
    rfq_id: Mapped[uuid.UUID] = fk("rfqs.id")
    supplier_id: Mapped[uuid.UUID] = fk("suppliers.id")
    contact_id: Mapped[uuid.UUID | None] = fk("supplier_contacts.id", nullable=True, ondelete="SET NULL")
    status: Mapped[str] = mapped_column(String(20), default="pending")  # pending|sent|failed|responded
    error: Mapped[str | None] = mapped_column(Text)


class SupplierConversation(Base, TimestampMixin):
    __tablename__ = "supplier_conversations"
    __table_args__ = (UniqueConstraint("request_id", "supplier_id"),)
    id: Mapped[uuid.UUID] = pk()
    organization_id: Mapped[uuid.UUID] = fk("organizations.id")
    request_id: Mapped[uuid.UUID] = fk("procurement_requests.id")
    supplier_id: Mapped[uuid.UUID] = fk("suppliers.id")
    thread_ref: Mapped[str] = mapped_column(String(60), unique=True)
    negotiation_round: Mapped[int] = mapped_column(Integer, default=0)
    channel: Mapped[str] = mapped_column(String(20), default="email")  # email | platform
    product_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True))
    # awaiting_supplier | awaiting_buyer | draft_ready | recommended | no_response | declined | closed
    status: Mapped[str] = mapped_column(String(30), default="new")
    language: Mapped[str] = mapped_column(String(5), default="en")
    autopilot: Mapped[bool] = mapped_column(Boolean, default=False)
    followups_sent: Mapped[int] = mapped_column(Integer, default=0)
    bafo_requested: Mapped[bool] = mapped_column(Boolean, default=False)
    last_outbound_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_inbound_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class CommunicationMessage(Base, TimestampMixin):
    """Append-only. Never updated or deleted (complete communication history)."""
    __tablename__ = "communication_messages"
    id: Mapped[uuid.UUID] = pk()
    organization_id: Mapped[uuid.UUID] = fk("organizations.id")
    conversation_id: Mapped[uuid.UUID] = fk("supplier_conversations.id")
    direction: Mapped[str] = mapped_column(String(10))  # outbound | inbound
    channel: Mapped[str] = mapped_column(String(20), default="email")
    external_id: Mapped[str | None] = mapped_column(String(300), unique=True)
    subject: Mapped[str] = mapped_column(String(500), default="")
    body: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="draft")  # draft|awaiting_approval|sent|failed|received
    flags: Mapped[dict] = mapped_column(JSONType, default=dict)  # injection/fraud flags
    extracted: Mapped[dict] = mapped_column(JSONType, default=dict)
    sent_by: Mapped[str] = mapped_column(String(20), default="agent")  # agent | user


class BuyerQuestion(Base, TimestampMixin):
    """Something only the buyer can decide/answer (supplier question, price above ceiling, spec change...)."""
    __tablename__ = "buyer_questions"
    id: Mapped[uuid.UUID] = pk()
    organization_id: Mapped[uuid.UUID] = fk("organizations.id")
    request_id: Mapped[uuid.UUID] = fk("procurement_requests.id")
    conversation_id: Mapped[uuid.UUID | None] = fk("supplier_conversations.id", nullable=True)
    kind: Mapped[str] = mapped_column(String(30))  # supplier_question | price_above_limit | alternative_offered | recommendation
    text: Mapped[str] = mapped_column(Text)
    source_message_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True))
    status: Mapped[str] = mapped_column(String(20), default="open")  # open | answered | dismissed
    answer: Mapped[str | None] = mapped_column(Text)


class NegotiationEvent(Base, TimestampMixin):
    __tablename__ = "negotiation_events"
    id: Mapped[uuid.UUID] = pk()
    organization_id: Mapped[uuid.UUID] = fk("organizations.id")
    conversation_id: Mapped[uuid.UUID] = fk("supplier_conversations.id")
    action: Mapped[str] = mapped_column(String(40))
    allowed: Mapped[bool] = mapped_column(Boolean)
    reason: Mapped[str] = mapped_column(Text)
    payload: Mapped[dict] = mapped_column(JSONType, default=dict)


# ---------------- quotations ----------------
class Quotation(Base, TimestampMixin):
    """Versioned: a revised offer creates a new row with version+1; old versions are preserved."""
    __tablename__ = "quotations"
    __table_args__ = (UniqueConstraint("conversation_id", "version"),)
    id: Mapped[uuid.UUID] = pk()
    organization_id: Mapped[uuid.UUID] = fk("organizations.id")
    request_id: Mapped[uuid.UUID] = fk("procurement_requests.id")
    supplier_id: Mapped[uuid.UUID] = fk("suppliers.id")
    conversation_id: Mapped[uuid.UUID] = fk("supplier_conversations.id")
    version: Mapped[int] = mapped_column(Integer, default=1)
    source_message_id: Mapped[uuid.UUID | None] = fk("communication_messages.id", nullable=True, ondelete="SET NULL")
    unit_price: Mapped[Decimal | None] = mapped_column(Money)
    currency: Mapped[str | None] = mapped_column(String(3))
    quantity: Mapped[int | None] = mapped_column(Integer)
    moq: Mapped[int | None] = mapped_column(Integer)
    available_quantity: Mapped[int | None] = mapped_column(Integer)
    incoterm: Mapped[str | None] = mapped_column(String(3))
    payment_terms: Mapped[str | None] = mapped_column(String(300))
    production_lead_days: Mapped[int | None] = mapped_column(Integer)
    shipping_days: Mapped[int | None] = mapped_column(Integer)
    estimated_arrival: Mapped[date | None] = mapped_column(Date)
    valid_until: Mapped[date | None] = mapped_column(Date)
    origin_country: Mapped[str | None] = mapped_column(String(2))
    delivery_method: Mapped[str | None] = mapped_column(String(30))
    supplier_type_claimed: Mapped[str] = mapped_column(String(30), default="unknown")
    deposit_percent: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    spec_values: Mapped[dict] = mapped_column(JSONType, default=dict)  # offered values per spec key
    status: Mapped[str] = mapped_column(String(20), default="received")  # received|superseded|excluded|selected
    entered_by: Mapped[str] = mapped_column(String(20), default="extracted")  # extracted|manual
    is_final: Mapped[bool] = mapped_column(Boolean, default=False)


class QuotationCostComponent(Base):
    __tablename__ = "quotation_cost_components"
    id: Mapped[uuid.UUID] = pk()
    quotation_id: Mapped[uuid.UUID] = fk("quotations.id")
    component: Mapped[str] = mapped_column(String(40))
    status: Mapped[str] = mapped_column(String(20))
    amount: Mapped[Decimal | None] = mapped_column(Money)
    currency: Mapped[str | None] = mapped_column(String(3))
    note: Mapped[str] = mapped_column(Text, default="")
    source_ref: Mapped[str | None] = mapped_column(String(100))


class OfferComparison(Base, TimestampMixin):
    __tablename__ = "offer_comparisons"
    id: Mapped[uuid.UUID] = pk()
    organization_id: Mapped[uuid.UUID] = fk("organizations.id")
    request_id: Mapped[uuid.UUID] = fk("procurement_requests.id")
    result: Mapped[dict] = mapped_column(JSONType)  # full ranking output incl. explanations, rates used


# ---------------- contracts ----------------
class Contract(Base, TimestampMixin):
    __tablename__ = "contracts"
    id: Mapped[uuid.UUID] = pk()
    organization_id: Mapped[uuid.UUID] = fk("organizations.id")
    request_id: Mapped[uuid.UUID] = fk("procurement_requests.id")
    quotation_id: Mapped[uuid.UUID] = fk("quotations.id", ondelete="RESTRICT")
    status: Mapped[str] = mapped_column(String(30), default="draft")  # draft|buyer_approved|supplier_accepted|signed|void
    governing_law: Mapped[str] = mapped_column(String(100), default="Republic of Uzbekistan")


class ContractVersion(Base, TimestampMixin):
    __tablename__ = "contract_versions"
    __table_args__ = (UniqueConstraint("contract_id", "version"),)
    id: Mapped[uuid.UUID] = pk()
    contract_id: Mapped[uuid.UUID] = fk("contracts.id")
    version: Mapped[int] = mapped_column(Integer)
    content_md: Mapped[str] = mapped_column(Text)
    sha256: Mapped[str] = mapped_column(String(64))
    terms: Mapped[dict] = mapped_column(JSONType)
    created_by: Mapped[str] = mapped_column(String(50))


class Signature(Base, TimestampMixin):
    __tablename__ = "signatures"
    id: Mapped[uuid.UUID] = pk()
    contract_version_id: Mapped[uuid.UUID] = fk("contract_versions.id")
    party: Mapped[str] = mapped_column(String(20))  # buyer | supplier
    method: Mapped[str] = mapped_column(String(30))  # provider name | manual_upload
    provider_ref: Mapped[str | None] = mapped_column(String(200))
    signed_document_key: Mapped[str | None] = mapped_column(String(500))
    verified_by: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True))
    status: Mapped[str] = mapped_column(String(20), default="pending")


# ---------------- payments ----------------
class Payment(Base, TimestampMixin):
    __tablename__ = "payments"
    id: Mapped[uuid.UUID] = pk()
    organization_id: Mapped[uuid.UUID] = fk("organizations.id")
    request_id: Mapped[uuid.UUID] = fk("procurement_requests.id")
    contract_id: Mapped[uuid.UUID] = fk("contracts.id", ondelete="RESTRICT")
    amount: Mapped[Decimal] = mapped_column(Money)
    currency: Mapped[str] = mapped_column(String(3))
    provider: Mapped[str] = mapped_column(String(50))
    provider_ref: Mapped[str | None] = mapped_column(String(200), unique=True)
    idempotency_key: Mapped[str] = mapped_column(String(100), unique=True)
    status: Mapped[str] = mapped_column(String(30), default="created")  # created|awaiting_buyer_transfer|proof_uploaded|confirmed|failed|refunded
    breakdown: Mapped[dict] = mapped_column(JSONType, default=dict)
    confirmed_by: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True))


class PaymentTransaction(Base, TimestampMixin):
    """Append-only ledger of payment events (webhooks, manual confirmations)."""
    __tablename__ = "payment_transactions"
    id: Mapped[uuid.UUID] = pk()
    payment_id: Mapped[uuid.UUID] = fk("payments.id")
    kind: Mapped[str] = mapped_column(String(30))
    amount: Mapped[Decimal] = mapped_column(Money)
    currency: Mapped[str] = mapped_column(String(3))
    external_event_id: Mapped[str | None] = mapped_column(String(200), unique=True)
    raw: Mapped[dict] = mapped_column(JSONType, default=dict)


class Refund(Base, TimestampMixin):
    __tablename__ = "refunds"
    id: Mapped[uuid.UUID] = pk()
    payment_id: Mapped[uuid.UUID] = fk("payments.id")
    amount: Mapped[Decimal] = mapped_column(Money)
    currency: Mapped[str] = mapped_column(String(3))
    reason: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="requested")


class CommissionRuleRow(Base, TimestampMixin):
    __tablename__ = "commission_rules"
    id: Mapped[uuid.UUID] = pk()
    percent: Mapped[Decimal] = mapped_column(Numeric(8, 4), default=0)
    fixed: Mapped[Decimal] = mapped_column(Money, default=0)
    currency: Mapped[str] = mapped_column(String(3), default="USD")
    min_fee: Mapped[Decimal | None] = mapped_column(Money)
    max_fee: Mapped[Decimal | None] = mapped_column(Money)
    plan_code: Mapped[str | None] = mapped_column(String(30))
    category: Mapped[str | None] = mapped_column(String(80))
    min_order_value: Mapped[Decimal | None] = mapped_column(Money)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class PlatformCommission(Base, TimestampMixin):
    __tablename__ = "platform_commissions"
    id: Mapped[uuid.UUID] = pk()
    organization_id: Mapped[uuid.UUID] = fk("organizations.id")
    payment_id: Mapped[uuid.UUID] = fk("payments.id")
    rule_id: Mapped[uuid.UUID | None] = fk("commission_rules.id", nullable=True, ondelete="SET NULL")
    amount: Mapped[Decimal] = mapped_column(Money)
    currency: Mapped[str] = mapped_column(String(3))
    recognized: Mapped[bool] = mapped_column(Boolean, default=False)  # only after completion + settlement


# ---------------- logistics ----------------
class LogisticsPartner(Base, TimestampMixin):
    __tablename__ = "logistics_partners"
    id: Mapped[uuid.UUID] = pk()
    name: Mapped[str] = mapped_column(String(200))
    services: Mapped[list] = mapped_column(JSONType, default=list)  # air, sea, road, customs, warehouse, last_mile
    countries: Mapped[list] = mapped_column(JSONType, default=list)
    contract_ref: Mapped[str | None] = mapped_column(String(100))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class LogisticsQuote(Base, TimestampMixin):
    __tablename__ = "logistics_quotes"
    id: Mapped[uuid.UUID] = pk()
    organization_id: Mapped[uuid.UUID] = fk("organizations.id")
    request_id: Mapped[uuid.UUID] = fk("procurement_requests.id")
    option: Mapped[str] = mapped_column(String(20))  # supplier | procura_network
    partner_id: Mapped[uuid.UUID | None] = fk("logistics_partners.id", nullable=True, ondelete="SET NULL")
    mode: Mapped[str] = mapped_column(String(20))
    transit_days: Mapped[int | None] = mapped_column(Integer)
    components: Mapped[list] = mapped_column(JSONType, default=list)  # [{component, amount, currency, status}]
    insurance_confirmed: Mapped[bool] = mapped_column(Boolean, default=False)
    customs_included_confirmed: Mapped[bool] = mapped_column(Boolean, default=False)
    selected: Mapped[bool] = mapped_column(Boolean, default=False)


class Shipment(Base, TimestampMixin):
    __tablename__ = "shipments"
    id: Mapped[uuid.UUID] = pk()
    organization_id: Mapped[uuid.UUID] = fk("organizations.id")
    request_id: Mapped[uuid.UUID] = fk("procurement_requests.id")
    logistics_quote_id: Mapped[uuid.UUID | None] = fk("logistics_quotes.id", nullable=True, ondelete="SET NULL")
    carrier: Mapped[str | None] = mapped_column(String(100))
    tracking_number: Mapped[str | None] = mapped_column(String(100))
    status: Mapped[str] = mapped_column(String(30), default="created")


class ShipmentEvent(Base, TimestampMixin):
    __tablename__ = "shipment_events"
    id: Mapped[uuid.UUID] = pk()
    shipment_id: Mapped[uuid.UUID] = fk("shipments.id")
    status: Mapped[str] = mapped_column(String(30))
    location: Mapped[str | None] = mapped_column(String(200))
    note: Mapped[str] = mapped_column(Text, default="")
    source: Mapped[str] = mapped_column(String(30))  # carrier_api | logistics_partner | admin
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class DeliveryConfirmation(Base, TimestampMixin):
    __tablename__ = "delivery_confirmations"
    id: Mapped[uuid.UUID] = pk()
    shipment_id: Mapped[uuid.UUID] = fk("shipments.id")
    confirmed_by: Mapped[uuid.UUID] = fk("users.id", ondelete="RESTRICT")
    quantity_received: Mapped[int | None] = mapped_column(Integer)
    accepted: Mapped[bool] = mapped_column(Boolean)
    note: Mapped[str] = mapped_column(Text, default="")


class Inspection(Base, TimestampMixin):
    __tablename__ = "inspections"
    id: Mapped[uuid.UUID] = pk()
    organization_id: Mapped[uuid.UUID] = fk("organizations.id")
    request_id: Mapped[uuid.UUID] = fk("procurement_requests.id")
    kind: Mapped[str] = mapped_column(String(30))  # pre_shipment | on_arrival
    result: Mapped[str] = mapped_column(String(20), default="pending")
    documents: Mapped[list] = mapped_column(JSONType, default=list)


class Dispute(Base, TimestampMixin):
    __tablename__ = "disputes"
    id: Mapped[uuid.UUID] = pk()
    organization_id: Mapped[uuid.UUID] = fk("organizations.id")
    request_id: Mapped[uuid.UUID] = fk("procurement_requests.id")
    kind: Mapped[str] = mapped_column(String(30))  # quality | damaged | missing | refund
    description: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="open")


# ---------------- agents & workflow ----------------
class AgentAction(Base, TimestampMixin):
    """Every agent action, allowed or denied, for the activity log and admin review."""
    __tablename__ = "agent_actions"
    id: Mapped[uuid.UUID] = pk()
    organization_id: Mapped[uuid.UUID] = fk("organizations.id")
    request_id: Mapped[uuid.UUID | None] = fk("procurement_requests.id", nullable=True)
    agent: Mapped[str] = mapped_column(String(50))
    action: Mapped[str] = mapped_column(String(60))
    allowed: Mapped[bool] = mapped_column(Boolean)
    reason: Mapped[str] = mapped_column(Text, default="")
    input: Mapped[dict] = mapped_column(JSONType, default=dict)
    output: Mapped[dict] = mapped_column(JSONType, default=dict)


class DealEvent(Base):
    """Append-only stream of what the agent did on a deal (chat, stage changes, offers, prices, recommendation).
    The web Deal panel and the Telegram bot are both rendered from it; `seq` orders it within a deal."""
    __tablename__ = "deal_events"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    request_id: Mapped[uuid.UUID] = fk("procurement_requests.id")
    type: Mapped[str] = mapped_column(String(40))
    data: Mapped[dict] = mapped_column(JSONType, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class WorkflowInstance(Base, TimestampMixin):
    __tablename__ = "workflow_instances"
    id: Mapped[uuid.UUID] = pk()
    organization_id: Mapped[uuid.UUID] = fk("organizations.id")
    request_id: Mapped[uuid.UUID] = fk("procurement_requests.id", nullable=False)
    state: Mapped[str] = mapped_column(String(40))
    next_step: Mapped[str | None] = mapped_column(String(60))
    next_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    last_error: Mapped[str | None] = mapped_column(Text)
    lock_token: Mapped[str | None] = mapped_column(String(64))


class WorkflowEvent(Base, TimestampMixin):
    __tablename__ = "workflow_events"
    id: Mapped[uuid.UUID] = pk()
    workflow_id: Mapped[uuid.UUID] = fk("workflow_instances.id")
    from_state: Mapped[str | None] = mapped_column(String(40))
    to_state: Mapped[str] = mapped_column(String(40))
    actor_type: Mapped[str] = mapped_column(String(30))
    actor_id: Mapped[str | None] = mapped_column(String(60))
    idempotency_key: Mapped[str | None] = mapped_column(String(100), unique=True)
    data: Mapped[dict] = mapped_column(JSONType, default=dict)


class Notification(Base, TimestampMixin):
    __tablename__ = "notifications"
    id: Mapped[uuid.UUID] = pk()
    organization_id: Mapped[uuid.UUID] = fk("organizations.id")
    user_id: Mapped[uuid.UUID | None] = fk("users.id", nullable=True)
    kind: Mapped[str] = mapped_column(String(40))
    text: Mapped[str] = mapped_column(Text)
    read: Mapped[bool] = mapped_column(Boolean, default=False)
    link: Mapped[str | None] = mapped_column(String(300))
    buttons: Mapped[list] = mapped_column(JSONType, default=list)  # [{"text": "...", "data": "acc:<id>"}]
    telegram_sent: Mapped[bool] = mapped_column(Boolean, default=False)


class AuditLog(Base):
    __tablename__ = "audit_logs"
    id: Mapped[uuid.UUID] = pk()
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
    organization_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), index=True)
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True))
    actor_type: Mapped[str] = mapped_column(String(30))
    action: Mapped[str] = mapped_column(String(80))
    object_type: Mapped[str] = mapped_column(String(50))
    object_id: Mapped[str | None] = mapped_column(String(60))
    data: Mapped[dict] = mapped_column(JSONType, default=dict)
    ip: Mapped[str | None] = mapped_column(String(64))


# ---------------- reference data ----------------
class Currency(Base):
    __tablename__ = "currencies"
    code: Mapped[str] = mapped_column(String(3), primary_key=True)
    name: Mapped[str] = mapped_column(String(80))
    minor_units: Mapped[int] = mapped_column(Integer, default=2)


class ExchangeRateRow(Base):
    __tablename__ = "exchange_rates"
    __table_args__ = (UniqueConstraint("base", "quote", "as_of", "source"),)
    id: Mapped[uuid.UUID] = pk()
    base: Mapped[str] = mapped_column(String(3))
    quote: Mapped[str] = mapped_column(String(3))
    rate: Mapped[Decimal] = mapped_column(Numeric(24, 10))
    source: Mapped[str] = mapped_column(String(50))
    as_of: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Country(Base):
    __tablename__ = "countries"
    code: Mapped[str] = mapped_column(String(2), primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    is_destination: Mapped[bool] = mapped_column(Boolean, default=False)
    config: Mapped[dict] = mapped_column(JSONType, default=dict)  # e.g. VAT rate, restricted HS codes


class PlatformSetting(Base, TimestampMixin):
    __tablename__ = "platform_settings"
    key: Mapped[str] = mapped_column(String(100), primary_key=True)
    value: Mapped[dict] = mapped_column(JSONType)


# BTWMarket Monitor tables live in their own module but share this metadata (imported last to avoid a cycle).
from ..monitor import models as _monitor_models  # noqa: E402,F401
