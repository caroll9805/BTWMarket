"""Subscriptions (buyer and supplier tiers), payment options and the admin queues that unblock orders.

Paid plan changes are never "instant": they create a `pending_payment` subscription with bank-transfer
instructions; a finance admin activates it after the money arrives. Free plans switch immediately.
Escrow, deferred payment and BTWMarket logistics are listed as future integrations — shown, never faked.
"""
from __future__ import annotations

import uuid
from datetime import date, timedelta
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..core import get_db
from ..models import tables as T
from ..services import audit, commission_rules, plan_code
from .deps import Ctx, ctx, require_perm

router = APIRouter(prefix="/api/billing", tags=["billing"])
admin = APIRouter(prefix="/api/admin", tags=["admin"])

SELLER_PREFIX = "seller_"


def audience(org: T.Organization) -> str:
    return "seller" if org.kind == "seller" else "buyer"


def _plan_audience(code: str) -> str:
    return "seller" if code.startswith(SELLER_PREFIX) else "buyer"


def _org_ctx(c: Ctx = Depends(ctx)) -> Ctx:
    if not c.org_id:
        raise HTTPException(403, "Organization context required")
    return c


def _owner(c: Ctx = Depends(_org_ctx)) -> Ctx:
    if c.org_role not in ("owner", "admin"):
        raise HTTPException(403, "Only the organization owner can change the plan")
    return c


# ---------------- schemas ----------------
class PlanOut(BaseModel):
    code: str
    name: str
    audience: str
    price_monthly: str
    price_yearly: str
    currency: str
    features: dict
    current: bool


class PendingOut(BaseModel):
    id: str
    plan_code: str
    plan_name: str
    period: str
    amount: str
    currency: str
    reference: str
    instructions: str


class Usage(BaseModel):
    active_requests: int | None = None
    ai_messages_this_month: int | None = None
    products: int | None = None


class SubscriptionOut(BaseModel):
    plan_code: str
    plan_name: str
    audience: str
    status: str
    period: str
    current_period_end: date | None
    features: dict
    pending: PendingOut | None
    usage: Usage


class ChangeIn(BaseModel):
    plan_code: str = Field(min_length=2, max_length=30)
    period: str = Field(default="monthly", pattern="^(monthly|yearly)$")


class PaymentOption(BaseModel):
    code: str
    status: str  # available | coming_soon
    fee_percent: str | None
    note: str


class PendingSub(BaseModel):
    id: str
    organization: str
    plan_code: str
    period: str
    amount: str
    currency: str
    reference: str
    requested_at: str | None


class PendingSignature(BaseModel):
    contract_id: str
    request_id: str
    organization: str
    product: str
    parties_uploaded: list[str]


# ---------------- helpers ----------------
def _features(db, plan_id) -> dict:
    return {f.key: f.value for f in db.scalars(select(T.PlanFeature).where(T.PlanFeature.plan_id == plan_id))}


def _active(db, org_id) -> T.Subscription | None:
    return db.scalar(select(T.Subscription).where(T.Subscription.organization_id == org_id, T.Subscription.status == "active"))


def _pending(db, org_id) -> T.Subscription | None:
    return db.scalar(select(T.Subscription).where(T.Subscription.organization_id == org_id, T.Subscription.status == "pending_payment"))


def _price(p: T.SubscriptionPlan, period: str) -> Decimal:
    return Decimal(p.price_yearly if period == "yearly" else p.price_monthly)


def _ref(sub: T.Subscription) -> str:
    return "SUB-" + str(sub.id)[:8].upper()


INSTRUCTIONS = ("Pay the invoice by bank transfer quoting the reference. The plan activates as soon as a BTWMarket finance "
                "administrator confirms the payment. Your current plan stays active until then.")


def _default_plan(db, org: T.Organization) -> T.SubscriptionPlan | None:
    code = "seller_start" if audience(org) == "seller" else "free"
    return db.scalar(select(T.SubscriptionPlan).where(T.SubscriptionPlan.code == code))


# ---------------- endpoints ----------------
@router.get("/plans", response_model=list[PlanOut])
def plans(c: Ctx = Depends(_org_ctx), db: Session = Depends(get_db)):
    org = db.get(T.Organization, c.org_id)
    aud = audience(org)
    sub = _active(db, c.org_id)
    out = []
    for p in db.scalars(select(T.SubscriptionPlan).where(T.SubscriptionPlan.is_active.is_(True)).order_by(T.SubscriptionPlan.sort_order)):
        if _plan_audience(p.code) != aud or p.code == "enterprise":
            continue
        out.append({"code": p.code, "name": p.name, "audience": aud, "price_monthly": str(Decimal(p.price_monthly).normalize()),
                    "price_yearly": str(Decimal(p.price_yearly).normalize()), "currency": p.currency, "features": _features(db, p.id),
                    "current": bool(sub and sub.plan_id == p.id) or (not sub and p.code in ("free", "seller_start"))})
    return out


@router.get("/subscription", response_model=SubscriptionOut)
def subscription(c: Ctx = Depends(_org_ctx), db: Session = Depends(get_db)):
    org = db.get(T.Organization, c.org_id)
    sub = _active(db, c.org_id)
    plan = db.get(T.SubscriptionPlan, sub.plan_id) if sub else _default_plan(db, org)
    if sub and audience(org) == "seller" and not plan.code.startswith(SELLER_PREFIX):
        plan = _default_plan(db, org) or plan  # sellers registered before seller tiers existed are on Start
    pend = _pending(db, c.org_id)
    pending = None
    if pend:
        pp = db.get(T.SubscriptionPlan, pend.plan_id)
        pending = {"id": str(pend.id), "plan_code": pp.code, "plan_name": pp.name, "period": pend.period, "amount": str(_price(pp, pend.period).normalize()),
                   "currency": pp.currency, "reference": _ref(pend), "instructions": INSTRUCTIONS}
    period = date.today().strftime("%Y-%m")
    usage = {"ai_messages_this_month": db.scalar(select(func.coalesce(func.sum(T.UsageRecord.quantity), 0)).where(
        T.UsageRecord.organization_id == c.org_id, T.UsageRecord.metric == "ai_messages", T.UsageRecord.period == period))}
    if audience(org) == "seller":
        s = db.scalar(select(T.Supplier).where(T.Supplier.organization_id == c.org_id))
        usage["products"] = db.scalar(select(func.count()).select_from(T.SellerProduct).where(T.SellerProduct.supplier_id == s.id, T.SellerProduct.is_active.is_(True))) if s else 0
    else:
        usage["active_requests"] = db.scalar(select(func.count()).select_from(T.ProcurementRequest).where(
            T.ProcurementRequest.organization_id == c.org_id, T.ProcurementRequest.status.notin_(("draft", "completed", "cancelled", "refunded"))))
    return {"plan_code": plan.code if plan else "free", "plan_name": plan.name if plan else "Free", "audience": audience(org),
            "status": sub.status if sub else "active", "period": sub.period if sub else "monthly",
            "current_period_end": sub.current_period_end if sub else None, "features": _features(db, plan.id) if plan else {},
            "pending": pending, "usage": usage}


@router.post("/subscription", response_model=SubscriptionOut)
def change_plan(body: ChangeIn, c: Ctx = Depends(_owner), db: Session = Depends(get_db)):
    org = db.get(T.Organization, c.org_id)
    plan = db.scalar(select(T.SubscriptionPlan).where(T.SubscriptionPlan.code == body.plan_code, T.SubscriptionPlan.is_active.is_(True)))
    if not plan or _plan_audience(plan.code) != audience(org) or plan.code == "enterprise":
        raise HTTPException(404, "Plan not available for this account")
    old = _pending(db, c.org_id)
    if old:
        old.status = "cancelled"
    price = _price(plan, body.period)
    if price == 0:
        for s in db.scalars(select(T.Subscription).where(T.Subscription.organization_id == c.org_id, T.Subscription.status == "active")):
            s.status = "replaced"
        db.add(T.Subscription(organization_id=c.org_id, plan_id=plan.id, status="active", period=body.period))
    else:
        db.add(T.Subscription(organization_id=c.org_id, plan_id=plan.id, status="pending_payment", period=body.period))
    audit(db, "subscription.change_requested", "organization", c.org_id, c.org_id, c.user.id, data=body.model_dump())
    db.commit()
    return subscription(c, db)


@router.delete("/subscription/pending", response_model=SubscriptionOut)
def cancel_pending(c: Ctx = Depends(_owner), db: Session = Depends(get_db)):
    p = _pending(db, c.org_id)
    if p:
        p.status = "cancelled"
        db.commit()
    return subscription(c, db)


@router.get("/payment-options", response_model=list[PaymentOption])
def payment_options(c: Ctx = Depends(_org_ctx), db: Session = Depends(get_db)):
    org_plan = plan_code(db, c.org_id)
    rules = commission_rules(db)
    fitting = [r for r in rules if r.plan in (None, org_plan)] or rules
    fee = format(min((Decimal(r.percent) for r in fitting), default=Decimal("3")).normalize(), "f")
    return [
        {"code": "manual_bank_transfer", "status": "available", "fee_percent": fee,
         "note": "Bank transfer to the account in the signed contract; finance confirms against the bank statement."},
        {"code": "escrow", "status": "coming_soon", "fee_percent": None,
         "note": "Funds held by a licensed payment partner until you accept delivery. Requires a partner agreement (not yet signed)."},
        {"code": "deferred", "status": "coming_soon", "fee_percent": None,
         "note": "Pay 30–60 days after delivery through a financing partner. Requires a lending partner (not yet signed)."},
        {"code": "btw_logistics", "status": "coming_soon", "fee_percent": None,
         "note": "Door-to-door delivery booked through BTWMarket partners. Today you enter logistics quotes from your forwarder."},
    ]


# ---------------- admin queues ----------------
@admin.get("/billing/pending", response_model=list[PendingSub])
def pending_subscriptions(c: Ctx = Depends(require_perm("payments.confirm")), db: Session = Depends(get_db)):
    out = []
    for s in db.scalars(select(T.Subscription).where(T.Subscription.status == "pending_payment").order_by(T.Subscription.created_at)):
        p, o = db.get(T.SubscriptionPlan, s.plan_id), db.get(T.Organization, s.organization_id)
        out.append({"id": str(s.id), "organization": o.name, "plan_code": p.code, "period": s.period, "amount": str(_price(p, s.period).normalize()),
                    "currency": p.currency, "reference": _ref(s), "requested_at": s.created_at.isoformat() if s.created_at else None})
    return out


@admin.post("/billing/{sid}/confirm")
def confirm_subscription(sid: str, c: Ctx = Depends(require_perm("payments.confirm")), db: Session = Depends(get_db)):
    try:
        s = db.get(T.Subscription, uuid.UUID(sid))
    except ValueError:
        s = None
    if not s or s.status != "pending_payment":
        raise HTTPException(404, "No pending subscription")
    for old in db.scalars(select(T.Subscription).where(T.Subscription.organization_id == s.organization_id, T.Subscription.status == "active")):
        old.status = "replaced"
    s.status = "active"
    s.current_period_end = date.today() + timedelta(days=365 if s.period == "yearly" else 30)
    audit(db, "subscription.activated", "subscription", s.id, s.organization_id, c.user.id, "admin", data={"ref": _ref(s)})
    db.commit()
    return {"status": "active", "current_period_end": s.current_period_end.isoformat()}


@admin.get("/contracts/pending-signatures", response_model=list[PendingSignature])
def pending_signatures(c: Ctx = Depends(require_perm("contracts.verify")), db: Session = Depends(get_db)):
    from ..domain.specs import ProcurementBrief as BriefDC
    from ..services import latest_brief

    out = []
    for k in db.scalars(select(T.Contract).where(T.Contract.status.in_(("buyer_approved", "supplier_accepted")))):
        v = db.scalar(select(T.ContractVersion).where(T.ContractVersion.contract_id == k.id).order_by(T.ContractVersion.version.desc()))
        sigs = db.scalars(select(T.Signature).where(T.Signature.contract_version_id == v.id, T.Signature.status == "pending_review")).all() if v else []
        req = db.get(T.ProcurementRequest, k.request_id)
        out.append({"contract_id": str(k.id), "request_id": str(k.request_id), "organization": db.get(T.Organization, k.organization_id).name,
                    "product": BriefDC.from_dict(latest_brief(db, req).data).product, "parties_uploaded": sorted({s.party for s in sigs})})
    return out

