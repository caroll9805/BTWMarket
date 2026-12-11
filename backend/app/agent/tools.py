"""The agent's tools. The orchestrator acts only through `call()`, which
  1. refuses everything on a paused or cancelled deal,
  2. applies the guard for the tool (limits, identity disclosure, approval token),
  3. writes the decision, the reasoning, the input and the output to agent_actions.

Each tool has a JSON schema so a tool-calling model (Qwen 2.5 / Llama 3.1 via Ollama, or a paid API) can be given
the same set; with no model configured the deterministic planner in orchestrator.py calls them.
"""
from __future__ import annotations

import hmac
import uuid
import os
import hashlib
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any, Callable

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..domain.matching import rank_products
from ..domain.money import Money, MoneyError
from ..domain.specs import ProcurementBrief as BriefDC
from ..models import tables as T
from ..services import latest_brief, log_agent, rate_table
from .events import emit
from .limits import DealLimits


def _id(x):
    return x if isinstance(x, uuid.UUID) else uuid.UUID(str(x))


DISCLOSURE = ("BTWMarket", "ИИ", "AI", "sunʼiy intellekt")


class ToolDenied(Exception):
    pass


@dataclass
class Tool:
    name: str
    description: str
    parameters: dict
    side_effect: bool
    fn: Callable[..., Any]

    def schema(self) -> dict:
        return {"type": "function", "function": {"name": self.name, "description": self.description, "parameters": self.parameters}}


REGISTRY: dict[str, Tool] = {}


def tool(name: str, description: str, parameters: dict, side_effect: bool = False):
    def wrap(fn):
        REGISTRY[name] = Tool(name, description, {"type": "object", **parameters}, side_effect, fn)
        return fn
    return wrap


def schemas() -> list[dict]:
    return [t.schema() for t in REGISTRY.values()]


def limits_of(db: Session, req: T.ProcurementRequest) -> DealLimits:
    brief = db.scalar(select(T.ProcurementBrief).where(T.ProcurementBrief.request_id == req.id).order_by(T.ProcurementBrief.version.desc()))
    return DealLimits.from_policy(req.agent_policy or {}, (brief.data or {}).get("required_arrival") if brief else None)


def call(db: Session, req: T.ProcurementRequest, name: str, reason: str, **args):
    """Run one tool for this deal. Denials raise ToolDenied and are logged like everything else."""
    t = REGISTRY[name]
    if t.side_effect and (req.paused or req.status in ("cancelled", "refunded", "completed")):
        log_agent(db, req.organization_id, req.id, "orchestrator", name, False, f"Deal is {'paused' if req.paused else req.status}", args, {})
        raise ToolDenied("paused" if req.paused else req.status)
    try:
        out = t.fn(db, req, **args)
    except ToolDenied as e:
        log_agent(db, req.organization_id, req.id, "orchestrator", name, False, f"{reason} — denied: {e}", _safe(args), {})
        raise
    log_agent(db, req.organization_id, req.id, "orchestrator", name, True, reason, _safe(args), _safe(out))
    return out


def _safe(x):
    from ..services import _jsonable
    try:
        return _jsonable(x if isinstance(x, dict) else {"result": x})
    except Exception:  # noqa: BLE001
        return {"result": str(x)[:500]}


# ---------------- approval tokens ----------------
def _secret() -> bytes:
    return (os.getenv("JWT_SECRET") or os.getenv("SECRET_KEY") or "dev-only-secret").encode()


def approval_token(req_id, quotation_id, user_id) -> str:
    """Issued only by the buyer's own Approve action; create_order refuses without it."""
    return hmac.new(_secret(), f"{req_id}:{quotation_id}:{user_id}".encode(), hashlib.sha256).hexdigest()


# ---------------- tools ----------------
@tool("search_suppliers", "Find suppliers for the deal spec in the BTWMarket supplier database (multilingual matching, "
      "Latin↔Cyrillic) and return a shortlist with a reason per supplier.",
      {"properties": {"limit": {"type": "integer", "default": 8}}})
def search_suppliers(db: Session, req: T.ProcurementRequest, limit: int = 8) -> dict:
    brief = BriefDC.from_dict(latest_brief(db, req).data)
    lim = limits_of(db, req)
    rows = db.execute(select(T.SellerProduct, T.Supplier).join(T.Supplier, T.SellerProduct.supplier_id == T.Supplier.id)
                      .where(T.SellerProduct.is_active.is_(True), T.Supplier.organization_id.is_not(None),
                             T.Supplier.organization_id != req.organization_id)).all()
    screened = {s.id for _, s in rows}
    countries = {s.country for _, s in rows if s.country}
    external = db.execute(select(func.count(T.Supplier.id), func.count(func.distinct(T.Supplier.country)))
                          .where(T.Supplier.organization_id.is_(None))).one()
    by_id = {str(p.id): (p, s) for p, s in rows}
    from .discovery import names_for
    items = [(pid, _ptext(p)) for pid, (p, _) in by_id.items()]
    attrs = [f"{a.key} {a.value}" for a in brief.attributes]
    best: dict[str, tuple] = {}  # catalogs are written in uz, ru or en: match the product under each of its names
    names = names_for(req, brief, req.language or "uz")
    for name in dict.fromkeys([brief.product, *names.values()]):
        broad = name == names.get("generic") and name != brief.product  # "flour" also finds rye flour: rank it lower
        for pid, sc, words in rank_products(name, attrs, items):
            sc = round(sc * 0.85, 3) if broad else sc
            if pid not in best or sc > best[pid][1]:
                best[pid] = (pid, sc, words)
    ranked = sorted(best.values(), key=lambda r: -r[1])
    from .memory import Preferences
    preferred = set(Preferences.of(db.get(T.Organization, req.organization_id)).preferred_suppliers)
    dest = (brief.destination_country or "UZ").upper()
    days_left = (lim.latest_delivery - date.today()).days if lim.latest_delivery else None

    def fit(r):
        """Who is worth asking first: the product match, then whether they can serve this order at all — minimum
        order, catalog lead time against the deadline, and distance (a local supplier has no customs or border)."""
        p, s = by_id[r[0]]
        moq_ok = (p.moq or 1) <= max(brief.quantity, 1)
        lead = p.lead_days
        on_time = 0.5 if lead is None or days_left is None else (1.0 if lead <= days_left - 2 else 0.4 if lead <= days_left else 0.0)
        local = (p.ships_from or s.country or "").upper() == dest
        return 0.55 * float(r[1]) + 0.15 * moq_ok + 0.18 * on_time + 0.12 * local, moq_ok, lead, local

    fits = {r[0]: fit(r) for r in ranked}
    ranked = sorted(ranked, key=lambda r: (str(by_id[r[0]][1].id) not in preferred, -fits[r[0]][0]))  # the buyer's preferred suppliers first
    out, seen = [], set()
    for pid, score, words in ranked:
        p, s = by_id[pid]
        if s.id in seen:
            continue
        seen.add(s.id)
        if lim.allowed_countries and (s.country or "") not in lim.allowed_countries:
            continue  # never contact suppliers from countries the buyer excluded
        total, moq_ok, lead, local = fits[pid]
        why = [", ".join(words)] + (["local"] if local else []) + ([f"lead {lead}d"] if lead is not None else []) + \
              ([] if moq_ok else [f"MOQ {p.moq} > {brief.quantity}"]) + (["preferred by the buyer"] if str(s.id) in preferred else [])
        out.append({"supplier_id": str(s.id), "product_id": pid, "name": s.name, "country": s.country, "city": (s.address or "").split(",")[0] or None,
                    "channel": "platform", "score": round(total, 3), "match": round(float(score), 3), "reason": "; ".join(x for x in why if x)})
        if len(out) >= limit:
            break
    return {"screened": len(screened) + int(external[0] or 0), "countries": len(countries) or int(external[1] or 0), "shortlist": out}


def _ptext(p: T.SellerProduct) -> str:
    attrs = " ".join(f"{k} {v}" for k, v in (p.attributes or {}).items())
    return f"{p.title} {p.category} {p.keywords} {p.description} {attrs}"


@tool("web_search", "Search the open web for more suppliers (configured search provider; robots.txt and rate limits respected).",
      {"properties": {"query": {"type": "string"}, "language": {"type": "string", "default": "en"}}, "required": ["query"]})
def web_search(db: Session, req: T.ProcurementRequest, query: str, language: str = "en") -> dict:
    from ..integrations.base import IntegrationUnavailable
    from ..integrations.search import get_search_provider
    try:
        prov = get_search_provider()
        if prov.name == "none":
            return {"configured": False, "results": []}
        return {"configured": True, "results": [{"title": h.title, "url": h.url, "snippet": h.snippet} for h in prov.search(query, language, limit=10)]}
    except IntegrationUnavailable as e:
        return {"configured": False, "results": [], "note": str(e)}


@tool("send_message", "Send a message to a supplier in a deal conversation. The agent must identify itself as BTWMarket's AI assistant.",
      {"properties": {"conversation_id": {"type": "string"}, "text": {"type": "string"}, "subject": {"type": "string"}},
       "required": ["conversation_id", "text"]},
      side_effect=True)
def send_message(db: Session, req: T.ProcurementRequest, conversation_id: str, text: str, subject: str | None = None) -> dict:
    from ..negotiation_service import _new_outbound, deliver
    conv = db.get(T.SupplierConversation, _id(conversation_id))
    if not conv or conv.request_id != req.id:
        raise ToolDenied("conversation is not part of this deal")
    if not any(k in text for k in DISCLOSURE):
        raise ToolDenied("first message must identify the agent as BTWMarket's AI assistant")
    msg = _new_outbound(db, conv, text, kind="rfq")
    if subject:  # an email's first subject line; the thread reference stays in it so replies find the deal
        msg.subject = f"{subject[:200]} [{conv.thread_ref}]"
    ok, err = deliver(db, conv, msg)
    if not ok:
        raise ToolDenied(f"delivery failed: {err}")
    return {"message_id": str(msg.id), "channel": conv.channel}


@tool("read_inbox", "Read supplier replies in this deal that arrived after a given time.",
      {"properties": {"conversation_id": {"type": "string"}}, "required": ["conversation_id"]})
def read_inbox(db: Session, req: T.ProcurementRequest, conversation_id: str) -> dict:
    msgs = db.scalars(select(T.CommunicationMessage).where(T.CommunicationMessage.conversation_id == _id(conversation_id),
                                                           T.CommunicationMessage.direction == "inbound")
                      .order_by(T.CommunicationMessage.created_at)).all()
    return {"messages": [{"id": str(m.id), "body": m.body, "fields": (m.extracted or {}).get("fields", {})} for m in msgs]}


@tool("convert_currency", "Convert an amount with stored Central Bank rates.",
      {"properties": {"amount": {"type": "string"}, "from": {"type": "string"}, "to": {"type": "string"}}, "required": ["amount", "from", "to"]})
def convert_currency(db: Session, req: T.ProcurementRequest, amount, to: str, **kw) -> dict:
    frm = kw.get("from") or kw.get("from_")
    try:
        m, rate = rate_table(db).convert(Money(Decimal(str(amount)), frm), to)
        return {"amount": str(m.amount), "currency": m.currency, "rate": str(rate.rate), "source": rate.source}
    except MoneyError as e:
        return {"error": str(e)}


FREIGHT_PER_KG = {"road": Decimal("0.12"), "rail": Decimal("0.08"), "air": Decimal("2.8"), "sea": Decimal("0.05")}  # USD, rough planning figures


@tool("estimate_logistics", "Rough freight + customs estimate for planning (always labelled as an estimate).",
      {"properties": {"origin_country": {"type": "string"}, "weight_kg": {"type": "number"}, "mode": {"type": "string", "enum": list(FREIGHT_PER_KG)}},
       "required": ["origin_country", "weight_kg"]})
def estimate_logistics(db: Session, req: T.ProcurementRequest, origin_country: str, weight_kg: float, mode: str = "road") -> dict:
    if origin_country.upper() == "UZ":
        return {"estimate": True, "freight_usd": "0", "customs_note": "domestic", "days": 2}
    freight = (FREIGHT_PER_KG.get(mode, FREIGHT_PER_KG["road"]) * Decimal(str(weight_kg))).quantize(Decimal("1"))
    return {"estimate": True, "freight_usd": str(freight), "customs_note": "duty and VAT depend on HS code — confirm with a broker",
            "days": {"road": 7, "rail": 10, "air": 3, "sea": 35}.get(mode, 7)}


@tool("get_price_history", "Recent price index points for a product from BTWMarket Monitor.",
      {"properties": {"product": {"type": "string"}}, "required": ["product"]})
def get_price_history(db: Session, req: T.ProcurementRequest, product: str) -> dict:
    try:
        from ..monitor import models as M
        prods = db.scalars(select(M.MonitorProduct)).all()
        hit = next((p for p in prods if product.lower()[:5] in (p.name_uz or "").lower() or product.lower()[:5] in (p.name_ru or "").lower()), None)
        if not hit:
            return {"found": False, "points": []}
        rows = db.scalars(select(M.MonitorDailyPrice).where(M.MonitorDailyPrice.product_id == hit.id)
                          .order_by(M.MonitorDailyPrice.day.desc()).limit(30)).all()
        return {"found": True, "product": hit.name_uz, "points": [{"day": r.day.isoformat(), "median": str(r.median)} for r in rows]}
    except Exception:  # noqa: BLE001 — Monitor is optional for the agent
        return {"found": False, "points": []}


@tool("create_order", "Place the order for the buyer's chosen offer. Requires the approval token from the buyer's own Approve action.",
      {"properties": {"quotation_id": {"type": "string"}, "approval_token": {"type": "string"}, "user_id": {"type": "string"}},
       "required": ["quotation_id", "approval_token", "user_id"]}, side_effect=True)
def create_order(db: Session, req: T.ProcurementRequest, quotation_id: str, approval_token: str, user_id: str) -> dict:
    from ..services import advance
    expected = globals()["approval_token"](req.id, quotation_id, user_id)
    if not hmac.compare_digest(expected, approval_token or ""):
        raise ToolDenied("no buyer approval for this offer")
    q = db.get(T.Quotation, _id(quotation_id))
    if not q or q.request_id != req.id or q.status != "received":
        raise ToolDenied("quotation is not a current offer for this deal")
    q.status = "selected"
    req.selected_quotation_id = q.id
    advance(db, req, "contract_preparation", "buyer", _id(user_id), {"quotation_id": str(q.id), "via": "agent_approval"})
    return {"order": str(req.id), "quotation_id": str(q.id)}


@tool("notify_buyer", "Tell the buyer something in the deal conversation (also sent to Telegram when linked).",
      {"properties": {"text": {"type": "string"}, "chips": {"type": "array", "items": {"type": "string"}}}, "required": ["text"]}, side_effect=False)
def notify_buyer(db: Session, req: T.ProcurementRequest, text: str, chips: list | None = None, spec: list | None = None, key: str | None = None,
                 approve: bool = False) -> dict:
    import secrets
    mid = key or f"a-{secrets.token_hex(4)}"
    msg = {"id": mid, "role": "agent", "text": text}
    if chips:
        msg["chips"] = chips
    if spec:
        msg["spec"] = spec
    emit(db, req, "message", msg=msg)
    db.add(T.ChatMessage(organization_id=req.organization_id, request_id=req.id, role="assistant", content=text, meta={"chips": chips or []}))
    _telegram(db, req, text, chips, approve)
    return {"id": mid}


TG_APPROVE = {"uz": "✅ Tasdiqlash", "ru": "✅ Подтвердить", "en": "✅ Approve"}


def _telegram(db: Session, req: T.ProcurementRequest, text: str, chips: list | None, approve: bool = False):
    """Mirror the agent's message to the buyer's Telegram, if linked. Never blocks the deal."""
    u = db.get(T.User, req.created_by)
    if not u or not u.telegram_chat_id:
        return
    try:
        from ..integrations.telegram import TelegramBot
        buttons = [{"text": c, "data": f"chip:{req.id}:{i}"} for i, c in enumerate(chips or [])][:3]
        if approve:  # one tap in Telegram = the same buyer approval as the web button
            buttons = [{"text": TG_APPROVE.get(req.language, TG_APPROVE["uz"]), "data": f"apv:{req.id}"}]
        TelegramBot().send(u.telegram_chat_id, text.replace("**", ""), buttons or None)
    except Exception:  # noqa: BLE001
        pass
