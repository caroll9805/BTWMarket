"""Procurement chat, briefs, agent policy, discovery, RFQs, supplier conversations, quotations, comparison."""
from __future__ import annotations

import secrets
import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..agents.llm import get_provider
from ..agents.response_extraction import extract_quotation
from ..agents.rfq import generate_rfq
from ..agents.understanding import understand
from ..core import get_db
from ..domain.incoterms import INCOTERMS, explain
from ..domain.landed_cost import CostComponent, CostStatus
from ..domain.specs import ProcurementBrief as BriefDC
from ..integrations.base import IntegrationUnavailable
from ..integrations.messaging import EmailChannel
from ..integrations.search import build_queries, classify_hit_type, dedupe_hits, get_search_provider
from ..models import tables as T
from ..marketplace_service import match_and_invite, negotiate_request
from ..negotiation_service import conversation_summary, deliver, on_inbound, run_step, supplier_language
from ..services import (ServiceError, _jsonable, advance, agent_check, audit, build_comparison, enforce_active_request_limit,
                        latest_brief, log_agent, max_agent_mode, record_usage, save_brief, supplier_assessment)
from .deps import Ctx, buyer, buyer_approver, owned

router = APIRouter(prefix="/api/procurements", tags=["procurement"])
conv_router = APIRouter(prefix="/api/conversations", tags=["conversations"])


def _err(e: ServiceError):
    raise HTTPException(e.status, str(e))


def _req_out(db, r: T.ProcurementRequest, full=False):
    out = {"id": str(r.id), "title": r.title, "status": r.status, "language": r.language, "agent_mode": r.agent_mode,
           "paused": r.paused, "target_currency": r.target_currency, "created_at": r.created_at.isoformat() if r.created_at else None,
           "selected_quotation_id": str(r.selected_quotation_id) if r.selected_quotation_id else None}
    if full:
        b = latest_brief(db, r)
        out["brief"] = {"version": b.version, "data": b.data, "extractor": b.extractor, "approved": b.approved_at is not None}
        out["agent_policy"] = r.agent_policy
        out["messages"] = [{"role": m.role, "content": m.content, "meta": m.meta, "at": m.created_at.isoformat() if m.created_at else None}
                           for m in db.scalars(select(T.ChatMessage).where(T.ChatMessage.request_id == r.id).order_by(T.ChatMessage.created_at))]
    return out


# ---------------- chat & briefs ----------------
class NewRequestIn(BaseModel):
    text: str = Field(min_length=3, max_length=8000)
    target_currency: str = Field(default="UZS", pattern="^[A-Z]{3}$")


@router.post("")
def create_request(body: NewRequestIn, c: Ctx = Depends(buyer), db: Session = Depends(get_db)):
    try:
        enforce_active_request_limit(db, c.org_id)
    except ServiceError as e:
        _err(e)
    result = understand(body.text, get_provider())
    brief: BriefDC = result["brief"]
    req = T.ProcurementRequest(organization_id=c.org_id, created_by=c.user.id, title="", original_text=body.text,
                               language=brief.language, target_currency=body.target_currency, agent_mode=min(3, max_agent_mode(db, c.org_id)))
    db.add(req)
    db.flush()
    try:
        save_brief(db, req, brief if brief.quantity > 0 else _placeholder(brief), result["extractor"])
    except ValueError as e:
        raise HTTPException(422, f"Could not build brief: {e}")
    db.add(T.ChatMessage(organization_id=c.org_id, request_id=req.id, role="user", content=body.text))
    reply = _assistant_reply(brief, result["questions"])
    db.add(T.ChatMessage(organization_id=c.org_id, request_id=req.id, role="assistant", content=reply,
                         meta={"questions": result["questions"], "extractor": result["extractor"]}))
    log_agent(db, c.org_id, req.id, "understanding", "extract_requirements", True, result["extractor"], {"text": body.text}, {"questions": result["questions"]})
    record_usage(db, c.org_id, "ai_messages")
    audit(db, "procurement.create", "procurement_request", req.id, c.org_id, c.user.id)
    db.commit()
    return {**_req_out(db, req, full=True), "questions": result["questions"]}


def _placeholder(brief: BriefDC) -> BriefDC:
    brief.quantity = brief.quantity or 1  # quantity unknown → asked in clarification; stored as 1 until answered
    brief.additional_conditions.append("QUANTITY NOT YET CONFIRMED")
    return brief


def _assistant_reply(brief: BriefDC, questions: list[str]) -> str:
    lang = brief.language
    if questions:
        head = {"ru": "Чтобы получить точные предложения, уточните, пожалуйста:", "uz": "Aniq takliflar olish uchun iltimos aniqlashtiring:"}.get(lang, "To get accurate quotations, please clarify:")
        return head + "\n" + "\n".join(f"• {q}" for q in questions)
    return {"ru": "Я подготовил техническое задание. Проверьте и утвердите его, чтобы начать поиск поставщиков.",
            "uz": "Texnik topshiriq tayyor. Yetkazib beruvchilarni qidirishni boshlash uchun uni tekshirib tasdiqlang."}.get(
        lang, "I've prepared the procurement brief. Review and approve it to start supplier sourcing.")


@router.get("")
def list_requests(c: Ctx = Depends(buyer), db: Session = Depends(get_db)):
    rows = db.scalars(select(T.ProcurementRequest).where(T.ProcurementRequest.organization_id == c.org_id).order_by(T.ProcurementRequest.created_at.desc())).all()
    return [_req_out(db, r) for r in rows]


@router.get("/{rid}")
def get_request(rid: str, c: Ctx = Depends(buyer), db: Session = Depends(get_db)):
    return _req_out(db, owned(db, T.ProcurementRequest, rid, c.org_id), full=True)


class ChatIn(BaseModel):
    text: str = Field(min_length=1, max_length=8000)


@router.post("/{rid}/chat")
def chat(rid: str, body: ChatIn, c: Ctx = Depends(buyer), db: Session = Depends(get_db)):
    """Clarification answers: re-run understanding on the full conversation, creating a new brief version."""
    req = owned(db, T.ProcurementRequest, rid, c.org_id)
    if req.status != "draft":
        raise HTTPException(409, "Brief is already approved; edit is only possible in draft")
    db.add(T.ChatMessage(organization_id=c.org_id, request_id=req.id, role="user", content=body.text))
    db.flush()
    convo = "\n".join(m.content for m in db.scalars(
        select(T.ChatMessage).where(T.ChatMessage.request_id == req.id, T.ChatMessage.role == "user").order_by(T.ChatMessage.created_at)).all())
    result = understand(convo, get_provider())
    brief = result["brief"]
    if brief.quantity <= 0:
        brief = _placeholder(brief)
    save_brief(db, req, brief, result["extractor"])
    reply = _assistant_reply(brief, result["questions"])
    db.add(T.ChatMessage(organization_id=c.org_id, request_id=req.id, role="assistant", content=reply, meta={"questions": result["questions"]}))
    record_usage(db, c.org_id, "ai_messages")
    db.commit()
    return {**_req_out(db, req, full=True), "questions": result["questions"]}


@router.put("/{rid}/brief")
def edit_brief(rid: str, body: dict, c: Ctx = Depends(buyer), db: Session = Depends(get_db)):
    req = owned(db, T.ProcurementRequest, rid, c.org_id)
    if req.status != "draft":
        raise HTTPException(409, "Brief can only be edited in draft")
    try:
        brief = BriefDC.from_dict(body)
        for a in brief.attributes:
            a.source = "buyer"
        brief.additional_conditions = [x for x in brief.additional_conditions if x != "QUANTITY NOT YET CONFIRMED"]
        row = save_brief(db, req, brief, "buyer_edit")
    except (TypeError, ValueError) as e:
        raise HTTPException(422, str(e))
    audit(db, "brief.edit", "procurement_brief", row.id, c.org_id, c.user.id)
    db.commit()
    return _req_out(db, req, full=True)


@router.post("/{rid}/approve-brief")
def approve_brief(rid: str, c: Ctx = Depends(buyer_approver), db: Session = Depends(get_db)):
    from ..services import now
    req = owned(db, T.ProcurementRequest, rid, c.org_id)
    b = latest_brief(db, req)
    brief = BriefDC.from_dict(b.data)
    if "QUANTITY NOT YET CONFIRMED" in brief.additional_conditions:
        raise HTTPException(422, "Quantity must be confirmed before approval")
    b.approved_by, b.approved_at = c.user.id, now()
    try:
        advance(db, req, "requirements_approved", "buyer", c.user.id, {"brief_version": b.version})
    except ServiceError as e:
        _err(e)
    db.commit()
    # Instant marketplace: matching sellers quote and negotiate right away (within the agent's permissions).
    out = _run_marketplace(db, req)
    return {**_req_out(db, req, full=True), "marketplace": out}


def _run_marketplace(db, req):
    import logging
    try:
        hint = [req.agent_policy.get("preferred_product_id")] if (req.agent_policy or {}).get("preferred_product_id") else None
        offers = match_and_invite(db, req, hint)
        db.commit()
        trails = negotiate_request(db, req) if offers else {}
        db.commit()
        return {"offers": offers, "negotiations": trails}
    except Exception:  # marketplace problems must never block the buyer's flow
        logging.getLogger(__name__).exception("marketplace run failed")
        db.rollback()
        return {"offers": [], "error": "marketplace temporarily unavailable"}


@router.post("/{rid}/marketplace")
def rerun_marketplace(rid: str, c: Ctx = Depends(buyer), db: Session = Depends(get_db)):
    """Search BTWMarket sellers again and continue in-platform negotiations."""
    req = owned(db, T.ProcurementRequest, rid, c.org_id)
    if req.status == "draft":
        raise HTTPException(409, "Approve the brief first")
    return _run_marketplace(db, req)


class PolicyIn(BaseModel):
    mode: int = Field(ge=1, le=5)
    max_unit_price: Decimal | None = Field(default=None, gt=0)
    target_unit_price: Decimal | None = Field(default=None, gt=0)
    currency: str = Field(default="USD", pattern="^[A-Z]{3}$")
    allowed_payment_terms: list[str] = []
    max_messages_per_supplier: int = Field(default=8, ge=1, le=30)
    require_approval_for_first_contact: bool = True
    # negotiation playbook
    autopilot: bool = False
    max_rounds: int = Field(default=3, ge=1, le=6)
    max_deposit_percent: Decimal | None = Field(default=Decimal("30"), ge=0, le=100)
    acceptable_incoterms: list[str] = []
    preferred_incoterm: str = Field(default="DAP", pattern="^(EXW|FCA|FOB|CFR|CIF|CPT|CIP|DAP|DPU|DDP)$")
    request_samples: bool = False
    request_price_tiers: bool = True
    reveal_target: bool = True
    followup_after_hours: int = Field(default=48, ge=12, le=336)
    max_followups: int = Field(default=2, ge=0, le=5)


@router.put("/{rid}/policy")
def set_policy(rid: str, body: PolicyIn, c: Ctx = Depends(buyer_approver), db: Session = Depends(get_db)):
    req = owned(db, T.ProcurementRequest, rid, c.org_id)
    allowed = max_agent_mode(db, c.org_id)
    if body.mode > allowed:
        raise HTTPException(402, f"Your plan allows agent mode up to {allowed}")
    if body.max_unit_price and body.target_unit_price and body.target_unit_price > body.max_unit_price:
        raise HTTPException(422, "Target price must not be higher than the maximum price")
    req.agent_mode = body.mode
    keep = {k: v for k, v in (req.agent_policy or {}).items() if k in ("preferred_product_id",)}
    req.agent_policy = {**keep, **_jsonable(body.model_dump(exclude={"mode"}))}
    audit(db, "agent_policy.set", "procurement_request", req.id, c.org_id, c.user.id, data=req.agent_policy)
    db.commit()
    return {"agent_mode": req.agent_mode, "agent_policy": req.agent_policy}


@router.post("/{rid}/lifecycle/{action}")
def lifecycle(rid: str, action: str, c: Ctx = Depends(buyer_approver), db: Session = Depends(get_db)):
    if action not in ("pause", "resume", "cancel"):
        raise HTTPException(404, "Unknown action")
    req = owned(db, T.ProcurementRequest, rid, c.org_id)
    if action == "cancel":
        try:
            advance(db, req, "cancelled", "buyer", c.user.id)
        except ServiceError as e:
            _err(e)
    else:
        req.paused = action == "pause"
        audit(db, f"procurement.{action}", "procurement_request", req.id, c.org_id, c.user.id)
    db.commit()
    return _req_out(db, req)


@router.get("/{rid}/activity")
def activity(rid: str, c: Ctx = Depends(buyer), db: Session = Depends(get_db)):
    req = owned(db, T.ProcurementRequest, rid, c.org_id)
    acts = db.scalars(select(T.AgentAction).where(T.AgentAction.request_id == req.id).order_by(T.AgentAction.created_at.desc()).limit(300)).all()
    wf = db.scalar(select(T.WorkflowInstance).where(T.WorkflowInstance.request_id == req.id))
    events = db.scalars(select(T.WorkflowEvent).where(T.WorkflowEvent.workflow_id == wf.id).order_by(T.WorkflowEvent.created_at)).all() if wf else []
    return {"agent_actions": [{"agent": a.agent, "action": a.action, "allowed": a.allowed, "reason": a.reason, "at": a.created_at.isoformat()} for a in acts],
            "timeline": [{"from": e.from_state, "to": e.to_state, "actor": e.actor_type, "at": e.created_at.isoformat()} for e in events]}


# ---------------- discovery & suppliers ----------------
@router.post("/{rid}/discover")
def discover(rid: str, c: Ctx = Depends(buyer), db: Session = Depends(get_db)):
    req = owned(db, T.ProcurementRequest, rid, c.org_id)
    if req.status not in ("requirements_approved", "sourcing"):
        raise HTTPException(409, "Approve the brief first")
    d = agent_check(db, req, "global_research", "search_suppliers")
    if not d.allowed:
        db.commit()
        raise HTTPException(403, d.reason)
    brief = BriefDC.from_dict(latest_brief(db, req).data)
    provider = get_search_provider()
    hits = []
    try:
        for q, lang in build_queries(brief.product):
            hits += provider.search(q, lang)
    except IntegrationUnavailable as e:
        log_agent(db, c.org_id, req.id, "global_research", "search_suppliers", False, str(e))
        if req.status == "requirements_approved":
            advance(db, req, "sourcing", "agent")
        db.commit()
        return {"status": "unavailable", "detail": str(e) + ". You can add suppliers manually.", "candidates": []}
    created = 0
    for domain, group in dedupe_hits(hits).items():
        if not domain:
            continue
        s = db.scalar(select(T.Supplier).where(T.Supplier.primary_domain == domain))
        text = " ".join(h.title + " " + h.snippet for h in group)
        kind = classify_hit_type(domain, text)
        if kind == "marketplace_listing":
            continue  # marketplace listing pages are not companies; require an authorised connector
        if not s:
            s = T.Supplier(name=group[0].title[:300] or domain, primary_domain=domain, website="https://" + domain,
                           supplier_type="manufacturer" if kind == "claims_manufacturer" else "distributor" if kind == "distributor_or_wholesaler" else "unknown")
            db.add(s)
            db.flush()
        for h in group:
            db.add(T.SupplierSource(supplier_id=s.id, url=h.url, provider=provider.name, title=h.title[:500], snippet=h.snippet, hit_type=kind))
        if not db.scalar(select(T.SupplierDiscoveryResult).where(T.SupplierDiscoveryResult.request_id == req.id, T.SupplierDiscoveryResult.supplier_id == s.id)):
            db.add(T.SupplierDiscoveryResult(organization_id=c.org_id, request_id=req.id, supplier_id=s.id, relevance=Decimal(min(len(group), 10)) / 10))
            created += 1
    if req.status == "requirements_approved":
        advance(db, req, "sourcing", "agent")
    log_agent(db, c.org_id, req.id, "global_research", "search_suppliers", True, f"{len(hits)} hits, {created} new candidates")
    db.commit()
    return {"status": "ok", "hits": len(hits), "new_candidates": created}


class SupplierIn(BaseModel):
    name: str = Field(min_length=2, max_length=300)
    website: str | None = None
    email: str | None = Field(default=None, max_length=320)
    country: str | None = Field(default=None, pattern="^[A-Z]{2}$")
    supplier_type: str = Field(default="unknown", pattern="^(manufacturer|authorized_distributor|wholesaler|trading_company|broker|distributor|unknown)$")
    address: str | None = None
    source_url: str = Field(min_length=4, description="Where this supplier information came from")


@router.post("/{rid}/suppliers")
def add_supplier(rid: str, body: SupplierIn, c: Ctx = Depends(buyer), db: Session = Depends(get_db)):
    req = owned(db, T.ProcurementRequest, rid, c.org_id)
    from ..integrations.search import normalize_domain
    domain = normalize_domain(body.website) if body.website else None
    s = db.scalar(select(T.Supplier).where(T.Supplier.primary_domain == domain)) if domain else None
    if not s:
        s = T.Supplier(name=body.name, primary_domain=domain, website=body.website, country=body.country, supplier_type=body.supplier_type, address=body.address)
        db.add(s)
        db.flush()
    db.add(T.SupplierSource(supplier_id=s.id, url=body.source_url, provider="manual", title=body.name))
    if body.email and not db.scalar(select(T.SupplierContact).where(T.SupplierContact.supplier_id == s.id, T.SupplierContact.value == body.email)):
        db.add(T.SupplierContact(supplier_id=s.id, channel="email", value=body.email, source_url=body.source_url))
    if not db.scalar(select(T.SupplierDiscoveryResult).where(T.SupplierDiscoveryResult.request_id == req.id, T.SupplierDiscoveryResult.supplier_id == s.id)):
        db.add(T.SupplierDiscoveryResult(organization_id=c.org_id, request_id=req.id, supplier_id=s.id, relevance=Decimal("0.5"), status="shortlisted"))
    if req.status == "requirements_approved":
        advance(db, req, "sourcing", "buyer", c.user.id)
    db.commit()
    return {"supplier_id": str(s.id)}


@router.get("/{rid}/suppliers")
def list_suppliers(rid: str, c: Ctx = Depends(buyer), db: Session = Depends(get_db)):
    req = owned(db, T.ProcurementRequest, rid, c.org_id)
    out = []
    for d in db.scalars(select(T.SupplierDiscoveryResult).where(T.SupplierDiscoveryResult.request_id == req.id)).all():
        s = db.get(T.Supplier, d.supplier_id)
        conv = db.scalar(select(T.SupplierConversation).where(T.SupplierConversation.request_id == req.id, T.SupplierConversation.supplier_id == s.id))
        out.append({"supplier_id": str(s.id), "name": s.name, "country": s.country, "type": s.supplier_type, "website": s.website,
                    "status": d.status, "relevance": str(d.relevance), "risk": supplier_assessment(db, s),
                    "has_email": bool(db.scalar(select(T.SupplierContact).where(T.SupplierContact.supplier_id == s.id, T.SupplierContact.channel == "email"))),
                    "conversation_id": str(conv.id) if conv else None,
                    "sources": [x.url for x in db.scalars(select(T.SupplierSource).where(T.SupplierSource.supplier_id == s.id)).all()][:5]})
    return out


# ---------------- RFQ ----------------
@router.post("/{rid}/rfq")
def create_rfq(rid: str, c: Ctx = Depends(buyer), db: Session = Depends(get_db)):
    req = owned(db, T.ProcurementRequest, rid, c.org_id)
    if req.status not in ("sourcing", "supplier_contacted", "negotiation", "quotations_received", "awaiting_buyer_selection"):
        raise HTTPException(409, "RFQs are created during sourcing")  # more suppliers can be invited until an offer is selected
    b = latest_brief(db, req)
    ref = "RFQ-" + secrets.token_hex(4).upper()
    lang = "ru" if req.language in ("ru", "uz") else "en"  # suppliers: English/Russian
    rfq = generate_rfq(BriefDC.from_dict(b.data), ref, lang)
    row = T.RFQ(organization_id=c.org_id, request_id=req.id, brief_id=b.id, reference=ref, subject=rfq["subject"], body=rfq["body"], language=lang)
    db.add(row)
    db.commit()
    return {"rfq_id": str(row.id), **rfq}


class SendRfqIn(BaseModel):
    supplier_ids: list[str] = Field(min_length=1, max_length=50)
    subject: str | None = None
    body: str | None = None


@router.post("/{rid}/rfq/{rfq_id}/send")
def send_rfq(rid: str, rfq_id: str, body: SendRfqIn, c: Ctx = Depends(buyer_approver), db: Session = Depends(get_db)):
    """Buyer approves the RFQ text and recipients; the agent then sends (if mode allows)."""
    req = owned(db, T.ProcurementRequest, rid, c.org_id)
    rfq = owned(db, T.RFQ, rfq_id, c.org_id)
    if body.subject:
        rfq.subject = body.subject[:500]
    if body.body:
        rfq.body = body.body
    rfq.approved_by = c.user.id
    channel = EmailChannel()
    results = []
    for sid in body.supplier_ids:
        try:
            s = db.get(T.Supplier, uuid.UUID(sid))
        except ValueError:
            s = None
        if not s or not db.scalar(select(T.SupplierDiscoveryResult).where(T.SupplierDiscoveryResult.request_id == req.id, T.SupplierDiscoveryResult.supplier_id == s.id)):
            results.append({"supplier_id": sid, "status": "skipped", "reason": "Not a candidate for this request"})
            continue
        conv = db.scalar(select(T.SupplierConversation).where(T.SupplierConversation.request_id == req.id, T.SupplierConversation.supplier_id == s.id))
        if conv and conv.channel == "platform":
            results.append({"supplier_id": sid, "status": "sent", "reason": "BTWMarket seller — already negotiating in the platform", "conversation_id": str(conv.id)})
            continue
        if not conv:
            conv = T.SupplierConversation(organization_id=c.org_id, request_id=req.id, supplier_id=s.id, thread_ref=f"{rfq.reference}-{secrets.token_hex(3).upper()}",
                                          language=supplier_language(s), status="new")
            db.add(conv)
            db.flush()
        sent_count = len(db.scalars(select(T.CommunicationMessage).where(T.CommunicationMessage.conversation_id == conv.id, T.CommunicationMessage.direction == "outbound")).all())
        d = agent_check(db, req, "supplier_communication", "send_rfq", {"supplier_id": sid, "first_contact": sent_count == 0, "approved_by_buyer": True, "messages_sent": sent_count})
        contact = db.scalar(select(T.SupplierContact).where(T.SupplierContact.supplier_id == s.id, T.SupplierContact.channel == "email", T.SupplierContact.opted_out.is_(False)))
        rec = T.RFQRecipient(rfq_id=rfq.id, supplier_id=s.id, contact_id=contact.id if contact else None)
        db.add(rec)
        subject = f"{rfq.subject} [{conv.thread_ref}]"
        msg = T.CommunicationMessage(organization_id=c.org_id, conversation_id=conv.id, direction="outbound", subject=subject, body=rfq.body, sent_by="agent")
        db.add(msg)
        if not d.allowed:
            rec.status, rec.error, msg.status = "failed", d.reason, "awaiting_approval"
        elif not contact:
            rec.status, rec.error, msg.status = "failed", "No email contact on file", "draft"
        else:
            try:
                msg.external_id = channel.send(contact.value, subject, rfq.body, conv.thread_ref)
                rec.status, msg.status = "sent", "sent"
                conv.status, conv.last_outbound_at = "awaiting_supplier", datetime.now(timezone.utc)
            except IntegrationUnavailable as e:
                rec.status, rec.error, msg.status = "failed", str(e), "draft"
            except Exception as e:  # SMTP failure — never reported as sent
                rec.status, rec.error, msg.status = "failed", f"{type(e).__name__}: {e}", "failed"
        results.append({"supplier_id": sid, "status": rec.status, "reason": rec.error, "conversation_id": str(conv.id)})
    if any(r["status"] == "sent" for r in results) and req.status == "sourcing":
        advance(db, req, "supplier_contacted", "agent")
    db.commit()
    return {"results": results}


# ---------------- conversations & quotations ----------------
def _conv(db, cid, org_id):
    return owned(db, T.SupplierConversation, cid, org_id)


@conv_router.get("/{cid}")
def get_conversation(cid: str, c: Ctx = Depends(buyer), db: Session = Depends(get_db)):
    conv = _conv(db, cid, c.org_id)
    msgs = db.scalars(select(T.CommunicationMessage).where(T.CommunicationMessage.conversation_id == conv.id).order_by(T.CommunicationMessage.created_at)).all()
    quotes = db.scalars(select(T.Quotation).where(T.Quotation.conversation_id == conv.id).order_by(T.Quotation.version)).all()
    return {"id": str(conv.id), "thread_ref": conv.thread_ref, "supplier": db.get(T.Supplier, conv.supplier_id).name,
            "channel": conv.channel,
            "messages": [{"id": str(m.id), "direction": m.direction, "subject": m.subject, "body": m.body, "status": m.status, "sent_by": m.sent_by,
                          "flags": m.flags, "extracted": m.extracted, "at": m.created_at.isoformat()} for m in msgs],
            "quotations": [{"id": str(q.id), "version": q.version, "status": q.status, "unit_price": str(q.unit_price) if q.unit_price is not None else None,
                            "currency": q.currency, "moq": q.moq, "incoterm": q.incoterm} for q in quotes]}


class InboundIn(BaseModel):
    body: str = Field(min_length=1, max_length=50000)
    subject: str = ""
    external_id: str | None = None


def ingest_inbound(db: Session, conv: T.SupplierConversation, body: str, subject: str = "", external_id: str | None = None, channel="email"):
    """Shared by the API (manual paste) and the IMAP poller."""
    if external_id and db.scalar(select(T.CommunicationMessage).where(T.CommunicationMessage.external_id == external_id)):
        return None  # idempotent
    req = db.get(T.ProcurementRequest, conv.request_id)
    ex = extract_quotation(body, get_provider())
    msg = T.CommunicationMessage(organization_id=conv.organization_id, conversation_id=conv.id, direction="inbound", channel=channel,
                                 external_id=external_id, subject=subject, body=body, status="received",
                                 flags={"injection": ex["injection_flags"], "fraud": ex["fraud_flags"]}, extracted=_jsonable(ex))
    db.add(msg)
    db.flush()
    s = db.get(T.Supplier, conv.supplier_id)
    if ex["fraud_flags"]:
        prof = dict(s.profile or {})
        prof["message_flags"] = list({*prof.get("message_flags", []), *ex["fraud_flags"]})
        s.profile = prof
    f = ex["fields"]
    if f["unit_price"] is not None:
        prev = db.scalar(select(T.Quotation).where(T.Quotation.conversation_id == conv.id).order_by(T.Quotation.version.desc()))
        if prev:
            prev.status = "superseded"
        today = date.today()
        lead = int(f["production_lead_time_days"]) if f["production_lead_time_days"] is not None else None
        ship = int(f["shipping_time_days"]) if f["shipping_time_days"] is not None else None
        q = T.Quotation(organization_id=conv.organization_id, request_id=conv.request_id, supplier_id=conv.supplier_id, conversation_id=conv.id,
                        version=(prev.version + 1) if prev else 1, source_message_id=msg.id, unit_price=f["unit_price"], currency=f["currency"],
                        moq=int(f["moq"]) if f["moq"] is not None else None, incoterm=f["incoterm"], payment_terms=f["payment_terms"],
                        production_lead_days=lead, shipping_days=ship,
                        # "we deliver in 3 days" names one figure: arrival is known when either part is stated
                        estimated_arrival=today + timedelta(days=(lead or 0) + (ship or 0)) if lead is not None or ship is not None else None,
                        valid_until=today + timedelta(days=int(f["validity_days"])) if f["validity_days"] is not None else None,
                        supplier_type_claimed=f["supplier_type"], deposit_percent=f.get("deposit_percent"), entered_by="extracted")
        db.add(q)
        db.flush()
        if f["shipping_cost"] is not None and f["currency"]:
            db.add(T.QuotationCostComponent(quotation_id=q.id, component="international_freight", status="confirmed",
                                            amount=f["shipping_cost"], currency=f["currency"], note="stated by supplier", source_ref=str(msg.id)))
        if s.supplier_type == "unknown" and f["supplier_type"] != "unknown":
            s.supplier_type = f["supplier_type"]  # supplier claim — still requires factory evidence to be "verified_manufacturer"
        if req.status in ("supplier_contacted", "negotiation", "sourcing") and not req.deal_stage:
            advance(db, req, "quotations_received", "agent")
    log_agent(db, conv.organization_id, conv.request_id, "quotation_analysis", "extract_quotation", True, ex["extractor"],
              {"message_id": str(msg.id)}, {"missing": ex["missing"], "injection": ex["injection_flags"], "fraud": ex["fraud_flags"]})
    if req.deal_stage:  # an agent deal: the reply joins the live deal and the orchestrator re-ranks the offers
        from ..agent.events import emit
        from ..marketplace_service import _agent_hook
        emit(db, req, "timeline", item={"id": f"t-{secrets.token_hex(4)}", "supplierId": str(conv.id), "from": "supplier",
                                        "text": body[:2000], "lang": conv.language})
        _agent_hook(db, conv)
        ex["reaction"] = {"agent": True}
        return msg, ex
    ex["reaction"] = on_inbound(db, conv, msg, ex)
    return msg, ex


@conv_router.post("/{cid}/inbound")
def inbound(cid: str, body: InboundIn, c: Ctx = Depends(buyer), db: Session = Depends(get_db)):
    conv = _conv(db, cid, c.org_id)
    r = ingest_inbound(db, conv, body.body, body.subject, body.external_id, channel="manual_paste")
    db.commit()
    if r is None:
        return {"status": "duplicate"}
    return {"message_id": str(r[0].id), "extraction": _jsonable(r[1])}


class CostIn(BaseModel):
    component: CostComponent
    status: CostStatus
    amount: Decimal | None = None
    currency: str | None = Field(default=None, pattern="^[A-Z]{3}$")
    note: str = ""


class ManualQuoteIn(BaseModel):
    unit_price: Decimal = Field(gt=0)
    currency: str = Field(pattern="^[A-Z]{3}$")
    moq: int | None = Field(default=None, ge=1)
    incoterm: str = Field(pattern="^(" + "|".join(INCOTERMS) + ")$")
    payment_terms: str | None = None
    estimated_arrival: date | None = None
    valid_until: date | None = None
    spec_values: dict = {}
    costs: list[CostIn] = []
    evidence_note: str = Field(min_length=3, description="Reference to the written quotation (e.g. email date, PDF)")


@conv_router.post("/{cid}/quotations")
def manual_quote(cid: str, body: ManualQuoteIn, c: Ctx = Depends(buyer), db: Session = Depends(get_db)):
    """Buyer enters/corrects a quotation from a written supplier document. Creates a new version."""
    conv = _conv(db, cid, c.org_id)
    req = db.get(T.ProcurementRequest, conv.request_id)
    prev = db.scalar(select(T.Quotation).where(T.Quotation.conversation_id == conv.id).order_by(T.Quotation.version.desc()))
    if prev:
        prev.status = "superseded"
    q = T.Quotation(organization_id=c.org_id, request_id=conv.request_id, supplier_id=conv.supplier_id, conversation_id=conv.id,
                    version=(prev.version + 1) if prev else 1, unit_price=body.unit_price, currency=body.currency, moq=body.moq,
                    incoterm=body.incoterm, payment_terms=body.payment_terms, estimated_arrival=body.estimated_arrival,
                    valid_until=body.valid_until, spec_values=_jsonable(body.spec_values), entered_by="manual")
    db.add(q)
    db.flush()
    for cst in body.costs:
        db.add(T.QuotationCostComponent(quotation_id=q.id, component=cst.component.value, status=cst.status.value, amount=cst.amount,
                                        currency=cst.currency, note=cst.note or body.evidence_note))
    if req.status in ("supplier_contacted", "negotiation", "sourcing"):
        advance(db, req, "quotations_received", "buyer", c.user.id)
    audit(db, "quotation.manual_entry", "quotation", q.id, c.org_id, c.user.id, data={"evidence": body.evidence_note})
    db.commit()
    return {"quotation_id": str(q.id), "version": q.version}


@conv_router.post("/{cid}/negotiate")
def negotiate(cid: str, send: bool = False, c: Ctx = Depends(buyer), db: Session = Depends(get_db)):
    """Plan the next step with this supplier. send=true sends it now (if the agent mode allows)."""
    conv = _conv(db, cid, c.org_id)
    result = run_step(db, conv, send=send)
    db.commit()
    return {"move": result, "sent": bool(result.get("sent")), "error": result.get("error"), "conversation": conversation_summary(db, conv)}


class SendDraftIn(BaseModel):
    body: str | None = Field(default=None, max_length=20000)


@conv_router.post("/{cid}/messages/{mid}/send")
def send_draft(cid: str, mid: str, body: SendDraftIn, c: Ctx = Depends(buyer_approver), db: Session = Depends(get_db)):
    """The buyer approves (optionally edits) a drafted message; it is sent as the buyer's own action."""
    conv = _conv(db, cid, c.org_id)
    msg = owned(db, T.CommunicationMessage, mid, c.org_id)
    if msg.conversation_id != conv.id or msg.direction != "outbound" or msg.status not in ("draft", "awaiting_approval", "failed"):
        raise HTTPException(409, "This message cannot be sent")
    if body.body:
        msg.body = body.body
    msg.sent_by = "user"
    ok, err = deliver(db, conv, msg)
    if ok and (msg.flags or {}).get("kind") == "negotiation":
        conv.negotiation_round += 1
        req = db.get(T.ProcurementRequest, conv.request_id)
        if req.status == "quotations_received":
            advance(db, req, "negotiation", "buyer", c.user.id)
    audit(db, "message.send_approved", "communication_message", msg.id, c.org_id, c.user.id, data={"sent": ok, "error": err})
    db.commit()
    return {"sent": ok, "error": err, "conversation": conversation_summary(db, conv)}


@conv_router.post("/{cid}/messages/{mid}/discard")
def discard_draft(cid: str, mid: str, c: Ctx = Depends(buyer), db: Session = Depends(get_db)):
    conv = _conv(db, cid, c.org_id)
    msg = owned(db, T.CommunicationMessage, mid, c.org_id)
    if msg.conversation_id != conv.id or msg.status not in ("draft", "awaiting_approval"):
        raise HTTPException(409, "Only drafts can be discarded")
    msg.status = "discarded"
    conv.status = "replied" if conv.last_inbound_at else "awaiting_supplier"
    db.commit()
    return {"ok": True}


class AutopilotIn(BaseModel):
    enabled: bool


@conv_router.put("/{cid}/autopilot")
def set_autopilot(cid: str, body: AutopilotIn, c: Ctx = Depends(buyer_approver), db: Session = Depends(get_db)):
    conv = _conv(db, cid, c.org_id)
    conv.autopilot = body.enabled
    audit(db, "conversation.autopilot", "supplier_conversation", conv.id, c.org_id, c.user.id, data={"enabled": body.enabled})
    db.commit()
    return conversation_summary(db, conv)


@router.get("/{rid}/conversations")
def list_conversations(rid: str, c: Ctx = Depends(buyer), db: Session = Depends(get_db)):
    req = owned(db, T.ProcurementRequest, rid, c.org_id)
    convs = db.scalars(select(T.SupplierConversation).where(T.SupplierConversation.request_id == req.id).order_by(T.SupplierConversation.created_at)).all()
    return [conversation_summary(db, cv) for cv in convs]


@router.post("/{rid}/negotiate-all")
def negotiate_all(rid: str, send: bool = False, c: Ctx = Depends(buyer_approver), db: Session = Depends(get_db)):
    req = owned(db, T.ProcurementRequest, rid, c.org_id)
    out = []
    for cv in db.scalars(select(T.SupplierConversation).where(T.SupplierConversation.request_id == req.id)).all():
        if cv.status in ("declined", "closed", "no_response"):
            continue
        r = run_step(db, cv, send=send)
        out.append({"conversation_id": str(cv.id), "action": r.get("action"), "sent": bool(r.get("sent")), "reason": r.get("reason")})
    db.commit()
    return {"results": out}


@router.post("/{rid}/bafo")
def request_bafo(rid: str, c: Ctx = Depends(buyer_approver), db: Session = Depends(get_db)):
    """Buyer asks every active supplier for a best-and-final offer (buyer's own action)."""
    from ..agents.negotiation import compose
    req = owned(db, T.ProcurementRequest, rid, c.org_id)
    out = []
    for cv in db.scalars(select(T.SupplierConversation).where(T.SupplierConversation.request_id == req.id)).all():
        if cv.status in ("declined", "closed") or cv.bafo_requested:
            continue
        s = db.get(T.Supplier, cv.supplier_id)
        msg = T.CommunicationMessage(organization_id=c.org_id, conversation_id=cv.id, direction="outbound", subject=f"Re: [{cv.thread_ref}]",
                                     body=compose(cv.language or supplier_language(s), s.name, [("bafo", {})]), status="draft", sent_by="user",
                                     flags={"kind": "bafo"})
        db.add(msg)
        db.flush()
        ok, err = deliver(db, cv, msg)
        if ok:
            cv.bafo_requested = True
        out.append({"supplier": s.name, "sent": ok, "error": err})
    audit(db, "negotiation.bafo", "procurement_request", req.id, c.org_id, c.user.id, data={"results": out})
    db.commit()
    return {"results": out}


@router.get("/{rid}/rfq")
def latest_rfq(rid: str, c: Ctx = Depends(buyer), db: Session = Depends(get_db)):
    req = owned(db, T.ProcurementRequest, rid, c.org_id)
    r = db.scalar(select(T.RFQ).where(T.RFQ.request_id == req.id).order_by(T.RFQ.created_at.desc()))
    if not r:
        return None
    recips = db.scalars(select(T.RFQRecipient).where(T.RFQRecipient.rfq_id == r.id)).all()
    return {"rfq_id": str(r.id), "reference": r.reference, "subject": r.subject, "body": r.body, "language": r.language,
            "approved": r.approved_by is not None,
            "recipients": [{"supplier_id": str(x.supplier_id), "status": x.status, "reason": x.error} for x in recips]}


# ---------------- questions for the buyer ----------------
q_router = APIRouter(prefix="/api/questions", tags=["questions"])


@router.get("/{rid}/questions")
def list_questions(rid: str, c: Ctx = Depends(buyer), db: Session = Depends(get_db)):
    req = owned(db, T.ProcurementRequest, rid, c.org_id)
    rows = db.scalars(select(T.BuyerQuestion).where(T.BuyerQuestion.request_id == req.id).order_by(T.BuyerQuestion.created_at.desc())).all()
    return [{"id": str(x.id), "kind": x.kind, "text": x.text, "status": x.status, "answer": x.answer,
             "conversation_id": str(x.conversation_id) if x.conversation_id else None, "at": x.created_at.isoformat() if x.created_at else None}
            for x in rows]


class AnswerIn(BaseModel):
    answer: str = Field(default="", max_length=5000)
    send_to_supplier: bool = True
    dismiss: bool = False


@q_router.post("/{qid}")
def answer_question(qid: str, body: AnswerIn, c: Ctx = Depends(buyer_approver), db: Session = Depends(get_db)):
    from ..agents.negotiation import answer_message
    q = owned(db, T.BuyerQuestion, qid, c.org_id)
    if q.status != "open":
        raise HTTPException(409, "Already handled")
    q.status, q.answer = ("dismissed" if body.dismiss else "answered"), body.answer or None
    result = {"status": q.status, "sent": False}
    if not body.dismiss and body.answer and body.send_to_supplier and q.conversation_id and q.kind in ("supplier_question", "alternative_offered"):
        cv = db.get(T.SupplierConversation, q.conversation_id)
        s = db.get(T.Supplier, cv.supplier_id)
        msg = T.CommunicationMessage(organization_id=c.org_id, conversation_id=cv.id, direction="outbound", subject=f"Re: [{cv.thread_ref}]",
                                     body=answer_message(cv.language or supplier_language(s), s.name, [body.answer]), status="draft",
                                     sent_by="user", flags={"kind": "answer"})
        db.add(msg)
        db.flush()
        result["sent"], result["error"] = deliver(db, cv, msg)
    audit(db, "buyer_question.handled", "buyer_question", q.id, c.org_id, c.user.id, data={"status": q.status})
    db.commit()
    return result


# ---------------- comparison & selection ----------------
@router.get("/{rid}/comparison")
def comparison(rid: str, c: Ctx = Depends(buyer), db: Session = Depends(get_db)):
    req = owned(db, T.ProcurementRequest, rid, c.org_id)
    result = build_comparison(db, req)
    if result["ranking"]["ranked"] and req.status in ("negotiation", "quotations_received"):
        try:  # offers are ready to compare: negotiation → quotations received → awaiting the buyer's choice
            if req.status == "negotiation":
                advance(db, req, "quotations_received", "agent")
            advance(db, req, "awaiting_buyer_selection", "agent")
        except ServiceError:
            pass  # a gated transition stays where it is; the comparison is still returned
    db.commit()
    return result


class SelectIn(BaseModel):
    quotation_id: str


@router.post("/{rid}/select")
def select_offer(rid: str, body: SelectIn, c: Ctx = Depends(buyer_approver), db: Session = Depends(get_db)):
    req = owned(db, T.ProcurementRequest, rid, c.org_id)
    q = owned(db, T.Quotation, body.quotation_id, c.org_id)
    if q.request_id != req.id or q.status != "received":
        raise HTTPException(409, "Quotation is not a current offer for this request")
    if q.valid_until and q.valid_until < date.today():
        raise HTTPException(409, "Quotation has expired; request a refreshed quotation")
    if supplier_assessment(db, db.get(T.Supplier, q.supplier_id))["blocked"]:
        raise HTTPException(409, "Supplier is blocked by risk/compliance screening")
    q.status = "selected"
    req.selected_quotation_id = q.id
    try:
        advance(db, req, "contract_preparation", "buyer", c.user.id, {"quotation_id": str(q.id)})
    except ServiceError as e:
        _err(e)
    db.commit()
    return _req_out(db, req)


@router.get("/meta/incoterms")
def incoterms():
    return [explain(k) for k in INCOTERMS]
