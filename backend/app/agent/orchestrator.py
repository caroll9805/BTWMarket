"""The orchestrator: owns one Deal and moves it from the buyer's first message to a recommendation.

    start_deal ─ intake ─(missing?)─▶ clarifying ◀── buyer answers
                   │ complete
                   ▼
    source ─▶ contacting ── supplier replies (each a background step) ──▶ negotiate_all
                                                                              │ per supplier: agent move ─▶ supplier reply ─▶ …
                                                                              ▼
                                                     analyze ─▶ awaiting_approval ─▶ (buyer taps Approve) ─▶ ordered

Every step is short, runs in the background (runner.py), takes a row lock on the deal, and acts only through
tools.call(). Nothing is ever committed for the buyer without their approval token; every counter-offer is checked
against the hard limits before it is sent.

Planner: deterministic by default. The same tool registry is exposed to a tool-calling model (tools.schemas()), so a
model-driven planner can replace `_plan_*` without touching guardrails.
"""
from __future__ import annotations

import logging
import uuid
import os
import random
import secrets
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..agents.llm import get_provider
from ..agents.understanding import understand
from ..core import engine
from ..domain.seller_agent import SellerRules, opening_offer, seller_message
from ..domain.specs import ProcurementBrief as BriefDC
from ..marketplace_service import _add_quote, _inbound, catalog_of, notify, seller_auto_reply
from ..models import tables as T
from ..agents.negotiation import compose
from ..negotiation_service import _new_outbound, current_quote, deliver
from ..services import ServiceError, advance, latest_brief, log_agent, rate_table, record_usage, save_brief, supplier_assessment
from . import discovery, intake, memory, reliability, runner, scoring, strategy, texts
from .events import emit, set_stage, stage_of
from .geo import locate
from .limits import DealLimits, OfferTerms, counter_allowed, to_limit_currency, violations
from .tools import ToolDenied, approval_token, call, limits_of

log = logging.getLogger("agent.orchestrator")


def _id(x):
    return x if isinstance(x, uuid.UUID) else uuid.UUID(str(x))

NEGOTIATE_TOP = 3


def simulate() -> bool:
    """Demo mode: suppliers' auto-responders answer after a human-like delay instead of instantly."""
    return os.getenv("DEMO_SUPPLIERS", "simulate") == "simulate" and runner.pace() > 0


def reply_window_s() -> float:
    return 12 * runner.pace() if simulate() else float(os.getenv("AGENT_REPLY_WINDOW_HOURS", "4")) * 3600


def _state(req) -> dict:
    return dict((req.agent_policy or {}).get("deal") or {})


def _save_state(req, **kw):
    p = dict(req.agent_policy or {})
    p["deal"] = {**_state(req), **kw}
    req.agent_policy = p


def _lang(req) -> str:
    return texts.lang_of(req.language)


def _say(db, req, key: str, chips=None, spec=None, approve=False, **kw):
    call(db, req, "notify_buyer", f"tell buyer: {key}", text=texts.T(key, _lang(req), **kw), chips=chips, spec=spec, approve=approve)


# ================= entry points (called from the API / Telegram) =================
def start_deal(db: Session, org_id, user_id, text: str, currency: str = "UZS") -> T.ProcurementRequest:
    result = understand(text, get_provider())
    brief: BriefDC = result["brief"]
    req = T.ProcurementRequest(organization_id=org_id, created_by=user_id, title="", original_text=text, language=brief.language,
                               target_currency=currency, agent_mode=4, deal_stage=None,
                               agent_policy={"currency": currency, "require_approval_for_first_contact": False, "max_messages_per_supplier": 6})
    db.add(req)
    db.flush()
    emit(db, req, "message", msg={"id": f"u-{secrets.token_hex(4)}", "role": "user", "text": text})
    db.add(T.ChatMessage(organization_id=org_id, request_id=req.id, role="user", content=text))
    set_stage(db, req, "clarifying")
    record_usage(db, org_id, "ai_messages")
    _intake(db, req, user_id)
    return req


def buyer_message(db: Session, req: T.ProcurementRequest, user_id, text: str):
    emit(db, req, "message", msg={"id": f"u-{secrets.token_hex(4)}", "role": "user", "text": text})
    db.add(T.ChatMessage(organization_id=req.organization_id, request_id=req.id, role="user", content=text))
    record_usage(db, req.organization_id, "ai_messages")
    if req.status == "draft":
        _intake(db, req, user_id)
    else:
        # Mid-deal: limits are changed with set_limits; free text is kept in the transcript and acknowledged.
        _say_status(db, req)


def set_limits(db: Session, req: T.ProcurementRequest, user_id, limits: DealLimits):
    p = dict(req.agent_policy or {})
    p.update({k: v for k, v in limits.as_dict().items()})
    req.agent_policy = p
    log_agent(db, req.organization_id, req.id, "orchestrator", "set_limits", True, "buyer changed limits", {}, limits.as_dict())
    emit(db, req, "limits", limits=limits.as_dict())
    if stage_of(req) in ("offers_ready", "awaiting_approval"):
        runner_after_commit(db, req, "analyze")


def approve(db: Session, req: T.ProcurementRequest, user_id, conversation_id: str) -> dict:
    conv = db.get(T.SupplierConversation, _id(conversation_id))
    if not conv or conv.request_id != req.id:
        raise ServiceError("Offer not found in this deal", 404)
    q = current_quote(db, conv)
    if not q:
        raise ServiceError("This supplier has no current offer", 409)
    if req.status in ("quotations_received", "negotiation"):
        advance(db, req, "awaiting_buyer_selection", "agent")
    token = approval_token(req.id, q.id, user_id)  # issued here, by the buyer's own action
    out = call(db, req, "create_order", "buyer approved this offer", quotation_id=str(q.id), approval_token=token, user_id=str(user_id))
    s = db.get(T.Supplier, conv.supplier_id)
    emit(db, req, "approved", supplierId=str(conv.id))
    emit(db, req, "stage", stage="ordered")
    req.deal_stage = "ordered"
    _say(db, req, "approved", supplier=s.name)
    return out


def pause(db: Session, req: T.ProcurementRequest, paused: bool):
    req.paused = paused
    emit(db, req, "paused", paused=paused)
    log_agent(db, req.organization_id, req.id, "orchestrator", "pause" if paused else "resume", True, "buyer", {}, {})
    call(db, req, "notify_buyer", "pause/resume", text=texts.T("paused" if paused else "resumed", _lang(req)))
    if not paused:
        runner_after_commit(db, req, "resume")


def cancel(db: Session, req: T.ProcurementRequest, user_id):
    advance(db, req, "cancelled", "buyer", user_id)
    set_stage(db, req, "cancelled")
    for conv in _convs(db, req):
        if conv.status not in ("declined", "closed"):
            conv.status = "closed"
    call(db, req, "notify_buyer", "cancelled", text=texts.T("cancelled", _lang(req)))


# ================= background steps =================
STEPS = {}


def step(fn):
    STEPS[fn.__name__] = fn
    return fn


def run_step(name: str, deal_id: str, **kw):
    """Entry point for the runner: one short, locked, committed step."""
    with Session(engine()) as db:
        req = db.get(T.ProcurementRequest, _id(deal_id), with_for_update=True)
        if req is None:
            return
        if req.status in ("cancelled", "refunded", "completed") or (req.paused and name != "resume"):
            log_agent(db, req.organization_id, req.id, "orchestrator", name, False, "deal paused or closed — step skipped", kw, {})
            db.commit()
            return
        try:
            STEPS[name](db, req, **kw)
            db.commit()
        except ToolDenied:
            db.commit()  # the denial is logged; the deal waits for the buyer
        except Exception:
            db.rollback()
            log.exception("step %s failed for deal %s", name, deal_id)
            raise
    for nxt in _pending.pop(str(deal_id), []):
        runner.enqueue(nxt[0], deal_id, nxt[1], **nxt[2])


# Steps scheduled during a step run only after its commit (so the next step sees the data).
_pending: dict[str, list] = {}


def later(req, name: str, delay: float = 0.0, **kw):
    _pending.setdefault(str(req.id), []).append((name, delay, kw))


def runner_after_commit(db: Session, req, name: str, delay: float = 0.0, **kw):
    """From an API handler: commit first, then enqueue."""
    later(req, name, delay, **kw)


def flush_pending(deal_id):
    for nxt in _pending.pop(str(deal_id), []):
        runner.enqueue(nxt[0], deal_id, nxt[1], **nxt[2])


# ---------------- intake ----------------
def _intake(db: Session, req: T.ProcurementRequest, user_id):
    convo = "\n".join(m.content for m in db.scalars(select(T.ChatMessage).where(T.ChatMessage.request_id == req.id, T.ChatMessage.role == "user")
                                                    .order_by(T.ChatMessage.created_at)).all())
    result = understand(convo, get_provider())
    brief: BriefDC = result["brief"]
    prev = db.scalar(select(T.ProcurementBrief).where(T.ProcurementBrief.request_id == req.id).order_by(T.ProcurementBrief.version.desc()))
    if prev and prev.data:  # keep what the buyer already told us when a short answer doesn't repeat it
        old = BriefDC.from_dict(prev.data)
        brief.destination_city = brief.destination_city or old.destination_city
        brief.required_arrival = brief.required_arrival or old.required_arrival
        if brief.quantity <= 1 and old.quantity > 1:
            brief.quantity, brief.quantity_unit = old.quantity, old.quantity_unit
    lang = _lang(req)
    if brief.quantity <= 0:
        brief.quantity = 1
        brief.additional_conditions.append("QUANTITY NOT YET CONFIRMED")
    save_brief(db, req, brief, result["extractor"])
    pl = intake.parse_price_limit(convo, req.target_currency)
    cap = intake.unit_cap(pl, brief.quantity)
    pol = dict(req.agent_policy or {})
    if cap is not None:
        pol.update({"max_unit_price": str(cap), "currency": pl.currency})
    prefs = memory.Preferences.of(db.get(T.Organization, req.organization_id))
    applied = {}
    if prefs.allowed_countries and not pol.get("allowed_countries"):
        applied["allowed_countries"] = prefs.allowed_countries
    if prefs.max_deposit_percent is not None and pol.get("max_deposit_percent") in (None, ""):
        applied["max_deposit_percent"] = str(prefs.max_deposit_percent)
    if applied:
        pol.update(applied)
        log_agent(db, req.organization_id, req.id, "memory", "apply_default_limits", True, "buyer's default limits from Settings", {}, applied)
    req.agent_policy = pol
    missing = intake.missing(brief, cap)
    log_agent(db, req.organization_id, req.id, "intake", "extract_spec", True, result["extractor"], {"text": convo[-2000:]},
              {"brief": brief.to_dict(), "max_unit_price": str(cap) if cap else None, "missing": missing})
    qty = f"{brief.quantity} {texts.unit(brief.quantity_unit, lang)}"
    req.title = f"{qty} {brief.product}"[:300]
    spec = _spec_rows(brief, cap, pol.get("currency", "UZS"), lang)
    if missing:
        question, chips = intake.ask(missing, lang)
        seen = memory.remembered(db, req.organization_id, brief.product) if "product" not in missing else None
        mem_chips = intake.memory_chips(missing, seen, lang)
        if mem_chips:
            chips = (mem_chips + [c for c in chips if c not in mem_chips])[:3]
            log_agent(db, req.organization_id, req.id, "memory", "suggest_answers", True, f"same product as deal {seen['last_deal_id']}",
                      {"product": brief.product}, {"chips": mem_chips})
        head = texts.T("understood_partial", lang, qty=qty, product=brief.product) if "product" not in missing else ""
        call(db, req, "notify_buyer", "ask only for what is missing", text=f"{head} {question}".strip(), chips=chips, spec=spec)
        return
    _say(db, req, "understood", spec=spec, qty=qty, product=brief.product, city=texts.city(brief.destination_city, lang),
         deadline=texts.day(brief.required_arrival, lang), per=texts.per(brief.quantity_unit, lang), max=texts.money(cap, pol.get("currency", "UZS"), lang))
    # The buyer's own request + answers are the approval of the spec and limits (human-gated transition, actor = buyer).
    b = latest_brief(db, req)
    from ..services import now
    b.approved_by, b.approved_at = user_id, now()
    advance(db, req, "requirements_approved", "buyer", user_id, {"brief_version": b.version, "via": "agent_intake"})
    lim = limits_of(db, req)
    extra = ""
    if lim.max_deposit_percent is not None:
        extra += {"uz": f", oldindan toʻlov ≤ {lim.max_deposit_percent}%", "ru": f", предоплата ≤ {lim.max_deposit_percent}%",
                  "en": f", prepayment ≤ {lim.max_deposit_percent}%"}[lang]
    if lim.allowed_countries:
        extra += ", " + "/".join(lim.allowed_countries)
    _say(db, req, "limits", per=texts.per(brief.quantity_unit, lang), max=texts.money(lim.max_unit_price, lim.currency, lang),
         deadline=texts.day(lim.latest_delivery, lang), extra=extra)
    emit(db, req, "limits", limits=lim.as_dict(), quantity=brief.quantity, unit=brief.quantity_unit)
    set_stage(db, req, "sourcing")
    later(req, "source", 0.8 * runner.pace() if simulate() else 0)


def _spec_rows(brief: BriefDC, cap, currency, lang) -> list[list[str]]:
    L = texts.SPEC_LABELS
    rows = [[L["product"][lang], brief.product]]
    for a in brief.attributes:
        if a.key in L:
            rows.append([L[a.key][lang], f"{a.value} kg" if a.key == "weight_kg" else str(a.value)])
    if brief.quantity > 1 or "QUANTITY NOT YET CONFIRMED" not in brief.additional_conditions:
        rows.append([L["quantity"][lang], f"{brief.quantity} {texts.unit(brief.quantity_unit, lang)}"])
    if brief.destination_city:
        rows.append([L["destination"][lang], texts.city(brief.destination_city, lang)])
    if brief.required_arrival:
        rows.append([L["deadline"][lang], texts.day(brief.required_arrival, lang)])
    if cap is not None:
        rows.append([L["max_price"][lang], f"{texts.money(cap, currency, lang)} / {texts.per(brief.quantity_unit, lang)}"])
    return rows


# ---------------- sourcing & outreach ----------------
@step
def source(db: Session, req: T.ProcurementRequest):
    if req.status != "requirements_approved":
        return
    found = call(db, req, "search_suppliers", "shortlist suppliers for the approved spec", limit=8)
    emit(db, req, "search", suppliers=found["screened"], countries=found["countries"])
    brief = BriefDC.from_dict(latest_brief(db, req).data)
    advance(db, req, "sourcing", "agent")
    lang = _lang(req)
    _say(db, req, "searched", screened=found["screened"], countries=found["countries"], matched=len(found["shortlist"]))
    web = discovery.find(db, req, brief, lang)  # manufacturers and dealers beyond BTWMarket; shown, never auto-contacted
    if web["leads"]:
        emit(db, req, "web_leads", leads=web["leads"])
        _say(db, req, "web_found", n=len(web["leads"]))
    if not found["shortlist"]:
        _say(db, req, "none_found")
        return
    set_stage(db, req, "contacting")
    channels = set()
    for i, c in enumerate(found["shortlist"]):
        s = db.get(T.Supplier, _id(c["supplier_id"]))
        conv = T.SupplierConversation(organization_id=req.organization_id, request_id=req.id, supplier_id=s.id, channel="platform",
                                      product_id=_id(c["product_id"]), thread_ref=f"BTW-{secrets.token_hex(4).upper()}",
                                      language=supplier_lang(s, lang), status="contacted")
        db.add(conv)
        db.flush()
        if not db.scalar(select(T.SupplierDiscoveryResult).where(T.SupplierDiscoveryResult.request_id == req.id,
                                                                 T.SupplierDiscoveryResult.supplier_id == conv.supplier_id)):
            db.add(T.SupplierDiscoveryResult(organization_id=req.organization_id, request_id=req.id, supplier_id=conv.supplier_id,
                                             relevance=Decimal(str(c["score"])), status="shortlisted", notes=f"agent match: {c['reason']}"))
        emit(db, req, "contacted", supplier=_supplier_info(db, conv, s))
        their = db.get(T.SellerProduct, conv.product_id) if conv.product_id else None
        try:  # in the supplier's language, naming the product the way their own catalog does
            call(db, req, "send_message", f"RFQ to {s.name} ({c['reason']})", conversation_id=str(conv.id),
                 text=_rfq_text(brief, req, conv.language, product=their.title if their and conv.language != lang else None))
        except ToolDenied:
            continue
        channels.add("BTWMarket")
        if s.organization_id:
            notify(db, s.organization_id, "seller:new_request", f"Yangi so‘rov: {brief.quantity} {brief.quantity_unit} — {brief.product}.", None)
        delay = (1.6 + i * 0.9 + random.random() * 1.6) * runner.pace() if simulate() else 0
        later(req, "supplier_reply", delay, conversation_id=str(conv.id))
        if i == 0:
            emit(db, req, "timeline", item={"id": f"t-{secrets.token_hex(4)}", "supplierId": str(conv.id), "from": "agent",
                                            "text": _rfq_text(brief, req, lang), "lang": lang})  # the buyer reads it in their language
    advance(db, req, "supplier_contacted", "agent")
    _say(db, req, "contacting", n=len(found["shortlist"]), channels=", ".join(sorted(channels)) or "—")
    _save_state(req, contacted=[str(c.id) for c in _convs(db, req)])
    later(req, "collect", reply_window_s())


# Where the supplier's own language isn't on file: Russian across the CIS, English elsewhere, the buyer's language at home.
RU_SPEAKING = {"RU", "KZ", "KG", "TJ", "BY", "AZ", "TM", "AM", "MD"}


def supplier_lang(s: T.Supplier, buyer_lang: str) -> str:
    own = str((s.profile or {}).get("language") or "").lower()
    if own in texts.L:
        return own
    country = (s.country or "UZ").upper()
    if country == "UZ":
        return buyer_lang if buyer_lang in ("uz", "ru") else "uz"
    return "ru" if country in RU_SPEAKING else "en"


def _rfq_text(brief: BriefDC, req, lang: str, product: str | None = None) -> str:
    attrs = ", ".join(f"{a.value}{' ' + a.unit if a.unit and str(a.unit) not in str(a.value) else ' kg' if a.key == 'weight_kg' else ''}"
                      for a in brief.attributes)
    notes = (memory.Preferences.of(req_org(req)).quality_notes or "").strip()
    if notes:  # the buyer's standing quality requirements go into every RFQ
        attrs = f"{attrs}; {notes}" if attrs else notes
    return texts.T("rfq", lang, qty=f"{brief.quantity} {texts.unit(brief.quantity_unit, lang)}", product=product or brief.product,
                   attrs=f" ({attrs})" if attrs else "", city=texts.city(brief.destination_city or "Tashkent", lang), deadline=texts.day(brief.required_arrival, lang))


def req_org(req) -> T.Organization | None:
    from sqlalchemy.orm import object_session
    db = object_session(req)
    return db.get(T.Organization, req.organization_id) if db else None


def reliability_of(db, s: T.Supplier) -> tuple[float, reliability.TrackRecord]:
    """0..5: the profile assessment, moved toward the real track record as orders are delivered."""
    rel = float(supplier_assessment(db, s).get("reliability") or 0)
    profile = rel * 5 if rel <= 1 else rel
    tr = reliability.track_record(db, s.id)
    return reliability.blended(profile, tr), tr


def _supplier_info(db, conv, s: T.Supplier) -> dict:
    city = (s.address or "").split(",")[0].strip() or None
    lat, lon = locate(city, s.country)
    rel, tr = reliability_of(db, s)
    prefs = memory.Preferences.of(db.get(T.Organization, conv.organization_id))
    return {"id": str(conv.id), "name": s.name, "city": city or (s.country or ""), "country": s.country or "", "at": [lat, lon], "channel": conv.channel,
            "lang": conv.language, "reliability": rel, "track": tr.as_dict(), "preferred": str(s.id) in prefs.preferred_suppliers}


def _unit(db, req) -> str:
    return BriefDC.from_dict(latest_brief(db, req).data).quantity_unit


def _convs(db, req):
    return db.scalars(select(T.SupplierConversation).where(T.SupplierConversation.request_id == req.id).order_by(T.SupplierConversation.created_at)).all()


@step
def supplier_reply(db: Session, req: T.ProcurementRequest, conversation_id: str):
    """A registered supplier's auto-responder answers the RFQ from its catalog and price rules."""
    conv = db.get(T.SupplierConversation, _id(conversation_id))
    if not conv or conv.status in ("declined", "closed") or current_quote(db, conv):
        return
    s = db.get(T.Supplier, conv.supplier_id)
    p = db.get(T.SellerProduct, conv.product_id) if conv.product_id else None
    if not p:
        return
    brief = BriefDC.from_dict(latest_brief(db, req).data)
    rules = SellerRules.from_dict(s.seller_rules)
    if not rules.auto_negotiate:
        conv.status = "awaiting_supplier"  # the seller answers in the cabinet / Telegram; seller_respond resumes the deal
        return
    offer = opening_offer(catalog_of(p), rules, brief.quantity)
    lang = _lang(req)
    if not offer["moq_ok"]:
        note = texts.T("decline_moq", lang, moq=f"{offer['moq']} {texts.unit(brief.quantity_unit, lang)}")
        _inbound(db, conv, note, kinds=("declined",))
        conv.status = "declined"
        emit(db, req, "decline", supplierId=str(conv.id), note=note)
    else:
        text = texts.unitize(seller_message(conv.language, {**offer, "decision": "counter"}), conv.language, brief.quantity_unit)
        msg = _inbound(db, conv, text, fields=offer)
        q = _add_quote(db, conv, req, brief, offer, p, msg)
        _emit_offer(db, req, conv, q)
        emit(db, req, "timeline", item={"id": f"t-{secrets.token_hex(4)}", "supplierId": str(conv.id), "from": "supplier", "text": text, "lang": conv.language})
    if req.status == "supplier_contacted" and all(c.status in ("declined", "replied", "recommended", "closed") or current_quote(db, c) for c in _convs(db, req)):
        later(req, "negotiate_all", 0.6 * runner.pace() if simulate() else 0)


def _terms(q: T.Quotation) -> OfferTerms:
    return OfferTerms(Decimal(q.unit_price) if q.unit_price is not None else None, q.currency or "", q.estimated_arrival, q.origin_country,
                      Decimal(q.deposit_percent) if q.deposit_percent is not None else None)


def _emit_offer(db, req, conv, q: T.Quotation, kind: str = "offer"):
    lim = limits_of(db, req)
    rates = rate_table(db)
    shown = to_limit_currency(Decimal(q.unit_price), q.currency, lim, rates) if q.unit_price is not None else None
    v = violations(_terms(q), lim, rates)
    lang = _lang(req)
    days = (q.estimated_arrival - date.today()).days if q.estimated_arrival else None
    if kind == "price":
        emit(db, req, "price", supplierId=str(conv.id), unitPrice=float(shown) if shown is not None else None, original=str(q.unit_price), currency=q.currency,
             outside=texts.violations_text(v, lang) if v else None)
    else:
        emit(db, req, "offer", supplierId=str(conv.id), unitPrice=float(shown) if shown is not None else None, original=str(q.unit_price),
             currency=q.currency, days=days, deposit=float(q.deposit_percent) if q.deposit_percent is not None else None,
             payment=q.payment_terms, quotationId=str(q.id), outside=texts.violations_text(v, lang) if v else None)


@step
def collect(db: Session, req: T.ProcurementRequest):
    """Reply window closed: go on with whoever answered."""
    if req.status == "supplier_contacted":
        negotiate_all(db, req)


# ---------------- negotiation ----------------
@step
def negotiate_all(db: Session, req: T.ProcurementRequest):
    if req.status not in ("supplier_contacted", "quotations_received"):
        return
    quoted = [(c, q) for c in _convs(db, req) if (q := current_quote(db, c)) is not None]
    if not quoted:
        _say(db, req, "no_offers")
        return
    advance(db, req, "quotations_received", "agent")
    lim, rates = limits_of(db, req), rate_table(db)
    # Negotiate with the best few whose non-price terms already fit (price is what we negotiate).
    def ok_but_price(q):
        return all(v == "price_above_max" for v in violations(_terms(q), lim, rates))
    cands = sorted([(c, q) for c, q in quoted if ok_but_price(q) and to_limit_currency(Decimal(q.unit_price), q.currency, lim, rates) is not None],
                   key=lambda cq: to_limit_currency(Decimal(cq[1].unit_price), cq[1].currency, lim, rates))[:NEGOTIATE_TOP]
    set_stage(db, req, "negotiating")
    _say(db, req, "negotiating", offers=len(quoted), n=len(cands))
    _save_state(req, negotiating=[str(c.id) for c, _ in cands])
    if not cands:
        later(req, "analyze")
        return
    for i, (c, _) in enumerate(cands):
        later(req, "negotiate", (0.6 + i * 0.7) * runner.pace() if simulate() else 0, conversation_id=str(c.id))


def _done_negotiating(db, req, conv_id: str):
    left = [x for x in _state(req).get("negotiating", []) if x != conv_id]
    _save_state(req, negotiating=left)
    if not left:
        later(req, "analyze", 0.5 * runner.pace() if simulate() else 0)


def _in_currency(amount: Decimal | None, frm: str, to: str, rates) -> Decimal | None:
    if amount is None:
        return None
    if frm.upper() == to.upper():
        return Decimal(amount)
    try:
        from ..domain.money import Money
        return rates.convert(Money(Decimal(amount), frm), to)[0].amount
    except Exception:  # noqa: BLE001 — no rate: no number, the strategy asks without one
        return None


def situation(db: Session, req: T.ProcurementRequest, conv: T.SupplierConversation, q: T.Quotation, lim: DealLimits, rates) -> strategy.Situation:
    """What the strategy sees for one supplier, all in that supplier's currency."""
    cur = q.currency or lim.currency
    others = []
    for c in _convs(db, req):
        if c.id == conv.id:
            continue
        oq = current_quote(db, c)
        if oq is None or oq.unit_price is None or violations(_terms(oq), lim, rates):
            continue  # only offers the buyer could actually take are used as leverage
        others.append(_in_currency(Decimal(oq.unit_price), oq.currency, cur, rates))
    others = [x for x in others if x is not None]
    st = _state(req)
    last = (st.get("proposed") or {}).get(str(conv.id))
    return strategy.Situation(
        round_no=conv.negotiation_round, price=Decimal(q.unit_price), currency=cur, quantity=BriefDC.from_dict(latest_brief(db, req).data).quantity,
        cap=_in_currency(lim.max_unit_price, lim.currency, cur, rates) if lim.max_unit_price is not None else None,
        best_other=min(others) if others else None,
        seller_deposit=Decimal(q.deposit_percent) if q.deposit_percent is not None else None,
        buyer_max_deposit=lim.max_deposit_percent, last_proposed=Decimal(last) if last else None, bafo_done=bool(conv.bafo_requested))


@step
def negotiate(db: Session, req: T.ProcurementRequest, conversation_id: str):
    """One buyer-agent move: the strategy picks a tactic, the guard checks the number, then it is sent and logged."""
    conv = db.get(T.SupplierConversation, _id(conversation_id))
    if not conv or conversation_id not in _state(req).get("negotiating", []):
        return
    q = current_quote(db, conv)
    if not q or q.unit_price is None or conv.status in ("declined", "closed"):
        _done_negotiating(db, req, conversation_id)
        return
    lim, rates = limits_of(db, req), rate_table(db)
    sit = situation(db, req, conv, q, lim, rates)
    move = strategy.next_move(sit)
    inputs = {"price": str(sit.price), "currency": sit.currency, "cap": str(sit.cap) if sit.cap is not None else None,
              "best_other": str(sit.best_other) if sit.best_other is not None else None, "round": sit.round_no}
    if move is None:
        log_agent(db, req.organization_id, req.id, "negotiation", "stop", True, "negotiation finished with this supplier", inputs, {})
        _done_negotiating(db, req, conversation_id)
        return
    if move.proposed is not None and not counter_allowed(move.proposed, sit.currency, lim, rates):
        log_agent(db, req.organization_id, req.id, "guard", "counter_offer", False, f"{move.proposed} {sit.currency} is outside the buyer's limit",
                  inputs, {"tactic": move.tactic})
        _done_negotiating(db, req, conversation_id)
        return
    s = db.get(T.Supplier, conv.supplier_id)
    body = texts.unitize(compose(conv.language, s.name, move.parts), conv.language, _unit(db, req))
    msg = _new_outbound(db, conv, body)
    out = {"tactic": move.tactic, "action": move.action, "proposed_unit_price": str(move.proposed) if move.proposed is not None else None,
           "deposit_offer": str(move.deposit_offer) if move.deposit_offer is not None else None, "fast_payment": move.fast_payment}
    db.add(T.NegotiationEvent(organization_id=req.organization_id, conversation_id=conv.id, action=move.action, allowed=True,
                              reason=move.reason, payload=out))
    log_agent(db, req.organization_id, req.id, "negotiation", move.tactic, True, move.reason, inputs, out)
    ok, _err = deliver(db, conv, msg)
    if not ok:
        _done_negotiating(db, req, conversation_id)
        return
    conv.negotiation_round += 1
    if move.tactic == "bafo":
        conv.bafo_requested = True
    if move.proposed is not None:
        _save_state(req, proposed={**(_state(req).get("proposed") or {}), str(conv.id): str(move.proposed)})
    if req.status == "quotations_received":
        advance(db, req, "negotiation", "agent")
    emit(db, req, "timeline", item={"id": f"t-{secrets.token_hex(4)}", "supplierId": str(conv.id), "from": "agent", "text": msg.body,
                                    "lang": conv.language, "tactic": move.tactic})
    later(req, "supplier_counter", (1.2 + random.random()) * runner.pace() if simulate() else 0, conversation_id=conversation_id,
          move={**out, "asks": [p[0] for p in move.parts]})


@step
def supplier_counter(db: Session, req: T.ProcurementRequest, conversation_id: str, move: dict):
    conv = db.get(T.SupplierConversation, _id(conversation_id))
    if not conv:
        return
    resp = seller_auto_reply(db, conv, move)
    if resp is None:  # the seller decides by hand
        _done_negotiating(db, req, conversation_id)
        return
    q = current_quote(db, conv)
    m = db.get(T.CommunicationMessage, q.source_message_id) if q and q.source_message_id else None
    if m:
        m.body = texts.unitize(m.body, conv.language, _unit(db, req))
    emit(db, req, "timeline", item={"id": f"t-{secrets.token_hex(4)}", "supplierId": str(conv.id), "from": "supplier", "text": m.body if m else "", "lang": conv.language})
    _emit_offer(db, req, conv, q, kind="price")
    payment_tried = conv.negotiation_round > strategy.TACTICS.index("payment")
    if resp.get("decision") == "final" and not payment_tried and move.get("tactic") != "bafo":
        # "Lowest price" is often only the lowest for slow money: try the faster-payment trade-off once.
        conv.negotiation_round = strategy.TACTICS.index("payment")
        log_agent(db, req.organization_id, req.id, "negotiation", "switch_tactic", True, "supplier said final; trying the payment trade-off",
                  {"price": str(resp.get("unit_price"))}, {})
        later(req, "negotiate", 0.8 * runner.pace() if simulate() else 0, conversation_id=conversation_id)
    elif resp.get("decision") in ("final", "accept"):
        _done_negotiating(db, req, conversation_id)
    else:
        later(req, "negotiate", 0.8 * runner.pace() if simulate() else 0, conversation_id=conversation_id)


# ---------------- analysis & recommendation ----------------
@step
def analyze(db: Session, req: T.ProcurementRequest):
    if req.status not in ("quotations_received", "negotiation", "awaiting_buyer_selection"):
        return
    if req.status == "negotiation":
        advance(db, req, "quotations_received", "agent")
    lim, rates = limits_of(db, req), rate_table(db)
    brief = BriefDC.from_dict(latest_brief(db, req).data)
    rows = []
    for c in _convs(db, req):
        q = current_quote(db, c)
        if not q or q.unit_price is None:
            continue
        price = to_limit_currency(Decimal(q.unit_price), q.currency, lim, rates)
        s = db.get(T.Supplier, c.supplier_id)
        rel = reliability_of(db, s)[0] / 5
        rows.append({"conv": c, "q": q, "s": s, "price": price, "v": violations(_terms(q), lim, rates), "rel": rel})
    prefs = memory.Preferences.of(req_org(req))
    lang = _lang(req)
    if not rows:
        set_stage(db, req, "offers_ready")
        _say(db, req, "no_offers")
        return
    inside = [r for r in rows if not r["v"] and r["price"] is not None]
    if not inside:
        closest = min((r for r in rows if r["price"] is not None), key=lambda r: r["price"], default=rows[0])
        set_stage(db, req, "offers_ready")
        _say(db, req, "nothing_inside", offers=len(rows), supplier=closest["s"].name,
             price=texts.money(closest["price"] or closest["q"].unit_price, lim.currency if closest["price"] is not None else closest["q"].currency, lang))
        log_agent(db, req.organization_id, req.id, "analyst", "recommend", False, "no offer inside the buyer's limits",
                  {}, {"violations": {r["s"].name: r["v"] for r in rows}})
        return
    dest = (brief.destination_country or "UZ").upper()
    by_key = {str(r["conv"].id): r for r in inside}
    ranked = scoring.score([scoring.Offer(
        key=k, price=r["price"], days=(r["q"].estimated_arrival - date.today()).days if r["q"].estimated_arrival else r["q"].production_lead_days,
        margin=(lim.latest_delivery - r["q"].estimated_arrival).days if lim.latest_delivery and r["q"].estimated_arrival else None,
        reliability=r["rel"], local=(r["q"].origin_country or r["s"].country or dest).upper() == dest,
        deposit=float(r["q"].deposit_percent or 0), preferred=str(r["s"].id) in prefs.preferred_suppliers,
        on_platform=r["s"].organization_id is not None)
        for k, r in by_key.items()], scoring.weights_for(brief.additional_conditions))
    best, alts = by_key[ranked[0].offer.key], [by_key[x.offer.key] for x in ranked[1:3]]
    same_best = recommended(db, req) == str(best["conv"].id) and stage_of(req) == "awaiting_approval"  # a late offer that changed nothing
    risks = _risks(best, lim, lang)
    why = texts.why(ranked, {k: r["s"].name for k, r in by_key.items()}, lim.currency, lang)
    reason = f"best overall score {ranked[0].total:.2f} ({ranked[0].parts}); price {best['price']} {lim.currency}"
    log_agent(db, req.organization_id, req.id, "analyst", "recommend", True, reason, {"limits": lim.as_dict()},
              {"best": best["s"].name, "alternatives": [a["s"].name for a in alts],
               "scores": {by_key[x.offer.key]["s"].name: x.total for x in ranked}})
    emit(db, req, "recommendation", rec={"best": str(best["conv"].id), "alternatives": [str(a["conv"].id) for a in alts], "risks": risks,
                                         "reason": why, "scores": {x.offer.key: {"total": x.total, "parts": x.parts} for x in ranked}})
    advance(db, req, "awaiting_buyer_selection", "agent")
    set_stage(db, req, "awaiting_approval")
    saved = (lim.max_unit_price - best["price"]) * brief.quantity if lim.max_unit_price is not None else Decimal(0)
    if same_best:
        return  # the table updates; no second "ready" message (or Telegram ping) for the same recommendation
    _say(db, req, "ready", approve=True, supplier=best["s"].name, price=texts.money(best["price"], lim.currency, lang), per=texts.per(brief.quantity_unit, lang),
         saved=texts.money(max(saved, Decimal(0)), lim.currency, lang), why=why)


def _risks(r: dict, lim: DealLimits, lang: str) -> list[str]:
    q, s = r["q"], r["s"]
    out = []
    if q.deposit_percent is not None and Decimal(q.deposit_percent) > 0:
        out.append(texts.RISK["deposit"][lang].format(p=format(Decimal(q.deposit_percent).normalize(), "f")))
    if (q.origin_country or "UZ") != "UZ":
        out.append(texts.RISK["cross_border"][lang].format(country=q.origin_country))
    if lim.latest_delivery and q.estimated_arrival and (lim.latest_delivery - q.estimated_arrival).days <= 2:
        out.append(texts.RISK["tight"][lang].format(d=(lim.latest_delivery - q.estimated_arrival).days))
    if (s.verification_level or "unverified") == "unverified":
        out.append(texts.RISK["unverified"][lang])
    return out or [texts.RISK["none"][lang]]


# ---------------- resume / status ----------------
@step
def resume(db: Session, req: T.ProcurementRequest):
    st = stage_of(req)
    if st == "sourcing" and req.status == "requirements_approved":
        later(req, "source")
    elif st == "contacting":
        for c in _convs(db, req):
            if c.status not in ("declined", "closed") and not current_quote(db, c):
                later(req, "supplier_reply", 0, conversation_id=str(c.id))
        later(req, "collect", reply_window_s())
    elif st == "negotiating":
        for cid in _state(req).get("negotiating", []):
            later(req, "negotiate", 0, conversation_id=cid)


def _say_status(db, req):
    lang = _lang(req)
    txt = {"uz": "Qabul qildim. Hozirgi bosqich: {s}.", "ru": "Принято. Текущий этап: {s}.", "en": "Noted. Current stage: {s}."}[lang]
    names = {"uz": {"sourcing": "qidiruv", "contacting": "bogʻlanish", "negotiating": "muzokara", "offers_ready": "takliflar tayyor",
                    "awaiting_approval": "tasdiqingiz kutilmoqda", "ordered": "buyurtma", "delivering": "yetkazish", "done": "yakunlandi", "cancelled": "bekor qilindi"},
             "ru": {"sourcing": "поиск", "contacting": "связь с поставщиками", "negotiating": "переговоры", "offers_ready": "предложения готовы",
                    "awaiting_approval": "ждёт вашего решения", "ordered": "заказ", "delivering": "доставка", "done": "завершено", "cancelled": "отменено"},
             "en": {}}[lang]
    st = stage_of(req)
    call(db, req, "notify_buyer", "acknowledge buyer message", text=txt.format(s=names.get(st, st.replace("_", " "))))


def on_seller_update(db: Session, conv: T.SupplierConversation):
    """A seller answered by hand (cabinet / Telegram) on an agent deal: show it and let the orchestrator continue."""
    req = db.get(T.ProcurementRequest, conv.request_id)
    if not req or not req.deal_stage:
        return False
    q = current_quote(db, conv)
    if conv.status == "declined":
        emit(db, req, "decline", supplierId=str(conv.id), note="")
    elif q:
        _emit_offer(db, req, conv, q)
    if req.status == "supplier_contacted":
        later(req, "negotiate_all")
    elif stage_of(req) in ("offers_ready", "awaiting_approval"):
        later(req, "analyze")
    return True


def contact_lead(db: Session, req: T.ProcurementRequest, user_id, supplier_id: str) -> T.SupplierConversation:
    """The buyer chose a web lead: the agent writes to it by email, in its language, and the reply joins this deal."""
    if stage_of(req) in ("ordered", "delivering", "done") or req.status in ("cancelled", "closed"):
        raise ServiceError("The deal is already ordered or closed", 409)
    d = db.scalar(select(T.SupplierDiscoveryResult).where(T.SupplierDiscoveryResult.request_id == req.id,
                                                          T.SupplierDiscoveryResult.supplier_id == _id(supplier_id)))
    if not d:
        raise ServiceError("This company is not on the deal's list", 404)
    s = db.get(T.Supplier, d.supplier_id)
    existing = db.scalar(select(T.SupplierConversation).where(T.SupplierConversation.request_id == req.id, T.SupplierConversation.supplier_id == s.id))
    if existing:
        return existing
    if not db.scalar(select(T.SupplierContact).where(T.SupplierContact.supplier_id == s.id, T.SupplierContact.channel == "email",
                                                     T.SupplierContact.opted_out.is_(False))):
        raise ServiceError("No email address is known for this company", 409)
    lang = _lang(req)
    brief = BriefDC.from_dict(latest_brief(db, req).data)
    conv = T.SupplierConversation(organization_id=req.organization_id, request_id=req.id, supplier_id=s.id, channel="email",
                                  thread_ref=f"RFQ-{secrets.token_hex(4).upper()}-{secrets.token_hex(3).upper()}",  # the inbox poller's pattern
                                  language=supplier_lang(s, lang), status="contacted")
    db.add(conv)
    db.flush()
    names = (req.agent_policy or {}).get("deal", {}).get("names") or {}
    text = _rfq_text(brief, req, conv.language, product=names.get(conv.language) if conv.language != lang else None)
    call(db, req, "send_message", f"RFQ by email to web lead {s.name}, chosen by the buyer", conversation_id=str(conv.id), text=text,
         subject=texts.T("rfq_subject", conv.language, product=names.get(conv.language) or brief.product))
    d.status = "contacted"
    log_agent(db, req.organization_id, req.id, "agent", "contact_lead", True, "buyer asked to contact a web lead", {"supplier": s.name}, {"by": str(user_id)})
    emit(db, req, "contacted", supplier=_supplier_info(db, conv, s))
    emit(db, req, "lead_contacted", supplierId=str(s.id), conversationId=str(conv.id))
    _say(db, req, "lead_contacted", supplier=s.name)
    return conv


def recommended(db: Session, req: T.ProcurementRequest) -> str | None:
    """The conversation id of the agent's latest recommendation (what the Telegram Approve button approves)."""
    e = db.scalar(select(T.DealEvent).where(T.DealEvent.request_id == req.id, T.DealEvent.type == "recommendation").order_by(T.DealEvent.id.desc()))
    return ((e.data or {}).get("rec") or {}).get("best") if e else None


def last_chips(db: Session, req: T.ProcurementRequest) -> list[str]:
    for e in db.scalars(select(T.DealEvent).where(T.DealEvent.request_id == req.id, T.DealEvent.type == "message").order_by(T.DealEvent.id.desc()).limit(20)):
        m = (e.data or {}).get("msg") or {}
        if m.get("role") == "agent" and m.get("chips"):
            return m["chips"]
    return []


def deadline_default(days: int = 10) -> str:
    return (date.today() + timedelta(days=days)).isoformat()
