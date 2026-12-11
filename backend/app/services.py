"""Application services shared by API routes and background workers."""
from __future__ import annotations

import hashlib
import uuid
from datetime import date, datetime, timezone
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .domain.commission import CommissionRule, compute_commission, fee_breakdown, select_rule
from .domain.eligibility import Requirement, evaluate
from .domain.landed_cost import CostComponent, CostLine, CostStatus, calculate_landed_cost
from .domain.money import ExchangeRate, Money, MoneyError, RateTable
from .domain.permissions import AgentPolicy, AutonomyMode, check_action
from .domain.ranking import Offer, rank_offers
from .domain.risk import SupplierEvidence, assess
from .domain.specs import ProcurementBrief as BriefDC
from .domain.workflow import OrderStatus, can_transition
from .models import tables as T


class ServiceError(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def now():
    return datetime.now(timezone.utc)


# ---------- audit & agent logs ----------
def audit(db: Session, action: str, object_type: str, object_id, org_id=None, user_id=None, actor_type="user", data=None, ip=None):
    db.add(T.AuditLog(organization_id=org_id, actor_user_id=user_id, actor_type=actor_type, action=action,
                      object_type=object_type, object_id=str(object_id) if object_id else None, data=data or {}, ip=ip))


def log_agent(db: Session, org_id, request_id, agent: str, action: str, allowed: bool, reason: str, inp=None, out=None):
    db.add(T.AgentAction(organization_id=org_id, request_id=request_id, agent=agent, action=action, allowed=allowed,
                         reason=reason, input=_jsonable(inp or {}), output=_jsonable(out or {})))


def _jsonable(o):
    if isinstance(o, dict):
        return {k: _jsonable(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_jsonable(v) for v in o]
    if isinstance(o, (Decimal, date, datetime, uuid.UUID)):
        return str(o)
    return o


# ---------- plans & usage ----------
def plan_feature(db: Session, org_id, key: str, default=None):
    sub = db.scalar(select(T.Subscription).where(T.Subscription.organization_id == org_id, T.Subscription.status == "active"))
    if not sub:
        return default
    feat = db.scalar(select(T.PlanFeature).where(T.PlanFeature.plan_id == sub.plan_id, T.PlanFeature.key == key))
    return feat.value if feat else default


def plan_code(db: Session, org_id) -> str:
    sub = db.scalar(select(T.Subscription).where(T.Subscription.organization_id == org_id, T.Subscription.status == "active"))
    if not sub:
        return "none"
    return db.get(T.SubscriptionPlan, sub.plan_id).code


def enforce_active_request_limit(db: Session, org_id):
    limit = (plan_feature(db, org_id, "max_active_requests") or {}).get("limit")
    if limit is None:
        return
    active = db.scalar(select(func.count()).select_from(T.ProcurementRequest).where(
        T.ProcurementRequest.organization_id == org_id,
        T.ProcurementRequest.status.notin_(["completed", "cancelled", "refunded"])))
    if active >= limit:
        raise ServiceError(f"Your plan allows {limit} active procurement requests. Upgrade or close a request.", 402)


def record_usage(db: Session, org_id, metric: str, qty: int = 1):
    period = date.today().strftime("%Y-%m")
    row = db.scalar(select(T.UsageRecord).where(T.UsageRecord.organization_id == org_id, T.UsageRecord.metric == metric, T.UsageRecord.period == period))
    if row:
        row.quantity += qty
    else:
        db.add(T.UsageRecord(organization_id=org_id, metric=metric, period=period, quantity=qty))


def max_agent_mode(db: Session, org_id) -> int:
    return int((plan_feature(db, org_id, "max_agent_mode") or {}).get("mode", 1))


# ---------- workflow ----------
def get_workflow(db: Session, req: T.ProcurementRequest) -> T.WorkflowInstance:
    wf = db.scalar(select(T.WorkflowInstance).where(T.WorkflowInstance.request_id == req.id))
    if not wf:
        wf = T.WorkflowInstance(organization_id=req.organization_id, request_id=req.id, state=req.status)
        db.add(wf)
        db.flush()
    return wf


def advance(db: Session, req: T.ProcurementRequest, target: str, actor_type: str, actor_id=None, data=None,
            idempotency_key: str | None = None, next_step: str | None = None):
    if idempotency_key:
        existing = db.scalar(select(T.WorkflowEvent).where(T.WorkflowEvent.idempotency_key == idempotency_key))
        if existing:
            return req  # idempotent replay
    cur, tgt = OrderStatus(req.status), OrderStatus(target)
    if cur == tgt:
        return req
    ok, msg = can_transition(cur, tgt, actor_type)
    if not ok:
        raise ServiceError(msg, 409)
    wf = get_workflow(db, req)
    db.add(T.WorkflowEvent(workflow_id=wf.id, from_state=cur.value, to_state=tgt.value, actor_type=actor_type,
                           actor_id=str(actor_id) if actor_id else None, idempotency_key=idempotency_key, data=_jsonable(data or {})))
    wf.state, wf.next_step, wf.attempts, wf.last_error = tgt.value, next_step, 0, None
    wf.next_run_at = now() if next_step else None
    req.status = tgt.value
    audit(db, f"status:{tgt.value}", "procurement_request", req.id, req.organization_id,
          actor_id if actor_type == "buyer" else None, actor_type, data)
    return req


def advance_path(db, req, targets: list[str], actor_type: str, actor_id=None):
    for t in targets:
        advance(db, req, t, actor_type, actor_id)


# ---------- briefs ----------
def latest_brief(db: Session, req: T.ProcurementRequest) -> T.ProcurementBrief:
    b = db.scalar(select(T.ProcurementBrief).where(T.ProcurementBrief.request_id == req.id).order_by(T.ProcurementBrief.version.desc()))
    if not b:
        raise ServiceError("No brief", 404)
    return b


def save_brief(db: Session, req: T.ProcurementRequest, brief: BriefDC, extractor: str) -> T.ProcurementBrief:
    brief.validate()
    last = db.scalar(select(func.max(T.ProcurementBrief.version)).where(T.ProcurementBrief.request_id == req.id)) or 0
    row = T.ProcurementBrief(organization_id=req.organization_id, request_id=req.id, version=last + 1,
                             data=_jsonable(brief.to_dict()), extractor=extractor)
    db.add(row)
    db.flush()
    for a in brief.attributes:
        db.add(T.SpecificationAttribute(brief_id=row.id, key=a.key, value={"v": _jsonable(a.value)}, type=a.type, unit=a.unit,
                                        mandatory=a.mandatory, match_kind=a.match_kind))
    req.title = f"{brief.quantity} {brief.quantity_unit} {brief.product}"[:300]
    return row


def policy_for(req: T.ProcurementRequest) -> AgentPolicy:
    p = req.agent_policy or {}
    return AgentPolicy(
        mode=AutonomyMode(req.agent_mode), paused=req.paused,
        max_unit_price=Decimal(p["max_unit_price"]) if p.get("max_unit_price") else None,
        target_unit_price=Decimal(p["target_unit_price"]) if p.get("target_unit_price") else None,
        currency=p.get("currency", "USD"), allowed_payment_terms=p.get("allowed_payment_terms", []),
        max_messages_per_supplier=int(p.get("max_messages_per_supplier", 6)),
        require_approval_for_first_contact=bool(p.get("require_approval_for_first_contact", True)),
    )


def agent_check(db, req, agent, action, context=None):
    d = check_action(policy_for(req), action, context or {})
    log_agent(db, req.organization_id, req.id, agent, action, d.allowed, d.reason, context)
    return d


# ---------- suppliers / risk ----------
def supplier_assessment(db: Session, s: T.Supplier) -> dict:
    contacts = db.scalars(select(T.SupplierContact).where(T.SupplierContact.supplier_id == s.id)).all()
    docs = db.scalars(select(T.SupplierDocument).where(T.SupplierDocument.supplier_id == s.id, T.SupplierDocument.review_status == "approved")).all()
    prof = s.profile or {}
    email = next((c.value for c in contacts if c.channel == "email"), None)
    completed = db.scalar(select(func.count()).select_from(T.Quotation).join(T.ProcurementRequest, T.Quotation.request_id == T.ProcurementRequest.id)
                          .where(T.Quotation.supplier_id == s.id, T.Quotation.status == "selected", T.ProcurementRequest.status == "completed")) or 0
    ev = SupplierEvidence(
        name=s.name, website=s.website, email=email, address=s.address, registration_number=s.registration_number,
        registration_verified_source=prof.get("registration_verified_source"),
        documents_reviewed=[d.doc_type for d in docs if d.doc_type != "factory_audit"],
        factory_evidence=[d.doc_type for d in docs if d.doc_type in ("factory_audit", "factory_photos")],
        completed_platform_orders=completed, disputes_lost=int(prof.get("disputes_lost", 0)),
        claims_manufacturer=s.supplier_type == "manufacturer", years_in_business=prof.get("years_in_business"),
        sanctions_screened=bool(prof.get("sanctions_screened")), sanctions_hit=bool(prof.get("sanctions_hit")),
        message_flags=prof.get("message_flags", []),
    )
    return assess(ev)


# ---------- rates ----------
def rate_table(db: Session) -> RateTable:
    rows = db.scalars(select(T.ExchangeRateRow).order_by(T.ExchangeRateRow.as_of.asc())).all()
    return RateTable([ExchangeRate(r.base, r.quote, Decimal(r.rate), r.source, r.as_of) for r in rows])  # latest wins


# ---------- comparison ----------
def _requirements_from_brief(brief: BriefDC) -> list[Requirement]:
    reqs = [Requirement(a.key, a.value, a.mandatory, a.match_kind) for a in brief.attributes]
    if brief.required_arrival:
        reqs.append(Requirement("arrival", date.fromisoformat(brief.required_arrival), True, "deadline"))
    reqs.append(Requirement("quantity_vs_moq", brief.quantity, True, "min"))
    return reqs


def build_comparison(db: Session, req: T.ProcurementRequest) -> dict:
    brief = BriefDC.from_dict(latest_brief(db, req).data)
    rates = rate_table(db)
    quotes = db.scalars(select(T.Quotation).where(T.Quotation.request_id == req.id, T.Quotation.status.in_(["received", "selected"]))).all()
    reqs = _requirements_from_brief(brief)
    offers, details = [], {}
    today = date.today()
    for q in quotes:
        s = db.get(T.Supplier, q.supplier_id)
        risk = supplier_assessment(db, s)
        comps = db.scalars(select(T.QuotationCostComponent).where(T.QuotationCostComponent.quotation_id == q.id)).all()
        lines = []
        if q.unit_price is not None and q.currency:
            lines.append(CostLine(CostComponent.PRODUCT, CostStatus.CONFIRMED, Money(q.unit_price * brief.quantity, q.currency), "unit price × quantity", str(q.source_message_id or "")))
        for c in comps:
            amt = Money(c.amount, c.currency) if c.amount is not None and c.currency else None
            lines.append(CostLine(CostComponent(c.component), CostStatus(c.status), amt, c.note, c.source_ref))
        offered = dict(q.spec_values or {})
        offered["arrival"] = q.estimated_arrival
        # MOQ check: satisfied when supplier's MOQ <= requested quantity; unconfirmed when MOQ unknown
        offered["quantity_vs_moq"] = None if q.moq is None else (brief.quantity if q.moq <= brief.quantity else 0)
        elig = evaluate(reqs, offered)
        try:
            lc = calculate_landed_cost(lines, q.incoterm or "EXW", req.target_currency, rates) if lines else None
        except (MoneyError, ValueError) as exc:
            lc = None
            elig.setdefault("notes", []).append(f"Landed cost unavailable: {exc}")
        if risk["blocked"]:
            elig["eligibility"] = "ineligible"
            elig["failed_mandatory"].append("supplier_risk_blocked")
        details[str(q.id)] = {"supplier": {"id": str(s.id), "name": s.name, "country": s.country, "type": s.supplier_type},
                              "risk": risk, "eligibility": elig, "landed_cost": lc.as_dict() if lc else None,
                              "quotation": {"unit_price": str(q.unit_price) if q.unit_price is not None else None, "currency": q.currency,
                                            "moq": q.moq, "incoterm": q.incoterm, "payment_terms": q.payment_terms,
                                            "valid_until": q.valid_until.isoformat() if q.valid_until else None,
                                            "estimated_arrival": q.estimated_arrival.isoformat() if q.estimated_arrival else None,
                                            "version": q.version}}
        if lc is None:
            elig["eligibility"] = "ineligible" if elig["eligibility"] == "ineligible" else "conditionally_eligible"
            continue  # can't rank without any price; still shown in details
        pt = (q.payment_terms or "").lower()
        dep = Decimal(q.deposit_percent) if q.deposit_percent is not None else None
        if "100%" in pt or (dep is not None and dep > 50):
            payment_risk = "high"
        elif "letter of credit" in pt or "after delivery" in pt or (dep is not None and dep <= 30):
            payment_risk = "low"
        else:
            payment_risk = "medium" if (pt or dep is not None) else "unknown"
        offers.append(Offer(str(q.id), s.name, elig["eligibility"], lc.total_known.rounded().amount, lc.is_complete,
                            risk["reliability"], elig["compliance_score"], q.estimated_arrival, payment_risk,
                            q.created_at.replace(tzinfo=None) if q.created_at else None, q.valid_until, risk["verification_level"], s.supplier_type))
    ranking = rank_offers(offers, today)
    result = {"generated_at": now().isoformat(), "target_currency": req.target_currency, "ranking": ranking, "details": details,
              "rates_note": "Converted at stored exchange rates; original currencies preserved per line."}
    db.add(T.OfferComparison(organization_id=req.organization_id, request_id=req.id, result=_jsonable(result)))
    return result


# ---------- contracts ----------
CONTRACT_TEMPLATE = """# SUPPLY CONTRACT (DRAFT v{version})

> DRAFT generated by BTWMarket from the approved brief and the supplier's final quotation.
> It is NOT legally binding until approved by the Buyer, accepted by the Supplier and signed through a supported signature method.
> Review by a qualified lawyer in the relevant jurisdictions is strongly recommended.

**Buyer:** {buyer}
**Supplier:** {supplier} ({supplier_country})
**Reference:** {ref}

## 1. Goods
Product: {product}
Quantity: {quantity} {unit}

| Specification | Requirement |
|---|---|
{spec_rows}

## 2. Price
Unit price: {unit_price} {currency}. Total goods value: {total} {currency}.
Prices exclude any costs not expressly stated as included under the agreed Incoterm.

## 3. Delivery
Incoterm: **{incoterm} (Incoterms 2020)** — {incoterm_explain}
Destination: {destination}. Required arrival: {arrival}.

## 4. Payment
Payment terms: {payment_terms}. Payments are made only through the payment method recorded in the order and to the bank account
stated in this contract. Any change of bank details must be confirmed in writing via a second channel.

## 5. Quality & Inspection
Goods must conform to section 1. Inspection: {inspection}. The Buyer may reject non-conforming goods within 14 days of receipt.

## 6. Packaging
{packaging}

## 7. Warranty
{warranty}

## 8. Late delivery
{penalties}

## 9. Cancellation & Refunds
Either party may cancel before production starts with written notice; deposits are refunded less documented costs.
Refunds for non-conforming goods follow section 5.

## 10. Force Majeure
Neither party is liable for delay caused by events beyond reasonable control, provided prompt written notice is given.

## 11. Governing Law & Disputes
Governing law: {law}. Disputes: {disputes}.

## 12. Signatures
Buyer: ______________________  Date: ________
Supplier: ___________________  Date: ________
"""


def render_contract(version: int, terms: dict) -> tuple[str, str]:
    md = CONTRACT_TEMPLATE.format(version=version, **terms)
    return md, hashlib.sha256(md.encode()).hexdigest()


# ---------- payments ----------
def commission_rules(db: Session) -> list[CommissionRule]:
    rows = db.scalars(select(T.CommissionRuleRow).where(T.CommissionRuleRow.is_active.is_(True))).all()
    return [CommissionRule(str(r.id), Decimal(r.percent), Decimal(r.fixed), r.currency,
                           Decimal(r.min_fee) if r.min_fee is not None else None, Decimal(r.max_fee) if r.max_fee is not None else None,
                           r.plan_code, r.category, Decimal(r.min_order_value) if r.min_order_value is not None else None) for r in rows]


def payment_breakdown(db: Session, req: T.ProcurementRequest, q: T.Quotation, quantity: int) -> dict:
    product = Money(q.unit_price * quantity, q.currency)
    comps = db.scalars(select(T.QuotationCostComponent).where(T.QuotationCostComponent.quotation_id == q.id)).all()

    def comp(name):
        rows = [c for c in comps if c.component == name and c.amount is not None and c.currency == q.currency and c.status in ("confirmed", "estimated")]
        if not rows:
            return None
        total = Money.zero(q.currency)
        for r in rows:
            total = total + Money(r.amount, r.currency)
        return total

    rule = select_rule(commission_rules(db), plan_code(db, req.organization_id), None, product.amount)
    fee = compute_commission(rule, product) if rule else Money.zero(q.currency)
    out = fee_breakdown(product, comp("international_freight"), comp("insurance"), comp("customs_duty"), fee, None, None)
    out["commission_rule_id"] = rule.id if rule else None
    out["note"] = ("Only supplier-payable goods value and platform fee are collected via the selected payment method. "
                   "Lines marked not_yet_available are not included in the payable amount.")
    return out
