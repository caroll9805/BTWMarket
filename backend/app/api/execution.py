"""Contracts, payments, logistics, shipments, delivery acceptance, disputes."""
from __future__ import annotations

import hashlib
import json
import os
import uuid
from decimal import Decimal

from fastapi import APIRouter, Depends, File, Header, HTTPException, Request, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core import get_db, settings
from ..domain.incoterms import INCOTERMS
from ..domain.money import Money
from ..domain.specs import ProcurementBrief as BriefDC
from ..domain.workflow import can_shipment_transition
from ..integrations.payments import HmacWebhookProvider, get_payment_provider
from ..models import tables as T
from ..services import (ServiceError, _jsonable, advance, agent_check, audit, commission_rules, latest_brief, payment_breakdown,
                        plan_code, render_contract)
from ..domain.commission import compute_commission, select_rule
from .deps import Ctx, buyer, buyer_approver, owned, require_perm

router = APIRouter(prefix="/api", tags=["execution"])

ALLOWED_UPLOAD = {"application/pdf": ".pdf", "image/png": ".png", "image/jpeg": ".jpg"}


def _err(e: ServiceError):
    raise HTTPException(e.status, str(e))


async def _store_upload(f: UploadFile) -> tuple[str, str]:
    if f.content_type not in ALLOWED_UPLOAD:
        raise HTTPException(415, "Only PDF, PNG or JPEG allowed")
    data = await f.read(settings().max_upload_mb * 1024 * 1024 + 1)
    if len(data) > settings().max_upload_mb * 1024 * 1024:
        raise HTTPException(413, "File too large")
    magic = {b"%PDF": ".pdf", b"\x89PNG": ".png", b"\xff\xd8\xff": ".jpg"}
    if not any(data.startswith(m) and ext == ALLOWED_UPLOAD[f.content_type] for m, ext in magic.items()):
        raise HTTPException(415, "File content does not match its type")
    sha = hashlib.sha256(data).hexdigest()
    os.makedirs(settings().storage_dir, exist_ok=True)
    key = f"{sha}{ALLOWED_UPLOAD[f.content_type]}"  # content-addressed; never uses user-supplied filename
    with open(os.path.join(settings().storage_dir, key), "wb") as out:
        out.write(data)
    return key, sha


# ---------------- contracts ----------------
class ContractIn(BaseModel):
    inspection: str = "Pre-shipment inspection with photos and quantity confirmation"
    warranty: str = "Supplier warrants goods free of material defects for 12 months from delivery"
    penalties: str = "0.1% of contract value per day of delay, capped at 10%, where permitted by governing law"
    governing_law: str = "Republic of Uzbekistan"
    disputes: str = "Negotiation for 30 days, then the competent court / arbitration agreed by the parties"
    buyer_legal_name: str | None = None


@router.post("/procurements/{rid}/contract")
def draft_contract(rid: str, body: ContractIn, c: Ctx = Depends(buyer), db: Session = Depends(get_db)):
    req = owned(db, T.ProcurementRequest, rid, c.org_id)
    if req.status != "contract_preparation" or not req.selected_quotation_id:
        raise HTTPException(409, "Select an offer first")
    d = agent_check(db, req, "contract_preparation", "draft_contract")
    q = db.get(T.Quotation, req.selected_quotation_id)
    s = db.get(T.Supplier, q.supplier_id)
    brief = BriefDC.from_dict(latest_brief(db, req).data)
    org = db.get(T.Organization, c.org_id)
    contract = db.scalar(select(T.Contract).where(T.Contract.request_id == req.id, T.Contract.status != "void"))
    if not contract:
        contract = T.Contract(organization_id=c.org_id, request_id=req.id, quotation_id=q.id, governing_law=body.governing_law)
        db.add(contract)
        db.flush()
    elif contract.status != "draft":
        raise HTTPException(409, "Contract already approved; void it to redraft")
    versions = db.scalars(select(T.ContractVersion).where(T.ContractVersion.contract_id == contract.id)).all()
    total = Money(q.unit_price * brief.quantity, q.currency).rounded().amount
    terms = {
        "buyer": body.buyer_legal_name or org.name, "supplier": s.name, "supplier_country": s.country or "—",
        "ref": str(req.id)[:8].upper(), "product": brief.product, "quantity": brief.quantity, "unit": brief.quantity_unit,
        "spec_rows": "\n".join(f"| {a.key.replace('_', ' ')} | {a.value}{(' ' + a.unit) if a.unit else ''} |" for a in brief.attributes) or "| — | — |",
        "unit_price": str(q.unit_price), "currency": q.currency, "total": str(total),
        "incoterm": q.incoterm or "EXW", "incoterm_explain": INCOTERMS[q.incoterm or "EXW"]["explain"],
        "destination": f"{brief.destination_city or '—'}, {brief.destination_country}", "arrival": brief.required_arrival or "as agreed",
        "payment_terms": q.payment_terms or "to be agreed", "inspection": body.inspection, "packaging": brief.packaging or "Export-standard packaging suitable for the transport mode",
        "warranty": body.warranty, "penalties": body.penalties, "law": body.governing_law, "disputes": body.disputes,
    }
    md, sha = render_contract(len(versions) + 1, terms)
    v = T.ContractVersion(contract_id=contract.id, version=len(versions) + 1, content_md=md, sha256=sha, terms=_jsonable(terms),
                          created_by="agent" if d.allowed else f"user:{c.user.id}")
    db.add(v)
    audit(db, "contract.draft", "contract", contract.id, c.org_id, c.user.id, data={"version": v.version, "sha256": sha})
    db.commit()
    return {"contract_id": str(contract.id), "version": v.version, "sha256": sha, "content_md": md, "status": contract.status}


@router.get("/procurements/{rid}/contract")
def get_contract(rid: str, c: Ctx = Depends(buyer), db: Session = Depends(get_db)):
    req = owned(db, T.ProcurementRequest, rid, c.org_id)
    contract = db.scalar(select(T.Contract).where(T.Contract.request_id == req.id, T.Contract.status != "void"))
    if not contract:
        raise HTTPException(404, "No contract yet")
    vs = db.scalars(select(T.ContractVersion).where(T.ContractVersion.contract_id == contract.id).order_by(T.ContractVersion.version)).all()
    sigs = db.scalars(select(T.Signature).where(T.Signature.contract_version_id == vs[-1].id)).all() if vs else []
    return {"contract_id": str(contract.id), "status": contract.status,
            "versions": [{"version": v.version, "sha256": v.sha256, "content_md": v.content_md, "created_by": v.created_by} for v in vs],
            "signatures": [{"party": s.party, "method": s.method, "status": s.status} for s in sigs]}


@router.post("/contracts/{cid}/approve")
def approve_contract(cid: str, c: Ctx = Depends(buyer_approver), db: Session = Depends(get_db)):
    contract = owned(db, T.Contract, cid, c.org_id)
    if contract.status != "draft":
        raise HTTPException(409, "Contract is not a draft")
    contract.status = "buyer_approved"
    req = db.get(T.ProcurementRequest, contract.request_id)
    try:
        advance(db, req, "awaiting_signature", "buyer", c.user.id, {"contract_id": cid})
    except ServiceError as e:
        _err(e)
    db.commit()
    return {"status": contract.status}


@router.post("/contracts/{cid}/signatures/{party}")
async def upload_signature(cid: str, party: str, file: UploadFile = File(...), c: Ctx = Depends(buyer_approver), db: Session = Depends(get_db)):
    """Manual signature method: upload the signed PDF. It is NOT considered signed until an admin verifies it."""
    if party not in ("buyer", "supplier"):
        raise HTTPException(404, "Unknown party")
    contract = owned(db, T.Contract, cid, c.org_id)
    if contract.status not in ("buyer_approved", "supplier_accepted"):
        raise HTTPException(409, "Contract must be approved by the buyer first")
    v = db.scalar(select(T.ContractVersion).where(T.ContractVersion.contract_id == contract.id).order_by(T.ContractVersion.version.desc()))
    key, _ = await _store_upload(file)
    db.add(T.Signature(contract_version_id=v.id, party=party, method="manual_upload", signed_document_key=key, status="pending_review"))
    audit(db, "contract.signature_uploaded", "contract", contract.id, c.org_id, c.user.id, data={"party": party, "file": key})
    db.commit()
    return {"status": "pending_review"}


@router.post("/admin/contracts/{cid}/verify-signatures")
def verify_signatures(cid: str, c: Ctx = Depends(require_perm("contracts.verify")), db: Session = Depends(get_db)):
    contract = db.get(T.Contract, uuid.UUID(cid))
    if not contract:
        raise HTTPException(404, "Not found")
    v = db.scalar(select(T.ContractVersion).where(T.ContractVersion.contract_id == contract.id).order_by(T.ContractVersion.version.desc()))
    sigs = db.scalars(select(T.Signature).where(T.Signature.contract_version_id == v.id)).all()
    parties = {s.party for s in sigs}
    if parties != {"buyer", "supplier"}:
        raise HTTPException(409, "Both buyer and supplier signed documents are required")
    for s in sigs:
        s.status, s.verified_by = "verified", c.user.id
    contract.status = "signed"
    req = db.get(T.ProcurementRequest, contract.request_id)
    advance(db, req, "awaiting_payment", "signature_provider", c.user.id, {"method": "manual_upload_admin_verified"})
    audit(db, "contract.signed_verified", "contract", contract.id, contract.organization_id, c.user.id, "admin")
    db.commit()
    return {"status": "signed"}


# ---------------- payments ----------------
@router.get("/procurements/{rid}/payment-breakdown")
def get_breakdown(rid: str, c: Ctx = Depends(buyer), db: Session = Depends(get_db)):
    req = owned(db, T.ProcurementRequest, rid, c.org_id)
    if not req.selected_quotation_id:
        raise HTTPException(409, "No selected offer")
    q = db.get(T.Quotation, req.selected_quotation_id)
    return payment_breakdown(db, req, q, BriefDC.from_dict(latest_brief(db, req).data).quantity)


@router.post("/procurements/{rid}/payments")
def create_payment(rid: str, idempotency_key: str = Header(..., alias="Idempotency-Key"), c: Ctx = Depends(buyer_approver), db: Session = Depends(get_db)):
    req = owned(db, T.ProcurementRequest, rid, c.org_id)
    existing = db.scalar(select(T.Payment).where(T.Payment.idempotency_key == idempotency_key))
    if existing:
        if existing.organization_id != c.org_id:
            raise HTTPException(409, "Idempotency key conflict")
        return {"payment_id": str(existing.id), "status": existing.status, "breakdown": existing.breakdown}
    active = db.scalar(select(T.Payment).where(T.Payment.request_id == req.id, T.Payment.status.notin_(["failed", "refunded"])))
    if active:  # one active payment per order, whatever key the browser sends (refresh-safe)
        return {"payment_id": str(active.id), "status": active.status, "breakdown": active.breakdown, "instructions": _instructions(active)}
    if req.status != "awaiting_payment":
        raise HTTPException(409, "Contract must be signed before payment")
    contract = db.scalar(select(T.Contract).where(T.Contract.request_id == req.id, T.Contract.status == "signed"))
    q = db.get(T.Quotation, req.selected_quotation_id)
    bd = payment_breakdown(db, req, q, BriefDC.from_dict(latest_brief(db, req).data).quantity)
    provider = get_payment_provider()
    intent = provider.create_intent(Decimal(bd["estimated_payable"]), q.currency, idempotency_key, {"request_id": rid})
    p = T.Payment(organization_id=c.org_id, request_id=req.id, contract_id=contract.id, amount=intent.amount, currency=intent.currency,
                  provider=intent.provider, provider_ref=intent.provider_ref, idempotency_key=idempotency_key, status=intent.status, breakdown=bd)
    db.add(p)
    audit(db, "payment.created", "payment", p.id, c.org_id, c.user.id, data={"amount": str(p.amount), "currency": p.currency})
    db.commit()
    return {"payment_id": str(p.id), "status": p.status, "breakdown": bd, "instructions": _instructions(p)}


def _instructions(p):
    if p.provider != "manual_bank_transfer":
        return None
    return ("Transfer the payable amount to the bank details stated in the signed contract, then upload the transfer proof. "
            "A BTWMarket finance administrator confirms it against the bank statement.")


@router.get("/procurements/{rid}/payments")
def list_payments(rid: str, c: Ctx = Depends(buyer), db: Session = Depends(get_db)):
    req = owned(db, T.ProcurementRequest, rid, c.org_id)
    rows = db.scalars(select(T.Payment).where(T.Payment.request_id == req.id).order_by(T.Payment.created_at.desc())).all()
    out = []
    for p in rows:
        proof = db.scalar(select(T.PaymentTransaction).where(T.PaymentTransaction.payment_id == p.id, T.PaymentTransaction.kind == "proof_uploaded"))
        out.append({"payment_id": str(p.id), "status": p.status, "amount": str(p.amount), "currency": p.currency, "breakdown": p.breakdown,
                    "instructions": _instructions(p), "proof_uploaded": proof is not None})
    return out


@router.post("/payments/{pid}/proof")
async def payment_proof(pid: str, file: UploadFile = File(...), c: Ctx = Depends(buyer_approver), db: Session = Depends(get_db)):
    p = owned(db, T.Payment, pid, c.org_id)
    key, sha = await _store_upload(file)
    p.status = "proof_uploaded"
    db.add(T.PaymentTransaction(payment_id=p.id, kind="proof_uploaded", amount=p.amount, currency=p.currency, raw={"file": key, "sha256": sha}))
    db.commit()
    return {"status": p.status}


class ConfirmIn(BaseModel):
    bank_reference: str = Field(min_length=3)
    amount_received: Decimal = Field(gt=0)


@router.post("/admin/payments/{pid}/confirm")
def confirm_payment(pid: str, body: ConfirmIn, c: Ctx = Depends(require_perm("payments.confirm")), db: Session = Depends(get_db)):
    p = db.get(T.Payment, uuid.UUID(pid))
    if not p:
        raise HTTPException(404, "Not found")
    if p.status == "confirmed":
        return {"status": "confirmed"}
    if body.amount_received != p.amount:
        raise HTTPException(409, f"Amount received {body.amount_received} differs from payable {p.amount}; reconcile manually")
    p.status, p.confirmed_by = "confirmed", c.user.id
    db.add(T.PaymentTransaction(payment_id=p.id, kind="confirmed_manual", amount=body.amount_received, currency=p.currency,
                                external_event_id=f"manual:{body.bank_reference}", raw={"by": str(c.user.id)}))
    req = db.get(T.ProcurementRequest, p.request_id)
    rule = select_rule(commission_rules(db), plan_code(db, req.organization_id), None, Decimal(p.breakdown["rows"][0]["amount"]))
    if rule:
        fee = compute_commission(rule, Money(p.breakdown["rows"][0]["amount"], p.currency))
        db.add(T.PlatformCommission(organization_id=p.organization_id, payment_id=p.id, rule_id=uuid.UUID(rule.id), amount=fee.amount, currency=fee.currency))
    advance(db, req, "payment_confirmed", "payment_provider", c.user.id, {"payment_id": pid, "bank_reference": body.bank_reference},
            idempotency_key=f"payment-confirm:{pid}")
    audit(db, "payment.confirmed", "payment", p.id, p.organization_id, c.user.id, "admin")
    db.commit()
    return {"status": "confirmed"}


@router.post("/webhooks/payments/{provider}")
async def payment_webhook(provider: str, request: Request, x_signature: str = Header(default=""), db: Session = Depends(get_db)):
    secret = os.getenv(f"PAYMENT_WEBHOOK_SECRET_{provider.upper()}")
    if not secret:
        raise HTTPException(404, "Unknown provider")
    raw = await request.body()
    if not HmacWebhookProvider(secret).verify_webhook(raw, x_signature):
        raise HTTPException(401, "Invalid signature")
    evt = json.loads(raw)
    if db.scalar(select(T.PaymentTransaction).where(T.PaymentTransaction.external_event_id == evt["id"])):
        return {"status": "duplicate"}
    p = db.scalar(select(T.Payment).where(T.Payment.provider_ref == evt["payment_ref"], T.Payment.provider == provider))
    if not p:
        raise HTTPException(404, "Unknown payment")
    amount = Decimal(str(evt["amount"]))
    db.add(T.PaymentTransaction(payment_id=p.id, kind=evt["type"], amount=amount, currency=evt["currency"], external_event_id=evt["id"], raw=evt))
    if evt["type"] == "payment.succeeded" and amount == p.amount and evt["currency"] == p.currency and p.status != "confirmed":
        p.status = "confirmed"
        advance(db, db.get(T.ProcurementRequest, p.request_id), "payment_confirmed", "payment_provider", None, evt, idempotency_key=f"payment-confirm:{p.id}")
    elif evt["type"] == "payment.failed":
        p.status = "failed"
    db.commit()
    return {"status": "ok"}


# ---------------- logistics ----------------
class LogisticsQuoteIn(BaseModel):
    option: str = Field(pattern="^(supplier|procura_network)$")
    partner_id: str | None = None
    mode: str = Field(pattern="^(air|sea|road|rail|multimodal|courier)$")
    transit_days: int | None = Field(default=None, ge=0)
    components: list[dict] = Field(default_factory=list, description="[{component, amount, currency, status: confirmed|estimated}]")
    insurance_confirmed: bool = False
    customs_included_confirmed: bool = False


@router.post("/procurements/{rid}/logistics-quotes")
def add_logistics_quote(rid: str, body: LogisticsQuoteIn, c: Ctx = Depends(buyer), db: Session = Depends(get_db)):
    req = owned(db, T.ProcurementRequest, rid, c.org_id)
    for comp in body.components:
        if comp.get("status") not in ("confirmed", "estimated") or not str(comp.get("currency", "")).isalpha():
            raise HTTPException(422, "Each component needs status confirmed|estimated and a currency")
        Decimal(str(comp["amount"]))
    lq = T.LogisticsQuote(organization_id=c.org_id, request_id=req.id, option=body.option,
                          partner_id=uuid.UUID(body.partner_id) if body.partner_id else None, mode=body.mode, transit_days=body.transit_days,
                          components=body.components, insurance_confirmed=body.insurance_confirmed, customs_included_confirmed=body.customs_included_confirmed)
    db.add(lq)
    db.commit()
    return {"logistics_quote_id": str(lq.id)}


@router.get("/procurements/{rid}/logistics-quotes")
def list_logistics(rid: str, c: Ctx = Depends(buyer), db: Session = Depends(get_db)):
    req = owned(db, T.ProcurementRequest, rid, c.org_id)
    rows = db.scalars(select(T.LogisticsQuote).where(T.LogisticsQuote.request_id == req.id)).all()
    out = []
    for r in rows:
        totals: dict[str, Decimal] = {}
        for comp in r.components:
            totals[comp["currency"]] = totals.get(comp["currency"], Decimal(0)) + Decimal(str(comp["amount"]))
        partner = db.get(T.LogisticsPartner, r.partner_id) if r.partner_id else None
        out.append({"id": str(r.id), "option": r.option, "partner": partner.name if partner else None, "mode": r.mode, "transit_days": r.transit_days,
                    "components": r.components, "totals_by_currency": {k: str(v) for k, v in totals.items()},
                    "has_estimates": any(x["status"] == "estimated" for x in r.components),
                    "insurance": "confirmed by provider" if r.insurance_confirmed else "NOT confirmed",
                    "customs": "included (confirmed)" if r.customs_included_confirmed else "not included / not confirmed", "selected": r.selected})
    return out


@router.post("/logistics-quotes/{lid}/select")
def select_logistics(lid: str, c: Ctx = Depends(buyer_approver), db: Session = Depends(get_db)):
    lq = owned(db, T.LogisticsQuote, lid, c.org_id)
    for other in db.scalars(select(T.LogisticsQuote).where(T.LogisticsQuote.request_id == lq.request_id)).all():
        other.selected = other.id == lq.id
    sh = db.scalar(select(T.Shipment).where(T.Shipment.request_id == lq.request_id))
    if not sh:
        sh = T.Shipment(organization_id=c.org_id, request_id=lq.request_id, logistics_quote_id=lq.id)
        db.add(sh)
    else:
        sh.logistics_quote_id = lq.id
    db.commit()
    return {"shipment_id": str(sh.id)}


class ShipmentEventIn(BaseModel):
    status: str
    location: str | None = None
    note: str = ""
    carrier: str | None = None
    tracking_number: str | None = None


SHIPMENT_TO_ORDER = {"pickup_confirmed": "ready_for_shipment", "export_departed": "in_transit", "in_transit": "in_transit",
                     "customs_processing": "customs_processing", "out_for_delivery": "out_for_delivery", "delivered": "delivered"}
ORDER_PATH = ["payment_confirmed", "production", "ready_for_shipment", "in_transit", "customs_processing", "out_for_delivery", "delivered"]


@router.post("/admin/shipments/{sid}/events")
def shipment_event(sid: str, body: ShipmentEventIn, c: Ctx = Depends(require_perm("shipments.update")), db: Session = Depends(get_db)):
    """Updates by authorised logistics partners/admins (or carrier API adapters)."""
    sh = db.get(T.Shipment, uuid.UUID(sid))
    if not sh:
        raise HTTPException(404, "Not found")
    if not can_shipment_transition(sh.status, body.status):
        raise HTTPException(409, f"Shipment cannot go from {sh.status} to {body.status}")
    req = db.get(T.ProcurementRequest, sh.request_id)
    if req.status not in ORDER_PATH and req.status != "disputed":
        raise HTTPException(409, "Order is not paid yet")
    sh.status = body.status
    sh.carrier = body.carrier or sh.carrier
    sh.tracking_number = body.tracking_number or sh.tracking_number
    db.add(T.ShipmentEvent(shipment_id=sh.id, status=body.status, location=body.location, note=body.note, source="logistics_partner"))
    target = SHIPMENT_TO_ORDER.get(body.status)
    if target and req.status in ORDER_PATH and ORDER_PATH.index(target) > ORDER_PATH.index(req.status):
        idx = ORDER_PATH.index(req.status)
        for step in ORDER_PATH[idx + 1: ORDER_PATH.index(target) + 1]:
            if step == "customs_processing" and target != "customs_processing":
                continue
            if step == "production" and req.status != "payment_confirmed":
                continue
            try:
                advance(db, req, step, "logistics_partner", c.user.id)
            except ServiceError:
                pass  # skip optional intermediate states
    db.commit()
    return {"shipment_status": sh.status, "order_status": req.status}


@router.get("/procurements/{rid}/shipment")
def get_shipment(rid: str, c: Ctx = Depends(buyer), db: Session = Depends(get_db)):
    req = owned(db, T.ProcurementRequest, rid, c.org_id)
    sh = db.scalar(select(T.Shipment).where(T.Shipment.request_id == req.id))
    if not sh:
        return None
    evs = db.scalars(select(T.ShipmentEvent).where(T.ShipmentEvent.shipment_id == sh.id).order_by(T.ShipmentEvent.occurred_at)).all()
    return {"id": str(sh.id), "status": sh.status, "carrier": sh.carrier, "tracking_number": sh.tracking_number,
            "events": [{"status": e.status, "location": e.location, "note": e.note, "at": e.occurred_at.isoformat()} for e in evs]}


class DeliveryIn(BaseModel):
    accepted: bool
    quantity_received: int | None = Field(default=None, ge=0)
    note: str = ""


@router.post("/procurements/{rid}/delivery-confirmation")
def confirm_delivery(rid: str, body: DeliveryIn, c: Ctx = Depends(buyer_approver), db: Session = Depends(get_db)):
    req = owned(db, T.ProcurementRequest, rid, c.org_id)
    sh = db.scalar(select(T.Shipment).where(T.Shipment.request_id == req.id))
    if not sh or req.status not in ("delivered", "inspection"):
        raise HTTPException(409, "Order is not delivered yet")
    db.add(T.DeliveryConfirmation(shipment_id=sh.id, confirmed_by=c.user.id, accepted=body.accepted, quantity_received=body.quantity_received, note=body.note))
    if body.accepted:
        advance(db, req, "completed", "buyer", c.user.id, body.model_dump())
        for pc in db.scalars(select(T.PlatformCommission).join(T.Payment).where(T.Payment.request_id == req.id)).all():
            pc.recognized = True  # revenue recognised only after acceptance of a confirmed-paid order
    else:
        db.add(T.Dispute(organization_id=c.org_id, request_id=req.id, kind="quality", description=body.note or "Delivery not accepted"))
        advance(db, req, "disputed", "buyer", c.user.id, body.model_dump())
    db.commit()
    return {"status": req.status}


class DisputeIn(BaseModel):
    kind: str = Field(pattern="^(quality|damaged|missing|refund)$")
    description: str = Field(min_length=5)


@router.post("/procurements/{rid}/disputes")
def open_dispute(rid: str, body: DisputeIn, c: Ctx = Depends(buyer), db: Session = Depends(get_db)):
    req = owned(db, T.ProcurementRequest, rid, c.org_id)
    db.add(T.Dispute(organization_id=c.org_id, request_id=req.id, kind=body.kind, description=body.description))
    try:
        advance(db, req, "disputed", "buyer", c.user.id, body.model_dump())
    except ServiceError as e:
        _err(e)
    db.commit()
    return {"status": req.status}
