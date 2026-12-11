from __future__ import annotations

import uuid
from dataclasses import dataclass

from fastapi import Depends, Header, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core import decode_token, get_db
from ..models import tables as T

# Platform admin roles → granted permission codes (seeded into roles/permissions; this is the default map)
ADMIN_PERMISSIONS = {
    "super_admin": {"*"},
    "finance_admin": {"payments.confirm", "payments.view", "refunds.manage", "commissions.manage", "audit.view"},
    "supplier_verification_admin": {"suppliers.verify", "suppliers.view", "audit.view"},
    "procurement_ops_admin": {"procurements.view", "contracts.verify", "agents.review", "suppliers.view", "audit.view"},
    "logistics_admin": {"logistics.manage", "shipments.update", "audit.view"},
    "support_admin": {"procurements.view", "users.view"},
    # Competition Committee specialist: BTWMarket Monitor only
    "regulator": {"monitor.view", "monitor.cases"},
}


@dataclass
class Ctx:
    user: T.User
    org_id: uuid.UUID | None
    org_role: str | None


def ctx(authorization: str = Header(default=""), db: Session = Depends(get_db)) -> Ctx:
    if not authorization.lower().startswith("bearer "):
        raise HTTPException(401, "Not authenticated")
    data = decode_token(authorization[7:])
    if not data:
        raise HTTPException(401, "Invalid or expired token")
    user = db.get(T.User, uuid.UUID(data["sub"]))
    if not user or not user.is_active:
        raise HTTPException(401, "User inactive")
    org_id = uuid.UUID(data["org"]) if data.get("org") else None
    role = None
    if org_id:
        m = db.scalar(select(T.OrganizationMember).where(T.OrganizationMember.organization_id == org_id, T.OrganizationMember.user_id == user.id))
        if not m:
            raise HTTPException(403, "Not a member of this organization")
        role = m.role
    return Ctx(user, org_id, role)


def buyer(c: Ctx = Depends(ctx)) -> Ctx:
    if not c.org_id:
        raise HTTPException(403, "Organization context required")
    return c


def buyer_approver(c: Ctx = Depends(buyer)) -> Ctx:
    if c.org_role not in ("owner", "admin", "approver"):
        raise HTTPException(403, "Only organization owners/admins/approvers can approve commitments")
    return c


def require_perm(code: str):
    def dep(c: Ctx = Depends(ctx)) -> Ctx:
        perms = ADMIN_PERMISSIONS.get(c.user.platform_role or "", set())
        if "*" not in perms and code not in perms:
            raise HTTPException(403, f"Missing permission {code}")
        return c
    return dep


def owned(db: Session, model, obj_id, org_id):
    """Object-level authorization: tenant rows are only reachable by their organization."""
    try:
        oid = uuid.UUID(str(obj_id))
    except ValueError:
        raise HTTPException(404, "Not found")
    obj = db.get(model, oid)
    if not obj or getattr(obj, "organization_id", None) != org_id:
        raise HTTPException(404, "Not found")
    return obj
