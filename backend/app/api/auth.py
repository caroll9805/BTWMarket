from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core import create_token, get_db, hash_password, verify_password
from ..models import tables as T
from ..services import audit
from .deps import Ctx, ctx

router = APIRouter(prefix="/api/auth", tags=["auth"])

_attempts: dict[str, list[float]] = {}


def _rate_limit(key: str, limit=10):
    import time
    now = time.time()
    hits = [t for t in _attempts.get(key, []) if now - t < 300]
    if len(hits) >= limit:
        raise HTTPException(429, "Too many attempts, try again later")
    hits.append(now)
    _attempts[key] = hits


class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=10, max_length=200)
    full_name: str = Field(default="", max_length=200)
    organization_name: str = Field(min_length=2, max_length=200)
    locale: str = Field(default="uz", pattern="^(en|ru|uz)$")
    account_type: str = Field(default="buyer", pattern="^(buyer|seller)$")
    country: str = Field(default="UZ", pattern="^[A-Z]{2}$")


class LoginIn(BaseModel):
    # Not EmailStr: existing accounts may use reserved domains (e.g. admin@procura.local) that the validator rejects.
    email: str = Field(min_length=3, max_length=320, pattern=r"^[^@\s]+@[^@\s]+$")
    password: str = Field(max_length=200)


@router.post("/register")
def register(body: RegisterIn, request: Request, db: Session = Depends(get_db)):
    _rate_limit("reg:" + (request.client.host if request.client else "?"))
    if db.scalar(select(T.User).where(T.User.email == body.email.lower())):
        raise HTTPException(409, "Email already registered")
    user = T.User(email=body.email.lower(), full_name=body.full_name, password_hash=hash_password(body.password), locale=body.locale)
    org = T.Organization(name=body.organization_name, kind=body.account_type, country=body.country)
    db.add_all([user, org])
    db.flush()
    if body.account_type == "seller":
        db.add(T.Supplier(name=body.organization_name, country=body.country, organization_id=org.id, supplier_type="manufacturer"))
    db.add(T.OrganizationMember(organization_id=org.id, user_id=user.id, role="owner"))
    free = db.scalar(select(T.SubscriptionPlan).where(T.SubscriptionPlan.code == ("seller_start" if body.account_type == "seller" else "free")))
    if free:
        db.add(T.Subscription(organization_id=org.id, plan_id=free.id))
    audit(db, "user.register", "user", user.id, org.id, user.id)
    db.commit()
    return {"token": create_token(str(user.id), str(org.id)), "organization_id": str(org.id)}


@router.post("/login")
def login(body: LoginIn, request: Request, db: Session = Depends(get_db)):
    _rate_limit("login:" + body.email.lower())
    user = db.scalar(select(T.User).where(T.User.email == body.email.lower()))
    if not user or not verify_password(body.password, user.password_hash) or not user.is_active:
        raise HTTPException(401, "Invalid credentials")
    m = db.scalar(select(T.OrganizationMember).where(T.OrganizationMember.user_id == user.id))
    audit(db, "user.login", "user", user.id, m.organization_id if m else None, user.id, ip=request.client.host if request.client else None)
    db.commit()
    return {"token": create_token(str(user.id), str(m.organization_id) if m else None)}


@router.get("/me")
def me(c: Ctx = Depends(ctx), db: Session = Depends(get_db)):
    org = db.get(T.Organization, c.org_id) if c.org_id else None
    return {"id": str(c.user.id), "email": c.user.email, "full_name": c.user.full_name, "locale": c.user.locale,
            "platform_role": c.user.platform_role, "organization": {"id": str(org.id), "name": org.name, "role": c.org_role, "kind": org.kind} if org else None,
            "telegram_linked": bool(c.user.telegram_chat_id)}
