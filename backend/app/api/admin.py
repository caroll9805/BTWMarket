"""Administration: plans/features, commission rules, users, suppliers verification, logistics partners,
exchange rates, integrations health, audit & agent review."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from decimal import Decimal

import json
import re

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..agents.llm import get_provider
from ..core import get_db
from ..integrations.fx import CbuRates
from ..integrations.messaging import EmailChannel
from ..integrations.payments import SignatureProvider, get_payment_provider
from ..integrations.search import get_search_provider
from ..models import tables as T
from ..services import audit, supplier_assessment
from .deps import ADMIN_PERMISSIONS, Ctx, ctx, require_perm

router = APIRouter(prefix="/api/admin", tags=["admin"])
public = APIRouter(prefix="/api", tags=["public"])


@public.get("/plans")
def public_plans(db: Session = Depends(get_db)):
    out = []
    for p in db.scalars(select(T.SubscriptionPlan).where(T.SubscriptionPlan.is_active.is_(True)).order_by(T.SubscriptionPlan.sort_order)).all():
        feats = db.scalars(select(T.PlanFeature).where(T.PlanFeature.plan_id == p.id)).all()
        out.append({"code": p.code, "name": p.name, "price_monthly": str(p.price_monthly), "price_yearly": str(p.price_yearly), "currency": p.currency,
                    "features": {f.key: f.value for f in feats}})
    return out


@public.get("/health")
def health():
    return {"status": "ok"}


@router.get("/me/permissions")
def my_perms(c: Ctx = Depends(ctx)):
    return sorted(ADMIN_PERMISSIONS.get(c.user.platform_role or "", set()))


# ---- plans ----
class PlanIn(BaseModel):
    code: str = Field(pattern="^[a-z0-9_]{2,30}$")
    name: str
    price_monthly: Decimal = Decimal(0)
    price_yearly: Decimal = Decimal(0)
    currency: str = "USD"
    sort_order: int = 0
    is_active: bool = True
    features: dict[str, dict] = {}


@router.put("/plans")
def upsert_plan(body: PlanIn, c: Ctx = Depends(require_perm("*")), db: Session = Depends(get_db)):
    p = db.scalar(select(T.SubscriptionPlan).where(T.SubscriptionPlan.code == body.code))
    if not p:
        p = T.SubscriptionPlan(code=body.code, name=body.name)
        db.add(p)
        db.flush()
    for k in ("name", "price_monthly", "price_yearly", "currency", "sort_order", "is_active"):
        setattr(p, k, getattr(body, k))
    for key, val in body.features.items():
        f = db.scalar(select(T.PlanFeature).where(T.PlanFeature.plan_id == p.id, T.PlanFeature.key == key))
        if f:
            f.value = val
        else:
            db.add(T.PlanFeature(plan_id=p.id, key=key, value=val))
    audit(db, "plan.upsert", "subscription_plan", p.id, user_id=c.user.id, actor_type="admin", data=body.model_dump(mode="json"))
    db.commit()
    return {"id": str(p.id)}


# ---- commission rules ----
class RuleIn(BaseModel):
    percent: Decimal = Field(ge=0, le=100)
    fixed: Decimal = Field(default=Decimal(0), ge=0)
    currency: str = "USD"
    min_fee: Decimal | None = None
    max_fee: Decimal | None = None
    plan_code: str | None = None
    category: str | None = None
    min_order_value: Decimal | None = None
    is_active: bool = True


@router.get("/commission-rules")
def list_rules(c: Ctx = Depends(require_perm("commissions.manage")), db: Session = Depends(get_db)):
    return [{"id": str(r.id), "percent": str(r.percent), "fixed": str(r.fixed), "currency": r.currency, "plan_code": r.plan_code,
             "category": r.category, "min_order_value": str(r.min_order_value) if r.min_order_value is not None else None,
             "max_fee": str(r.max_fee) if r.max_fee is not None else None, "is_active": r.is_active}
            for r in db.scalars(select(T.CommissionRuleRow)).all()]


@router.post("/commission-rules")
def add_rule(body: RuleIn, c: Ctx = Depends(require_perm("commissions.manage")), db: Session = Depends(get_db)):
    r = T.CommissionRuleRow(**body.model_dump())
    db.add(r)
    audit(db, "commission_rule.create", "commission_rule", None, user_id=c.user.id, actor_type="admin", data=body.model_dump(mode="json"))
    db.commit()
    return {"id": str(r.id)}


# ---- users & orgs ----
@router.get("/users")
def users(c: Ctx = Depends(require_perm("users.view")), db: Session = Depends(get_db)):
    return [{"id": str(u.id), "email": u.email, "full_name": u.full_name, "platform_role": u.platform_role, "active": u.is_active}
            for u in db.scalars(select(T.User).order_by(T.User.created_at.desc()).limit(500)).all()]


class RoleIn(BaseModel):
    platform_role: str | None


@router.put("/users/{uid}/role")
def set_role(uid: str, body: RoleIn, c: Ctx = Depends(require_perm("*")), db: Session = Depends(get_db)):
    if body.platform_role and body.platform_role not in ADMIN_PERMISSIONS:
        raise HTTPException(422, "Unknown role")
    u = db.get(T.User, uuid.UUID(uid))
    u.platform_role = body.platform_role
    audit(db, "user.role_change", "user", u.id, user_id=c.user.id, actor_type="admin", data={"role": body.platform_role})
    db.commit()
    return {"ok": True}


@router.get("/stats")
def stats(c: Ctx = Depends(require_perm("procurements.view")), db: Session = Depends(get_db)):
    by_status = dict(db.execute(select(T.ProcurementRequest.status, func.count()).group_by(T.ProcurementRequest.status)).all())
    revenue = db.execute(select(T.PlatformCommission.currency, func.sum(T.PlatformCommission.amount))
                         .where(T.PlatformCommission.recognized.is_(True)).group_by(T.PlatformCommission.currency)).all()
    return {"requests_by_status": by_status, "organizations": db.scalar(select(func.count()).select_from(T.Organization)),
            "suppliers": db.scalar(select(func.count()).select_from(T.Supplier)),
            "recognized_commission": {cur: str(v) for cur, v in revenue}}


@router.get("/procurements")
def all_procurements(c: Ctx = Depends(require_perm("procurements.view")), db: Session = Depends(get_db)):
    return [{"id": str(r.id), "org": str(r.organization_id), "title": r.title, "status": r.status, "mode": r.agent_mode}
            for r in db.scalars(select(T.ProcurementRequest).order_by(T.ProcurementRequest.created_at.desc()).limit(300)).all()]


@router.get("/payments")
def payments(c: Ctx = Depends(require_perm("payments.view")), db: Session = Depends(get_db)):
    return [{"id": str(p.id), "request_id": str(p.request_id), "amount": str(p.amount), "currency": p.currency, "status": p.status, "provider": p.provider}
            for p in db.scalars(select(T.Payment).order_by(T.Payment.created_at.desc()).limit(300)).all()]


@router.get("/shipments")
def shipments(c: Ctx = Depends(require_perm("shipments.update")), db: Session = Depends(get_db)):
    return [{"id": str(s.id), "request_id": str(s.request_id), "status": s.status, "carrier": s.carrier, "tracking": s.tracking_number}
            for s in db.scalars(select(T.Shipment).order_by(T.Shipment.created_at.desc()).limit(300)).all()]


# ---- suppliers ----
@router.get("/suppliers")
def suppliers(c: Ctx = Depends(require_perm("suppliers.view")), db: Session = Depends(get_db)):
    return [{"id": str(s.id), "name": s.name, "country": s.country, "type": s.supplier_type, "website": s.website,
             "assessment": supplier_assessment(db, s)} for s in db.scalars(select(T.Supplier).order_by(T.Supplier.created_at.desc()).limit(300)).all()]


class SupplierVerifyIn(BaseModel):
    registration_number: str | None = None
    registration_verified_source: str | None = Field(default=None, description="Official registry URL/name where it was checked")
    sanctions_screened: bool | None = None
    sanctions_hit: bool | None = None
    years_in_business: int | None = None
    country: str | None = None
    address: str | None = None
    note: str = Field(min_length=3)


@router.post("/suppliers/{sid}/verification")
def verify_supplier(sid: str, body: SupplierVerifyIn, c: Ctx = Depends(require_perm("suppliers.verify")), db: Session = Depends(get_db)):
    s = db.get(T.Supplier, uuid.UUID(sid))
    if not s:
        raise HTTPException(404, "Not found")
    prof = dict(s.profile or {})
    for k in ("registration_verified_source", "sanctions_screened", "sanctions_hit", "years_in_business"):
        v = getattr(body, k)
        if v is not None:
            prof[k] = v
    s.profile = prof
    if body.registration_number:
        s.registration_number = body.registration_number
    if body.country:
        s.country = body.country
    if body.address:
        s.address = body.address
    a = supplier_assessment(db, s)
    s.verification_level = a["verification_level"]
    db.add(T.SupplierVerificationRecord(supplier_id=s.id, level=a["verification_level"], evidence={"input": body.model_dump(), "trail": a["evidence_trail"]}, verified_by=c.user.id))
    db.add(T.SupplierRiskAssessment(supplier_id=s.id, result=a, reliability=Decimal(str(a["reliability"])), risk_level=a["risk_level"]))
    audit(db, "supplier.verify", "supplier", s.id, user_id=c.user.id, actor_type="admin", data=body.model_dump())
    db.commit()
    return a


class DocReviewIn(BaseModel):
    supplier_id: str
    doc_type: str = Field(pattern="^(business_license|export_license|iso9001|ce|factory_audit|factory_photos|other)$")
    storage_key: str
    sha256: str
    approved: bool


@router.post("/suppliers/documents")
def review_doc(body: DocReviewIn, c: Ctx = Depends(require_perm("suppliers.verify")), db: Session = Depends(get_db)):
    d = T.SupplierDocument(supplier_id=uuid.UUID(body.supplier_id), doc_type=body.doc_type, storage_key=body.storage_key, sha256=body.sha256,
                           reviewed_by=c.user.id, review_status="approved" if body.approved else "rejected")
    db.add(d)
    db.commit()
    return {"id": str(d.id)}


# ---- logistics partners ----
class PartnerIn(BaseModel):
    name: str
    services: list[str]
    countries: list[str]
    contract_ref: str | None = None


@router.post("/logistics-partners")
def add_partner(body: PartnerIn, c: Ctx = Depends(require_perm("logistics.manage")), db: Session = Depends(get_db)):
    p = T.LogisticsPartner(**body.model_dump())
    db.add(p)
    db.commit()
    return {"id": str(p.id)}


@public.get("/logistics-partners")
def partners(db: Session = Depends(get_db)):
    return [{"id": str(p.id), "name": p.name, "services": p.services, "countries": p.countries}
            for p in db.scalars(select(T.LogisticsPartner).where(T.LogisticsPartner.is_active.is_(True))).all()]


# ---- exchange rates ----
class RateIn(BaseModel):
    base: str = Field(pattern="^[A-Z]{3}$")
    quote: str = Field(pattern="^[A-Z]{3}$")
    rate: Decimal = Field(gt=0)
    source: str = "manual"


@router.post("/exchange-rates")
def add_rate(body: RateIn, c: Ctx = Depends(require_perm("commissions.manage")), db: Session = Depends(get_db)):
    db.add(T.ExchangeRateRow(base=body.base, quote=body.quote, rate=body.rate, source=f"{body.source}:{c.user.email}", as_of=datetime.now(timezone.utc)))
    db.commit()
    return {"ok": True}


@router.post("/exchange-rates/refresh")
def refresh_rates(c: Ctx = Depends(require_perm("commissions.manage")), db: Session = Depends(get_db)):
    try:
        rates = CbuRates().fetch()
    except Exception as e:
        raise HTTPException(503, f"CBU rates unavailable: {e}")
    n = 0
    for r in rates:
        if not db.scalar(select(T.ExchangeRateRow).where(T.ExchangeRateRow.base == r.base, T.ExchangeRateRow.quote == r.quote,
                                                         T.ExchangeRateRow.as_of == r.as_of, T.ExchangeRateRow.source == r.source)):
            db.add(T.ExchangeRateRow(base=r.base, quote=r.quote, rate=r.rate, source=r.source, as_of=r.as_of))
            n += 1
    db.commit()
    return {"inserted": n}


@router.get("/exchange-rates")
def rates(c: Ctx = Depends(ctx), db: Session = Depends(get_db)):
    return [{"base": r.base, "quote": r.quote, "rate": str(r.rate), "source": r.source, "as_of": r.as_of.isoformat()}
            for r in db.scalars(select(T.ExchangeRateRow).order_by(T.ExchangeRateRow.as_of.desc()).limit(100)).all()]


# ---- integrations, audit, agents ----
@router.get("/integrations")
def integrations(c: Ctx = Depends(require_perm("audit.view"))):
    llm = get_provider().health()
    return {
        "llm": llm,
        "search": get_search_provider().health().as_dict(),
        "email": EmailChannel().health().as_dict(),
        "payments": get_payment_provider().health().as_dict(),
        "signatures": SignatureProvider().health().as_dict(),
        "carrier_tracking": {"name": "none", "configured": False, "operational": False, "detail": "manual partner updates only"},
        "marketplaces": {"name": "none", "configured": False, "operational": False, "detail": "no authorised marketplace API agreements yet"},
    }


@router.get("/audit")
def audit_log(c: Ctx = Depends(require_perm("audit.view")), db: Session = Depends(get_db)):
    return [{"at": a.at.isoformat(), "actor_type": a.actor_type, "action": a.action, "object": f"{a.object_type}:{a.object_id}", "data": a.data}
            for a in db.scalars(select(T.AuditLog).order_by(T.AuditLog.at.desc()).limit(500)).all()]


@router.get("/agent-actions")
def agent_actions(denied_only: bool = False, c: Ctx = Depends(require_perm("agents.review")), db: Session = Depends(get_db)):
    q = select(T.AgentAction).order_by(T.AgentAction.created_at.desc()).limit(500)
    if denied_only:
        q = q.where(T.AgentAction.allowed.is_(False))
    return [{"at": a.created_at.isoformat(), "request_id": str(a.request_id) if a.request_id else None, "agent": a.agent, "action": a.action,
             "allowed": a.allowed, "reason": a.reason} for a in db.scalars(q).all()]


_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
_PHONE = re.compile(r"\+?\d[\d\s()-]{7,}\d")


@router.get("/training-export", response_class=PlainTextResponse)
def training_export(c: Ctx = Depends(require_perm("agents.review")), db: Session = Depends(get_db)):
    """JSONL of supplier messages with the extraction and the final (possibly buyer-corrected) quotation.
    Emails, phone numbers and supplier names are removed. Use for prompt improvement or fine-tuning."""
    lines = []
    for m in db.scalars(select(T.CommunicationMessage).where(T.CommunicationMessage.direction == "inbound").limit(5000)).all():
        conv = db.get(T.SupplierConversation, m.conversation_id)
        s = db.get(T.Supplier, conv.supplier_id)
        text = _PHONE.sub("[phone]", _EMAIL.sub("[email]", m.body)).replace(s.name, "[supplier]")
        quotes = db.scalars(select(T.Quotation).where(T.Quotation.conversation_id == conv.id).order_by(T.Quotation.version)).all()
        label = next((q for q in quotes if q.source_message_id == m.id), None)
        corrected = next((q for q in quotes if label and q.version > label.version and q.entered_by == "manual"), None)
        final = corrected or label
        lines.append(json.dumps({
            "text": text, "kinds": (m.flags or {}).get("kinds"), "extracted": (m.extracted or {}).get("fields"),
            "label": None if not final else {"unit_price": str(final.unit_price) if final.unit_price is not None else None, "currency": final.currency,
                                             "moq": final.moq, "incoterm": final.incoterm, "payment_terms": final.payment_terms,
                                             "deposit_percent": str(final.deposit_percent) if final.deposit_percent is not None else None},
            "label_source": "buyer_correction" if corrected else "extraction" if label else None,
        }, ensure_ascii=False))
    return "\n".join(lines)


@router.get("/evals")
def run_evals(llm: bool = False, c: Ctx = Depends(require_perm("agents.review"))):
    from ..evals import run
    return run(llm)
