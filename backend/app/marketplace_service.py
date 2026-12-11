"""BTWMarket marketplace: registered sellers negotiate with the buyer's agent inside the platform, in seconds.

  brief approved → match catalog products (multilingual) → each seller's agent quotes instantly from its
  catalog/tiers → buyer agent negotiates (price ladder, deposit, MOQ, Incoterm, BAFO) → seller agent answers
  within the seller's floor and rules (or the seller answers in the cabinet / Telegram) → recommendation to
  the buyer. Sellers that are not on BTWMarket are still reached by email (negotiation_service).
"""
from __future__ import annotations

import os
import secrets
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from .domain.matching import rank_products
from .domain.seller_agent import Catalog, SellerRules, opening_offer, respond, seller_message
from .domain.specs import ProcurementBrief as BriefDC
from .models import tables as T
from .negotiation_service import current_quote, run_step
from .services import _jsonable, advance, latest_brief, log_agent

APP_URL = os.getenv("APP_URL", "http://localhost:8081").rstrip("/")


def now():
    return datetime.now(timezone.utc)


def notify(db: Session, org_id, kind: str, text: str, link: str | None = None, buttons: list | None = None):
    db.add(T.Notification(organization_id=org_id, kind=kind, text=text[:1500], link=link, buttons=buttons or []))


def catalog_of(p: T.SellerProduct) -> Catalog:
    return Catalog(Decimal(p.list_price), p.currency, p.moq or 1, p.tiers or [], Decimal(p.floor_price) if p.floor_price is not None else None,
                   p.lead_days, p.incoterm or "EXW")


def product_text(p: T.SellerProduct) -> str:
    attrs = " ".join(f"{k} {v}" for k, v in (p.attributes or {}).items())
    return f"{p.title} {p.category} {p.keywords} {p.description} {attrs}"


def _lang(req) -> str:
    return req.language if req.language in ("uz", "ru", "en") else "ru"


def _add_quote(db, conv, req, brief: BriefDC, offer: dict, product: T.SellerProduct, msg: T.CommunicationMessage, by="seller_agent"):
    prev = current_quote(db, conv)
    if prev:
        prev.status = "superseded"
    last_version = db.scalar(select(T.Quotation.version).where(T.Quotation.conversation_id == conv.id).order_by(T.Quotation.version.desc()))
    today = date.today()
    lead = offer.get("lead_days")
    q = T.Quotation(
        organization_id=conv.organization_id, request_id=conv.request_id, supplier_id=conv.supplier_id, conversation_id=conv.id,
        version=(last_version or 0) + 1, source_message_id=msg.id, unit_price=offer["unit_price"], currency=offer["currency"],
        quantity=brief.quantity, moq=offer.get("moq"), incoterm=offer.get("incoterm"), payment_terms=offer.get("payment_terms"),
        deposit_percent=offer.get("deposit_percent"), production_lead_days=lead, shipping_days=0 if lead is not None else None,
        estimated_arrival=today + timedelta(days=int(lead)) if lead is not None else None,
        valid_until=today + timedelta(days=int(offer.get("valid_days") or 7)), origin_country=product.ships_from,
        spec_values={a.key: (product.attributes or {}).get(a.key) for a in brief.attributes}, supplier_type_claimed="seller_account",
        entered_by=by,
    )
    db.add(q)
    db.flush()
    return q


def _inbound(db, conv, body, by="seller_agent", kinds=("quotation",), fields=None):
    msg = T.CommunicationMessage(organization_id=conv.organization_id, conversation_id=conv.id, direction="inbound", channel="platform",
                                 body=body, status="received", sent_by=by,
                                 flags={"kinds": list(kinds), "questions_handled": True, "by": by},
                                 extracted={"fields": _jsonable(fields or {}), "missing": [], "extractor": by})
    db.add(msg)
    db.flush()
    conv.last_inbound_at = now()
    conv.status = "replied"
    return msg


def match_and_invite(db: Session, req: T.ProcurementRequest, hint_product_ids: list[str] | None = None, limit: int = 8) -> list[dict]:
    """Find registered sellers' products for the brief and get an instant opening quote from each seller agent."""
    brief = BriefDC.from_dict(latest_brief(db, req).data)
    rows = db.execute(select(T.SellerProduct, T.Supplier).join(T.Supplier, T.SellerProduct.supplier_id == T.Supplier.id)
                      .where(T.SellerProduct.is_active.is_(True), T.Supplier.organization_id.is_not(None))).all()
    by_id = {str(p.id): (p, s) for p, s in rows}
    ranked = rank_products(brief.product, [f"{a.key} {a.value}" for a in brief.attributes], [(pid, product_text(p)) for pid, (p, _) in by_id.items()])
    chosen = [(pid, 1.0, ["chosen by buyer"]) for pid in (hint_product_ids or []) if pid in by_id]
    seen_suppliers = set()
    out = []
    for pid, sc, words in chosen + ranked:
        p, s = by_id[pid]
        if s.id in seen_suppliers or s.organization_id == req.organization_id:
            continue
        seen_suppliers.add(s.id)
        if db.scalar(select(T.SupplierConversation).where(T.SupplierConversation.request_id == req.id, T.SupplierConversation.supplier_id == s.id)):
            continue
        if not db.scalar(select(T.SupplierDiscoveryResult).where(T.SupplierDiscoveryResult.request_id == req.id, T.SupplierDiscoveryResult.supplier_id == s.id)):
            db.add(T.SupplierDiscoveryResult(organization_id=req.organization_id, request_id=req.id, supplier_id=s.id, relevance=Decimal(str(sc)),
                                             status="shortlisted", notes=f"BTWMarket catalog match: {', '.join(words)}"))
        conv = T.SupplierConversation(organization_id=req.organization_id, request_id=req.id, supplier_id=s.id, channel="platform",
                                      product_id=p.id, thread_ref=f"BTW-{secrets.token_hex(4).upper()}", language=_lang(req), status="replied")
        db.add(conv)
        db.flush()
        rules = SellerRules.from_dict(s.seller_rules)
        offer = opening_offer(catalog_of(p), rules, brief.quantity)
        text = seller_message(conv.language, {**offer, "decision": "counter"})
        if not offer["moq_ok"]:
            text += f" (MOQ {offer['moq']})"
        msg = _inbound(db, conv, text, fields=offer)
        _add_quote(db, conv, req, brief, offer, p, msg)
        notify(db, s.organization_id, "seller:new_request",
               f"Yangi so‘rov: {brief.quantity} {brief.quantity_unit} — {brief.product} ({brief.destination_city or 'Uzbekistan'}). "
               f"Agentingiz {offer['unit_price']} {offer['currency']} narx bilan taklif berdi.", f"{APP_URL}/seller")
        log_agent(db, req.organization_id, req.id, "marketplace", "instant_quote", True, f"{s.name}: {', '.join(words)}",
                  {"product_id": pid}, {"unit_price": str(offer["unit_price"])})
        out.append({"supplier": s.name, "product": p.title, "unit_price": str(offer["unit_price"]), "currency": offer["currency"], "conversation_id": str(conv.id)})
    if out:
        if req.status == "requirements_approved":
            advance(db, req, "sourcing", "agent")
        if req.status in ("sourcing", "supplier_contacted", "negotiation"):
            advance(db, req, "quotations_received", "agent")
        notify(db, req.organization_id, "buyer:offers", f"{len(out)} ta sotuvchi darhol taklif berdi: {brief.product}.", f"{APP_URL}/p/{req.id}?step=offers")
    return out


def _last_buyer_ask(db, conv) -> dict:
    ev = db.scalar(select(T.NegotiationEvent).where(T.NegotiationEvent.conversation_id == conv.id).order_by(T.NegotiationEvent.created_at.desc()))
    return (ev.payload or {}) if ev else {}


def seller_auto_reply(db: Session, conv: T.SupplierConversation, move: dict) -> dict | None:
    """The seller agent answers the buyer agent's last message. Returns None when the seller must answer manually."""
    req = db.get(T.ProcurementRequest, conv.request_id)
    s = db.get(T.Supplier, conv.supplier_id)
    p = db.get(T.SellerProduct, conv.product_id) if conv.product_id else None
    if not p:
        return None
    rules = SellerRules.from_dict(s.seller_rules)
    brief = BriefDC.from_dict(latest_brief(db, req).data)
    q = current_quote(db, conv)
    buyer_price = Decimal(move["proposed_unit_price"]) if move.get("proposed_unit_price") else None
    buyer_deposit = Decimal(str((req.agent_policy or {}).get("max_deposit_percent", 30))) if "deposit" in move.get("asks", []) else None
    if move.get("deposit_offer") is not None:  # the agent offers a bigger prepayment (inside the buyer's limit) for a discount
        buyer_deposit = Decimal(str(move["deposit_offer"]))
    if not rules.auto_negotiate:
        conv.status = "awaiting_supplier"
        price_txt = f"{buyer_price} {q.currency}" if buyer_price else "chegirma so‘ralmoqda"
        notify(db, s.organization_id, "seller:approval",
               f"{brief.product}, {brief.quantity} {brief.quantity_unit}: xaridor taklifi — {price_txt}. Joriy narxingiz {q.unit_price} {q.currency}.",
               f"{APP_URL}/seller", [{"text": "Qabul qilish", "data": f"acc:{conv.id}"}, {"text": "Narx taklif qilish", "data": f"cnt:{conv.id}"},
                                    {"text": "Rad etish", "data": f"dec:{conv.id}"}])
        return None
    resp = respond(catalog_of(p), rules, brief.quantity, Decimal(q.unit_price), conv.negotiation_round, buyer_price, buyer_deposit,
                   final=move.get("action") == "request_bafo", fast_payment=bool(move.get("fast_payment")))
    resp["valid_days"] = rules.quote_valid_days
    msg = _inbound(db, conv, seller_message(conv.language, resp), fields=resp)
    _add_quote(db, conv, req, brief, resp, p, msg)
    return resp


def negotiate_platform(db: Session, conv: T.SupplierConversation, max_steps: int = 10) -> list[dict]:
    """Run the buyer agent ↔ seller agent dialogue until a recommendation, a human decision, or the limits."""
    trail = []
    for _ in range(max_steps):
        res = run_step(db, conv, send=True)
        trail.append({"buyer": res.get("action"), "sent": bool(res.get("sent")), "proposed": res.get("proposed_unit_price")})
        if not res.get("sent"):
            break
        resp = seller_auto_reply(db, conv, res)
        if resp is None:
            trail.append({"seller": "awaiting_seller"})
            break
        trail.append({"seller": resp["decision"], "price": str(resp["unit_price"])})
    return trail


def negotiate_request(db: Session, req: T.ProcurementRequest) -> dict:
    out = {}
    for conv in db.scalars(select(T.SupplierConversation).where(T.SupplierConversation.request_id == req.id, T.SupplierConversation.channel == "platform")).all():
        if conv.status in ("declined", "closed", "recommended"):
            continue
        out[str(conv.id)] = negotiate_platform(db, conv)
    return out


def reference_price(db: Session, conv: T.SupplierConversation) -> Decimal | None:
    """What a supplier's free-text number is compared with: its current quote, else its catalog price for this quantity."""
    q = current_quote(db, conv)
    if q and q.unit_price is not None:
        return Decimal(q.unit_price)
    p = db.get(T.SellerProduct, conv.product_id) if conv.product_id else None
    if not p:
        return None
    req = db.get(T.ProcurementRequest, conv.request_id)
    s = db.get(T.Supplier, conv.supplier_id)
    return Decimal(opening_offer(catalog_of(p), SellerRules.from_dict(s.seller_rules), BriefDC.from_dict(latest_brief(db, req).data).quantity)["unit_price"])


def seller_respond(db: Session, conv: T.SupplierConversation, action: str, price: Decimal | None = None, note: str = "",
                   own_words: str | None = None, deposit: Decimal | None = None) -> dict:
    """A seller answers manually (cabinet or Telegram). Then the buyer agent continues automatically."""
    req = db.get(T.ProcurementRequest, conv.request_id)
    brief = BriefDC.from_dict(latest_brief(db, req).data)
    p = db.get(T.SellerProduct, conv.product_id) if conv.product_id else None
    q = current_quote(db, conv)
    s = db.get(T.Supplier, conv.supplier_id)
    rules = SellerRules.from_dict(s.seller_rules)
    if action == "decline":
        _inbound(db, conv, own_words or note or "Sotuvchi bu so‘rovni rad etdi.", by="seller", kinds=("declined",))
        conv.status = "declined"
        _agent_hook(db, conv)
        return {"status": "declined"}
    # The first answer of a seller who negotiates by hand: no quote yet, so the terms start from its catalog entry.
    base = q or (opening_offer(catalog_of(p), rules, brief.quantity) if p else None)
    if base is None:
        raise ValueError("No product or quote to answer from")
    get = (lambda k, attr: getattr(q, attr)) if q else (lambda k, attr: base.get(k))  # noqa: E731
    if action == "accept":
        ask = _last_buyer_ask(db, conv).get("proposed_unit_price")
        price = Decimal(ask) if ask else Decimal(get("unit_price", "unit_price"))
    if price is None or price <= 0:
        raise ValueError("Price required")
    dep = get("deposit_percent", "deposit_percent")
    resp = {"decision": "accept" if action == "accept" else "counter", "unit_price": price, "currency": get("currency", "currency"),
            "moq": get("moq", "moq") or (p.moq if p else 1),
            "deposit_percent": deposit if deposit is not None else (Decimal(dep) if dep is not None else rules.min_deposit_percent),
            "lead_days": get("lead_days", "production_lead_days"), "incoterm": get("incoterm", "incoterm") or "EXW",
            "payment_terms": get("payment_terms", "payment_terms"), "valid_days": rules.quote_valid_days}
    if deposit is not None and deposit != dep:  # the seller named its own prepayment: the terms text must say the same
        resp["payment_terms"] = f"{format(Decimal(deposit).normalize(), 'f')}% {rules.payment_terms}"
    text = own_words or (seller_message(conv.language, resp) + (f" {note}" if note else ""))  # the supplier's own words when typed freely
    msg = _inbound(db, conv, text, by="seller", fields=resp)
    if p:
        _add_quote(db, conv, req, brief, resp, p, msg, by="seller")
    if _agent_hook(db, conv):  # agent deals: the orchestrator continues in the background
        return {"status": conv.status, "trail": []}
    trail = negotiate_platform(db, conv)
    return {"status": conv.status, "trail": trail}


def _agent_hook(db: Session, conv: T.SupplierConversation) -> bool:
    from .agent.orchestrator import flush_pending, on_seller_update
    handled = on_seller_update(db, conv)
    if handled:
        db.flush()
        from sqlalchemy import event
        event.listen(db, "after_commit", lambda _s: flush_pending(conv.request_id), once=True)
    return handled
