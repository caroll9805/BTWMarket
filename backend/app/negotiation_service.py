"""Negotiation orchestration shared by the API and the background worker.

Flow per supplier conversation:
  inbound reply → classify (quote / question / declined / out-of-office / alternative)
    → answer supplier questions from the brief, escalate the rest to the buyer
    → otherwise plan the next negotiation move (multi-issue, permission-checked)
    → send automatically if autopilot is on and the agent mode allows it, else leave a draft for one-click approval
  silence → polite follow-ups (max N), then "no response"
  rounds exhausted → best-and-final request → recommendation to the buyer (never acceptance)
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from .agents.negotiation import Playbook, QuoteSnapshot, answer_message, followup_message, plan_next_move
from .agents.replies import answer_questions, classify, detect_language, split_questions
from .domain.permissions import check_action
from .domain.specs import ProcurementBrief as BriefDC
from .integrations.base import IntegrationUnavailable
from .integrations.messaging import EmailChannel
from .models import tables as T
from .services import _jsonable, advance, latest_brief, log_agent, policy_for

COUNTRY_LANG = {"CN": "zh", "HK": "zh", "TW": "zh", "TR": "tr", "RU": "ru", "UZ": "ru", "KZ": "ru", "KG": "ru", "BY": "ru", "UA": "ru"}


def now():
    return datetime.now(timezone.utc)


def _aware(dt):
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def supplier_language(s: T.Supplier) -> str:
    return COUNTRY_LANG.get((s.country or "").upper(), "en")


def _messages(db, conv, direction=None):
    q = select(T.CommunicationMessage).where(T.CommunicationMessage.conversation_id == conv.id)
    if direction:
        q = q.where(T.CommunicationMessage.direction == direction)
    return db.scalars(q.order_by(T.CommunicationMessage.created_at)).all()


def current_quote(db, conv) -> T.Quotation | None:
    return db.scalar(select(T.Quotation).where(T.Quotation.conversation_id == conv.id, T.Quotation.status.in_(["received", "selected"]))
                     .order_by(T.Quotation.version.desc()))


def snapshot(db, conv, q: T.Quotation) -> QuoteSnapshot:
    missing = []
    if q.source_message_id:
        m = db.get(T.CommunicationMessage, q.source_message_id)
        missing = (m.extracted or {}).get("missing", []) if m else []
    lead = (q.production_lead_days or 0) + (q.shipping_days or 0) if q.production_lead_days is not None else None
    return QuoteSnapshot(str(q.id), str(q.supplier_id), Decimal(q.unit_price) if q.unit_price is not None else None, q.currency or "",
                         missing, conv.negotiation_round, q.moq, Decimal(q.deposit_percent) if q.deposit_percent is not None else None,
                         lead, q.incoterm)


def playbook_for(req: T.ProcurementRequest, brief: BriefDC) -> Playbook:
    days = None
    if brief.required_arrival:
        days = (date.fromisoformat(brief.required_arrival) - date.today()).days
    dest = f"{brief.destination_city or ''}, {'Uzbekistan' if brief.destination_country == 'UZ' else brief.destination_country}".strip(", ")
    return Playbook.from_policy(req.agent_policy or {}, dest, days)


def autopilot_on(req: T.ProcurementRequest, conv: T.SupplierConversation) -> bool:
    return bool(conv.autopilot or (req.agent_policy or {}).get("autopilot"))


def open_question(db, req, conv, kind, text, source_message_id=None):
    exists = db.scalar(select(T.BuyerQuestion).where(T.BuyerQuestion.conversation_id == (conv.id if conv else None),
                                                     T.BuyerQuestion.kind == kind, T.BuyerQuestion.text == text, T.BuyerQuestion.status == "open"))
    if exists:
        return exists
    q = T.BuyerQuestion(organization_id=req.organization_id, request_id=req.id, conversation_id=conv.id if conv else None,
                        kind=kind, text=text, source_message_id=source_message_id)
    db.add(q)
    db.add(T.Notification(organization_id=req.organization_id, kind=f"question:{kind}", text=text[:500]))
    return q


def deliver(db, conv, msg: T.CommunicationMessage) -> tuple[bool, str | None]:
    """Send an outbound message (in-platform for BTWMarket sellers, otherwise email). Never reports success on failure."""
    if conv.channel == "platform":
        msg.status, msg.channel = "sent", "platform"
        conv.last_outbound_at = now()
        conv.status = "awaiting_supplier"
        return True, None
    contact = db.scalar(select(T.SupplierContact).where(T.SupplierContact.supplier_id == conv.supplier_id, T.SupplierContact.channel == "email",
                                                        T.SupplierContact.opted_out.is_(False)))
    last_in = db.scalar(select(T.CommunicationMessage).where(T.CommunicationMessage.conversation_id == conv.id, T.CommunicationMessage.direction == "inbound")
                        .order_by(T.CommunicationMessage.created_at.desc()))
    try:
        if not contact:
            raise IntegrationUnavailable("No email contact on file for this supplier")
        msg.external_id = EmailChannel().send(contact.value, msg.subject, msg.body, conv.thread_ref, last_in.external_id if last_in else None)
        msg.status = "sent"
        conv.last_outbound_at = now()
        conv.status = "awaiting_supplier"
        return True, None
    except Exception as e:  # noqa: BLE001 — any failure is reported, never hidden
        msg.status = "failed"
        msg.flags = {**(msg.flags or {}), "error": f"{type(e).__name__}: {e}"}
        return False, str(e)


def _new_outbound(db, conv, body, sent_by="agent", kind="negotiation"):
    msg = T.CommunicationMessage(organization_id=conv.organization_id, conversation_id=conv.id, direction="outbound",
                                 subject=f"Re: [{conv.thread_ref}]", body=body, status="draft", sent_by=sent_by, flags={"kind": kind})
    db.add(msg)
    db.flush()
    return msg


def run_step(db: Session, conv: T.SupplierConversation, send: bool = False) -> dict:
    """Decide and prepare (and optionally send) the next message in a supplier conversation."""
    req = db.get(T.ProcurementRequest, conv.request_id)
    if req.paused:
        return {"action": "paused", "allowed": False, "reason": "Procurement is paused by the buyer"}
    if conv.status in ("declined", "closed"):
        return {"action": "none", "allowed": False, "reason": f"Conversation is {conv.status}"}
    brief = BriefDC.from_dict(latest_brief(db, req).data)
    policy = policy_for(req)
    s = db.get(T.Supplier, conv.supplier_id)
    sent_count = len(_messages(db, conv, "outbound"))
    lang = conv.language or supplier_language(s)

    # 1. Unanswered supplier questions take priority
    inbound = _messages(db, conv, "inbound")
    last_in = inbound[-1] if inbound else None
    if last_in and not (last_in.flags or {}).get("questions_handled"):
        questions = split_questions(last_in.body)
        flags = dict(last_in.flags or {})
        flags["questions_handled"] = True
        last_in.flags = flags
        if questions:
            answers, escalate = answer_questions(questions, brief)
            for q in escalate:
                open_question(db, req, conv, "supplier_question", f"{s.name}: {q}", last_in.id)
            if answers:
                d = check_action(policy, "send_clarification", {"messages_sent": sent_count})
                log_agent(db, req.organization_id, req.id, "supplier_communication", "answer_supplier_questions", d.allowed, d.reason,
                          {"questions": questions}, {"answers": answers, "escalated": escalate})
                msg = _new_outbound(db, conv, answer_message(lang, s.name, answers), kind="answer")
                return _finish(db, req, conv, msg, d.allowed, send, {"action": "answer_questions", "allowed": d.allowed, "reason": d.reason,
                                                                    "escalated": escalate, "message": msg.body})
            if escalate:
                conv.status = "awaiting_buyer"
                return {"action": "escalated", "allowed": True, "reason": "Supplier asked something only you can answer", "escalated": escalate}

    # 2. Negotiate on the current quotation
    q = current_quote(db, conv)
    if not q:
        return {"action": "wait", "allowed": True, "reason": "No quotation from this supplier yet"}
    others = [snapshot(db, c, oq) for c in db.scalars(select(T.SupplierConversation).where(
        T.SupplierConversation.request_id == req.id, T.SupplierConversation.id != conv.id)).all()
        if (oq := current_quote(db, c)) is not None and oq.unit_price is not None]
    move = plan_next_move(snapshot(db, conv, q), others, policy, brief.quantity, sent_count, playbook_for(req, brief), lang, s.name, conv.bafo_requested)
    db.add(T.NegotiationEvent(organization_id=req.organization_id, conversation_id=conv.id, action=move["action"], allowed=move["allowed"],
                              reason=move["reason"], payload=_jsonable(move)))
    log_agent(db, req.organization_id, req.id, "negotiation", move["action"], move["allowed"], move["reason"], {"quotation_id": str(q.id)}, move)
    if move["action"] == "recommend_to_buyer":
        conv.status = "recommended"
        open_question(db, req, conv, "recommendation",
                      f"{s.name}: {q.unit_price} {q.currency}/unit, MOQ {q.moq or '?'}, {q.incoterm or '?'}, deposit {q.deposit_percent or '?'}% — {move['reason']}.")
        return move
    if not move.get("message"):
        return move
    msg = _new_outbound(db, conv, move["message"])
    if move["action"] == "request_bafo":
        conv.bafo_requested = True
    move = dict(move)
    return _finish(db, req, conv, msg, move["allowed"], send, move, counts_round=move["action"] in ("counter_offer", "request_discount", "request_bafo"))


def _finish(db, req, conv, msg, allowed, send, out, counts_round=False):
    out["message_id"] = str(msg.id)
    if not allowed:
        msg.status = "awaiting_approval"
        conv.status = "draft_ready"
        out["sent"] = False
        return out
    if send or autopilot_on(req, conv):
        ok, err = deliver(db, conv, msg)
        out["sent"], out["error"] = ok, err
        if ok and counts_round:
            conv.negotiation_round += 1
        if ok and req.status in ("quotations_received",) and counts_round:
            advance(db, req, "negotiation", "agent")
    else:
        conv.status = "draft_ready"
        out["sent"] = False
    return out


def on_inbound(db: Session, conv: T.SupplierConversation, msg: T.CommunicationMessage, ex: dict) -> dict:
    """React to a new supplier message (called after extraction)."""
    req = db.get(T.ProcurementRequest, conv.request_id)
    s = db.get(T.Supplier, conv.supplier_id)
    conv.last_inbound_at = now()
    conv.followups_sent = 0
    lang = detect_language(msg.body)
    if lang != "en" or not conv.language:
        conv.language = lang
    kinds = classify(msg.body, ex["fields"].get("unit_price") is not None)
    msg.flags = {**(msg.flags or {}), "kinds": kinds}
    if "declined" in kinds and "quotation" not in kinds:
        conv.status = "declined"
        return {"kinds": kinds}
    if "out_of_office" in kinds and "quotation" not in kinds:
        conv.status = "awaiting_supplier"
        msg.flags = {**msg.flags, "questions_handled": True}
        return {"kinds": kinds}
    if "alternative_offered" in kinds:
        open_question(db, req, conv, "alternative_offered", f"{s.name} offers an alternative product: {msg.body[:400]}", msg.id)
    conv.status = "awaiting_buyer" if "alternative_offered" in kinds else "replied"
    step = run_step(db, conv, send=False) if autopilot_on(req, conv) else {"action": "manual"}
    return {"kinds": kinds, "step": step}


def send_followups(db: Session, now_dt: datetime | None = None) -> int:
    """Polite reminders for silent suppliers (worker task)."""
    now_dt = now_dt or now()
    sent = 0
    for conv in db.scalars(select(T.SupplierConversation).where(T.SupplierConversation.status == "awaiting_supplier")).all():
        req = db.get(T.ProcurementRequest, conv.request_id)
        if req.paused or req.status in ("cancelled", "completed", "awaiting_buyer_selection", "contract_preparation"):
            continue
        p = req.agent_policy or {}
        wait = timedelta(hours=int(p.get("followup_after_hours", 48)))
        max_f = int(p.get("max_followups", 2))
        last = _aware(conv.last_outbound_at)
        if not last or now_dt - last < wait:
            continue
        if conv.followups_sent >= max_f:
            conv.status = "no_response"
            continue
        policy = policy_for(req)
        d = check_action(policy, "send_clarification", {"messages_sent": len(_messages(db, conv, "outbound"))})
        log_agent(db, req.organization_id, req.id, "supplier_communication", "follow_up", d.allowed, d.reason)
        if not d.allowed:
            continue
        s = db.get(T.Supplier, conv.supplier_id)
        msg = _new_outbound(db, conv, followup_message(conv.language or supplier_language(s), s.name, conv.thread_ref), kind="followup")
        ok, _ = deliver(db, conv, msg)
        if ok:
            conv.followups_sent += 1
            sent += 1
    return sent


def conversation_summary(db: Session, conv: T.SupplierConversation) -> dict:
    s = db.get(T.Supplier, conv.supplier_id)
    quotes = db.scalars(select(T.Quotation).where(T.Quotation.conversation_id == conv.id).order_by(T.Quotation.version)).all()
    priced = [q for q in quotes if q.unit_price is not None]
    first, cur = (priced[0], priced[-1]) if priced else (None, None)
    savings = None
    if first and cur and first.currency == cur.currency and first.unit_price:
        savings = str(((Decimal(first.unit_price) - Decimal(cur.unit_price)) / Decimal(first.unit_price) * 100).quantize(Decimal("0.1")))
    msgs = _messages(db, conv)
    draft = next((m for m in reversed(msgs) if m.direction == "outbound" and m.status in ("draft", "awaiting_approval")), None)
    open_q = db.scalars(select(T.BuyerQuestion).where(T.BuyerQuestion.conversation_id == conv.id, T.BuyerQuestion.status == "open")).all()
    return {
        "id": str(conv.id), "supplier_id": str(s.id), "supplier": s.name, "country": s.country, "status": conv.status,
        "language": conv.language, "round": conv.negotiation_round, "channel": conv.channel, "autopilot": conv.autopilot, "followups_sent": conv.followups_sent,
        "price_history": [{"version": q.version, "unit_price": str(q.unit_price), "currency": q.currency,
                           "at": q.created_at.isoformat() if q.created_at else None} for q in priced],
        "first_price": str(first.unit_price) if first else None, "current_price": str(cur.unit_price) if cur else None,
        "currency": cur.currency if cur else None, "savings_percent": savings,
        "draft": {"id": str(draft.id), "body": draft.body, "status": draft.status} if draft else None,
        "open_questions": len(open_q), "messages": len(msgs),
        "last_message": msgs[-1].body[:200] if msgs else None,
    }
