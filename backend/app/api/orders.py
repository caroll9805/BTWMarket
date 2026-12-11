"""Order-stage endpoints for both sides of a deal.

* Contacts are hidden until the first order: the buyer sees the selected supplier's contacts (and the supplier
  sees the buyer's) only once an offer was selected and the request is in an order state.
* Platform sellers review the contract of a won order and upload their signed copy themselves.
* Supplier plan limits: catalog size and paid promotion ("Reklama") come from the seller's subscription.
"""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..core import get_db
from ..domain.specs import ProcurementBrief as BriefDC
from ..models import tables as T
from ..services import audit, latest_brief, plan_feature
from .deps import Ctx, buyer, owned
from .marketplace import SellerCtx, seller_ctx

router = APIRouter(prefix="/api", tags=["orders"])

ORDER_STATES = {"contract_preparation", "awaiting_signature", "awaiting_payment", "payment_confirmed", "production", "ready_for_shipment",
                "in_transit", "customs_processing", "out_for_delivery", "delivered", "inspection", "completed", "disputed"}


class Contacts(BaseModel):
    name: str
    country: str | None
    email: str | None
    phone: str | None
    website: str | None
    address: str | None
    revealed: bool
    reason: str | None


class SellerContract(BaseModel):
    contract_id: str
    request_id: str
    status: str
    order_status: str
    buyer: str
    product: str
    quantity: int
    unit: str
    unit_price: str
    currency: str
    version: int | None
    content_md: str | None
    sha256: str | None
    my_signature: str | None  # status of the supplier's uploaded signature
    buyer_contacts: Contacts | None


def _owner_contact(db, org_id) -> tuple[str | None, str | None]:
    m = db.scalar(select(T.OrganizationMember).where(T.OrganizationMember.organization_id == org_id, T.OrganizationMember.role == "owner"))
    u = db.get(T.User, m.user_id) if m else None
    return (u.email if u else None), None


@router.get("/procurements/{rid}/supplier-contacts", response_model=Contacts)
def supplier_contacts(rid: str, c: Ctx = Depends(buyer), db: Session = Depends(get_db)):
    req = owned(db, T.ProcurementRequest, rid, c.org_id)
    q = db.get(T.Quotation, req.selected_quotation_id) if req.selected_quotation_id else None
    if not q:
        raise HTTPException(409, "Select an offer first")
    s = db.get(T.Supplier, q.supplier_id)
    if req.status not in ORDER_STATES:
        return {"name": s.name, "country": s.country, "email": None, "phone": None, "website": None, "address": None, "revealed": False,
                "reason": "Contacts unlock after the first order"}
    email = db.scalar(select(T.SupplierContact.value).where(T.SupplierContact.supplier_id == s.id, T.SupplierContact.channel == "email"))
    phone = db.scalar(select(T.SupplierContact.value).where(T.SupplierContact.supplier_id == s.id, T.SupplierContact.channel == "phone"))
    if not email and s.organization_id:
        email, _ = _owner_contact(db, s.organization_id)
    audit(db, "contacts.revealed", "supplier", s.id, c.org_id, c.user.id, data={"request_id": rid})
    db.commit()
    return {"name": s.name, "country": s.country, "email": email, "phone": phone, "website": s.website, "address": s.address, "revealed": True, "reason": None}


def _seller_contracts(db, sc: SellerCtx):
    rows = db.execute(select(T.Contract, T.Quotation).join(T.Quotation, T.Contract.quotation_id == T.Quotation.id)
                      .where(T.Quotation.supplier_id == sc.supplier.id, T.Contract.status != "void")).all()
    return rows


def _seller_contract_out(db, k: T.Contract, q: T.Quotation) -> dict:
    req = db.get(T.ProcurementRequest, k.request_id)
    b = BriefDC.from_dict(latest_brief(db, req).data)
    v = db.scalar(select(T.ContractVersion).where(T.ContractVersion.contract_id == k.id).order_by(T.ContractVersion.version.desc()))
    sig = db.scalar(select(T.Signature).where(T.Signature.contract_version_id == v.id, T.Signature.party == "supplier")) if v else None
    org = db.get(T.Organization, req.organization_id)
    email, _ = _owner_contact(db, org.id)
    return {"contract_id": str(k.id), "request_id": str(req.id), "status": k.status, "order_status": req.status, "buyer": org.name,
            "product": b.product, "quantity": b.quantity, "unit": b.quantity_unit, "unit_price": str(q.unit_price), "currency": q.currency or "",
            "version": v.version if v else None, "content_md": v.content_md if v else None, "sha256": v.sha256 if v else None,
            "my_signature": sig.status if sig else None,
            "buyer_contacts": {"name": org.name, "country": org.country, "email": email, "phone": None, "website": None, "address": None,
                               "revealed": True, "reason": None}}


@router.get("/seller/contracts", response_model=list[SellerContract])
def seller_contracts(sc: SellerCtx = Depends(seller_ctx), db: Session = Depends(get_db)):
    return [_seller_contract_out(db, k, q) for k, q in _seller_contracts(db, sc)]


@router.post("/seller/contracts/{cid}/signature")
async def seller_sign(cid: str, file: UploadFile = File(...), sc: SellerCtx = Depends(seller_ctx), db: Session = Depends(get_db)):
    from .execution import _store_upload

    try:
        k = db.get(T.Contract, uuid.UUID(cid))
    except ValueError:
        k = None
    q = db.get(T.Quotation, k.quotation_id) if k else None
    if not k or not q or q.supplier_id != sc.supplier.id:
        raise HTTPException(404, "Not found")
    if k.status not in ("buyer_approved", "supplier_accepted"):
        raise HTTPException(409, "The buyer has not approved this contract yet")
    v = db.scalar(select(T.ContractVersion).where(T.ContractVersion.contract_id == k.id).order_by(T.ContractVersion.version.desc()))
    key, _ = await _store_upload(file)
    db.add(T.Signature(contract_version_id=v.id, party="supplier", method="manual_upload", signed_document_key=key, status="pending_review"))
    k.status = "supplier_accepted"
    audit(db, "contract.signature_uploaded", "contract", k.id, sc.c.org_id, sc.c.user.id, data={"party": "supplier", "file": key})
    db.commit()
    return {"status": "pending_review"}


# ---------------- supplier plan limits ----------------
class PromoteIn(BaseModel):
    promoted: bool


def catalog_limit(db, org_id) -> int | None:
    v = plan_feature(db, org_id, "catalog_limit")
    if v is None:
        from .billing import _active  # sellers without a seller_* plan are on Start
        sub = _active(db, org_id)
        plan = db.get(T.SubscriptionPlan, sub.plan_id) if sub else None
        return 50 if not plan or not plan.code.startswith("seller_") else None
    return v.get("limit")


@router.put("/seller/products/{pid}/promote")
def promote(pid: str, body: PromoteIn, sc: SellerCtx = Depends(seller_ctx), db: Session = Depends(get_db)):
    try:
        p = db.get(T.SellerProduct, uuid.UUID(pid))
    except ValueError:
        p = None
    if not p or p.supplier_id != sc.supplier.id:
        raise HTTPException(404, "Not found")
    if body.promoted and not (plan_feature(db, sc.c.org_id, "promotion") or {}).get("enabled"):
        raise HTTPException(402, "Promotion is included in the Pro plan")
    p.is_sponsored = body.promoted
    db.commit()
    return {"promoted": p.is_sponsored}


def enforce_catalog_limit(db, sc: SellerCtx):
    limit = catalog_limit(db, sc.c.org_id)
    if limit is None:
        return
    n = db.scalar(select(func.count()).select_from(T.SellerProduct).where(T.SellerProduct.supplier_id == sc.supplier.id, T.SellerProduct.is_active.is_(True)))
    if n >= limit:
        raise HTTPException(402, f"Your plan allows {limit} active products; upgrade to Growth for an unlimited catalog")
