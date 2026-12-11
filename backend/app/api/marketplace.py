"""Seller cabinet API, public catalog & recommendations, Telegram linking."""
from __future__ import annotations

import os
import secrets
import uuid
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..core import get_db
from ..domain.matching import rank_products
from ..domain.seller_agent import price_for_qty
from ..domain.specs import ProcurementBrief as BriefDC
from ..domain.specs import SpecAttribute
from ..marketplace_service import catalog_of, product_text, seller_respond
from ..models import tables as T
from ..negotiation_service import current_quote
from ..services import ServiceError, audit, enforce_active_request_limit, latest_brief, max_agent_mode, save_brief, supplier_assessment
from .deps import Ctx, buyer, ctx

seller = APIRouter(prefix="/api/seller", tags=["seller"])
catalog = APIRouter(prefix="/api/catalog", tags=["catalog"])
me_router = APIRouter(prefix="/api/me", tags=["me"])

INCOTERM_RE = "^(EXW|FCA|FOB|CFR|CIF|CPT|CIP|DAP|DPU|DDP)$"


# ---------------------------------------------------------------- seller context
class SellerCtx:
    def __init__(self, c: Ctx, supplier: T.Supplier):
        self.c, self.supplier = c, supplier


def seller_ctx(c: Ctx = Depends(ctx), db: Session = Depends(get_db)) -> SellerCtx:
    if not c.org_id:
        raise HTTPException(403, "Organization context required")
    org = db.get(T.Organization, c.org_id)
    if org.kind != "seller":
        raise HTTPException(403, "This is a buyer account")
    s = db.scalar(select(T.Supplier).where(T.Supplier.organization_id == org.id))
    if not s:
        s = T.Supplier(name=org.name, country=org.country, organization_id=org.id, supplier_type="unknown")
        db.add(s)
        db.flush()
    return SellerCtx(c, s)


def _own_conv(db, sc: SellerCtx, cid: str) -> T.SupplierConversation:
    try:
        conv = db.get(T.SupplierConversation, uuid.UUID(cid))
    except ValueError:
        conv = None
    if not conv or conv.supplier_id != sc.supplier.id:
        raise HTTPException(404, "Not found")
    return conv


# ---------------------------------------------------------------- seller profile & rules
class ProfileIn(BaseModel):
    name: str = Field(min_length=2, max_length=300)
    country: str | None = Field(default=None, pattern="^[A-Z]{2}$")
    website: str | None = None
    address: str | None = None
    supplier_type: str = Field(default="manufacturer", pattern="^(manufacturer|authorized_distributor|distributor|wholesaler|trading_company)$")
    about: str = Field(default="", max_length=3000)


class RulesIn(BaseModel):
    auto_negotiate: bool = True
    max_discount_percent: Decimal = Field(default=Decimal("10"), ge=0, le=60)
    min_deposit_percent: Decimal = Field(default=Decimal("30"), ge=0, le=100)
    allow_below_moq: bool = False
    payment_terms: str = Field(default="deposit, balance before shipment", max_length=200)
    quote_valid_days: int = Field(default=7, ge=1, le=60)
    prepay_discount_percent: Decimal = Field(default=Decimal("2"), ge=0, le=15)  # extra discount for a bigger prepayment
    prepay_min_deposit_percent: Decimal = Field(default=Decimal("50"), ge=0, le=100)  # ...from this deposit up


@seller.get("/me")
def seller_me(sc: SellerCtx = Depends(seller_ctx), db: Session = Depends(get_db)):
    s = sc.supplier
    db.commit()
    return {"supplier_id": str(s.id), "name": s.name, "country": s.country, "website": s.website, "address": s.address, "supplier_type": s.supplier_type,
            "about": (s.profile or {}).get("about", ""), "rules": {**RulesIn().model_dump(mode="json"), **(s.seller_rules or {})},
            "verification": supplier_assessment(db, s), "telegram_linked": bool(sc.c.user.telegram_chat_id)}


@seller.put("/profile")
def seller_profile(body: ProfileIn, sc: SellerCtx = Depends(seller_ctx), db: Session = Depends(get_db)):
    s = sc.supplier
    s.name, s.country, s.website, s.address, s.supplier_type = body.name, body.country, body.website, body.address, body.supplier_type
    s.profile = {**(s.profile or {}), "about": body.about}
    db.commit()
    return {"ok": True}


@seller.put("/rules")
def seller_rules(body: RulesIn, sc: SellerCtx = Depends(seller_ctx), db: Session = Depends(get_db)):
    sc.supplier.seller_rules = body.model_dump(mode="json")
    audit(db, "seller.rules", "supplier", sc.supplier.id, sc.c.org_id, sc.c.user.id, data=sc.supplier.seller_rules)
    db.commit()
    return sc.supplier.seller_rules


# ---------------------------------------------------------------- seller catalog
class Tier(BaseModel):
    min_qty: int = Field(ge=1)
    price: Decimal = Field(gt=0)


class ProductIn(BaseModel):
    title: str = Field(min_length=2, max_length=300)
    category: str = Field(default="", max_length=120)
    description: str = Field(default="", max_length=5000)
    keywords: str = Field(default="", max_length=1000)
    attributes: dict[str, str] = {}
    image_url: str | None = Field(default=None, max_length=1000)
    currency: str = Field(default="USD", pattern="^[A-Z]{3}$")
    list_price: Decimal = Field(gt=0)
    floor_price: Decimal | None = Field(default=None, gt=0)
    tiers: list[Tier] = []
    moq: int = Field(default=1, ge=1)
    stock: int | None = Field(default=None, ge=0)
    lead_days: int | None = Field(default=None, ge=0, le=365)
    incoterm: str = Field(default="EXW", pattern=INCOTERM_RE)
    ships_from: str | None = Field(default=None, pattern="^[A-Z]{2}$")
    is_active: bool = True


def _product_out(p: T.SellerProduct, owner=False, s: T.Supplier | None = None, db=None) -> dict:
    tiers = sorted(p.tiers or [], key=lambda t: int(t["min_qty"]))
    prices = [Decimal(str(p.list_price))] + [Decimal(str(t["price"])) for t in tiers]
    out = {"id": str(p.id), "title": p.title, "category": p.category, "description": p.description, "attributes": p.attributes or {},
           "image_url": p.image_url, "currency": p.currency, "list_price": str(p.list_price), "price_from": str(min(prices)),
           "tiers": [{"min_qty": int(t["min_qty"]), "price": str(t["price"])} for t in tiers], "moq": p.moq, "stock": p.stock,
           "lead_days": p.lead_days, "incoterm": p.incoterm, "ships_from": p.ships_from, "sponsored": p.is_sponsored, "is_active": p.is_active}
    if owner:  # the floor price is visible only to its seller
        out["floor_price"] = str(p.floor_price) if p.floor_price is not None else None
        out["keywords"] = p.keywords
    if s is not None:
        level = supplier_assessment(db, s)["verification_level"] if db is not None else s.verification_level
        out["seller"] = {"name": s.name, "country": s.country, "type": s.supplier_type, "verification_level": level}
    return out


@seller.get("/products")
def my_products(sc: SellerCtx = Depends(seller_ctx), db: Session = Depends(get_db)):
    rows = db.scalars(select(T.SellerProduct).where(T.SellerProduct.supplier_id == sc.supplier.id).order_by(T.SellerProduct.created_at.desc())).all()
    db.commit()
    return [_product_out(p, owner=True) for p in rows]


def _apply(p: T.SellerProduct, body: ProductIn):
    if body.floor_price is not None and body.floor_price > body.list_price:
        raise HTTPException(422, "Floor price cannot be higher than the list price")
    for k, v in body.model_dump(exclude={"tiers"}).items():
        setattr(p, k, v)
    p.tiers = [{"min_qty": t.min_qty, "price": str(t.price)} for t in sorted(body.tiers, key=lambda t: t.min_qty)]


@seller.post("/products")
def add_product(body: ProductIn, sc: SellerCtx = Depends(seller_ctx), db: Session = Depends(get_db)):
    from .orders import enforce_catalog_limit
    enforce_catalog_limit(db, sc)  # Start plan: 50 active products
    p = T.SellerProduct(supplier_id=sc.supplier.id, list_price=body.list_price, title=body.title)
    _apply(p, body)
    db.add(p)
    db.commit()
    return _product_out(p, owner=True)


def _my_product(db, sc, pid):
    try:
        p = db.get(T.SellerProduct, uuid.UUID(pid))
    except ValueError:
        p = None
    if not p or p.supplier_id != sc.supplier.id:
        raise HTTPException(404, "Not found")
    return p


@seller.put("/products/{pid}")
def edit_product(pid: str, body: ProductIn, sc: SellerCtx = Depends(seller_ctx), db: Session = Depends(get_db)):
    p = _my_product(db, sc, pid)
    _apply(p, body)
    db.commit()
    return _product_out(p, owner=True)


@seller.delete("/products/{pid}")
def hide_product(pid: str, sc: SellerCtx = Depends(seller_ctx), db: Session = Depends(get_db)):
    p = _my_product(db, sc, pid)
    p.is_active = False  # kept for history of past quotations
    db.commit()
    return {"ok": True}


# ---------------------------------------------------------------- seller inbox
def _inbox_item(db, conv: T.SupplierConversation, full=False) -> dict:
    req = db.get(T.ProcurementRequest, conv.request_id)
    b = BriefDC.from_dict(latest_brief(db, req).data)
    q = current_quote(db, conv)
    ev = db.scalar(select(T.NegotiationEvent).where(T.NegotiationEvent.conversation_id == conv.id).order_by(T.NegotiationEvent.created_at.desc()))
    product = db.get(T.SellerProduct, conv.product_id) if conv.product_id else None
    out = {"id": str(conv.id), "status": conv.status, "round": conv.negotiation_round, "buyer": f"Xaridor #{str(req.organization_id)[:4].upper()}",
           "request": {"product": b.product, "quantity": b.quantity, "unit": b.quantity_unit, "city": b.destination_city, "needed_by": b.required_arrival,
                       "specs": {a.key: a.value for a in b.attributes}},
           "product": product.title if product else None,
           "current_price": str(q.unit_price) if q and q.unit_price is not None else None, "currency": q.currency if q else (product.currency if product else None),
           "buyer_offer": (ev.payload or {}).get("proposed_unit_price") if ev else None, "selected": bool(q and q.status == "selected"),
           "tactic": (ev.payload or {}).get("tactic") if ev else None,
           "deposit_offer": (ev.payload or {}).get("deposit_offer") if ev else None, "fast_payment": bool(ev and (ev.payload or {}).get("fast_payment")),
           "ai_buyer": bool(req.deal_stage),
           # the buyer already chose another offer (or cancelled): nothing left to answer here
           "closed": bool(not (q and q.status == "selected") and (req.selected_quotation_id or req.status == "cancelled")),
           "updated": (conv.last_inbound_at or conv.last_outbound_at or conv.created_at).isoformat() if (conv.last_inbound_at or conv.last_outbound_at or conv.created_at) else None}
    if full:
        msgs = db.scalars(select(T.CommunicationMessage).where(T.CommunicationMessage.conversation_id == conv.id).order_by(T.CommunicationMessage.created_at)).all()
        # Seller sees the conversation from its side: buyer = outbound, seller = inbound. Never the buyer's limits.
        out["messages"] = [{"from": "buyer" if m.direction == "outbound" else ("seller_agent" if m.sent_by == "seller_agent" else "seller"),
                            "body": m.body, "at": m.created_at.isoformat() if m.created_at else None}
                           for m in msgs if m.status in ("sent", "received")]
        out["price_history"] = [{"version": x.version, "unit_price": str(x.unit_price), "by": x.entered_by}
                                for x in db.scalars(select(T.Quotation).where(T.Quotation.conversation_id == conv.id).order_by(T.Quotation.version)).all()]
    return out


@seller.get("/inbox")
def inbox(sc: SellerCtx = Depends(seller_ctx), db: Session = Depends(get_db)):
    convs = db.scalars(select(T.SupplierConversation).where(T.SupplierConversation.supplier_id == sc.supplier.id)
                       .order_by(T.SupplierConversation.created_at.desc()).limit(200)).all()
    db.commit()
    return [_inbox_item(db, cv) for cv in convs]


@seller.get("/conversations/{cid}")
def seller_conv(cid: str, sc: SellerCtx = Depends(seller_ctx), db: Session = Depends(get_db)):
    return _inbox_item(db, _own_conv(db, sc, cid), full=True)


class RespondIn(BaseModel):
    action: str = Field(pattern="^(accept|counter|decline)$")
    price: Decimal | None = Field(default=None, gt=0)
    note: str = Field(default="", max_length=1000)


@seller.post("/conversations/{cid}/respond")
def seller_answer(cid: str, body: RespondIn, sc: SellerCtx = Depends(seller_ctx), db: Session = Depends(get_db)):
    conv = _own_conv(db, sc, cid)
    if body.action == "counter" and body.price is None:
        raise HTTPException(422, "Enter your price")
    try:
        r = seller_respond(db, conv, body.action, body.price, body.note)
    except (ValueError, ServiceError) as e:
        raise HTTPException(409, str(e))
    audit(db, f"seller.{body.action}", "supplier_conversation", conv.id, sc.c.org_id, sc.c.user.id, data={"price": str(body.price) if body.price else None})
    db.commit()
    return {**r, "conversation": _inbox_item(db, conv, full=True)}


class ReplyIn(BaseModel):
    text: str = Field(min_length=1, max_length=2000)


@seller.post("/conversations/{cid}/reply")
def seller_free_reply(cid: str, body: ReplyIn, sc: SellerCtx = Depends(seller_ctx), db: Session = Depends(get_db)):
    """The supplier answers in their own words; we read accept / counter / decline from it. Unclear → 422 and nothing is sent."""
    from ..agents.llm import get_provider
    from ..agents.response_extraction import extract_quotation
    from ..domain import seller_reply
    from ..marketplace_service import reference_price
    conv = _own_conv(db, sc, cid)
    ref = reference_price(db, conv)
    if ref is None:
        raise HTTPException(409, "No product linked to this request")
    try:
        extracted = extract_quotation(body.text, get_provider()).get("unit_price")
    except Exception:  # noqa: BLE001 — the rules below still read the number
        extracted = None
    ask = (db.scalar(select(T.NegotiationEvent).where(T.NegotiationEvent.conversation_id == conv.id).order_by(T.NegotiationEvent.created_at.desc())) or
           T.NegotiationEvent(payload={})).payload or {}
    r = seller_reply.parse(body.text, ref, Decimal(str(extracted)) if extracted else None,
                           Decimal(ask["proposed_unit_price"]) if ask.get("proposed_unit_price") else None)
    if r.action is None:
        raise HTTPException(422, "Couldn't read a price or a clear yes/no. Write e.g. “365 000, 50% prepayment” or “agreed”.")
    try:
        res = seller_respond(db, conv, r.action, r.price, own_words=body.text.strip(), deposit=r.deposit_percent)
    except (ValueError, ServiceError) as e:
        raise HTTPException(409, str(e))
    audit(db, f"seller.reply.{r.action}", "supplier_conversation", conv.id, sc.c.org_id, sc.c.user.id,
          data={"price": str(r.price) if r.price else None, "deposit": str(r.deposit_percent) if r.deposit_percent is not None else None, "why": r.why})
    db.commit()
    return {**res, "understood": {"action": r.action, "price": str(r.price) if r.price else None,
                                  "deposit_percent": str(r.deposit_percent) if r.deposit_percent is not None else None},
            "conversation": _inbox_item(db, conv, full=True)}


# ---------------------------------------------------------------- quick reply templates
DEFAULT_TEMPLATES = {
    "uz": [("Narx tasdiqlandi", "Kelishdik, shu narxda bera olamiz."), ("Oxirgi narx", "Eng yaxshi narximiz: {price}. 50% oldindan to‘lovda."),
           ("Mavjud emas", "Uzr, bu miqdorda hozir mavjud emas.")],
    "ru": [("Цена подтверждена", "Согласны, можем поставить по этой цене."), ("Последняя цена", "Наша лучшая цена: {price} при 50% предоплате."),
           ("Нет в наличии", "К сожалению, такого объёма сейчас нет в наличии.")],
    "en": [("Price confirmed", "Agreed, we can supply at this price."), ("Best price", "Our best price: {price} with 50% prepayment."),
           ("Out of stock", "Sorry, this quantity is not available right now.")],
}


class TemplateIO(BaseModel):
    title: str = Field(min_length=1, max_length=60)
    text: str = Field(min_length=1, max_length=1000)


def _templates(s: T.Supplier, lang: str) -> list[dict]:
    saved = (s.profile or {}).get("templates")
    if saved is not None:
        return saved
    return [{"title": a, "text": b} for a, b in DEFAULT_TEMPLATES.get(lang, DEFAULT_TEMPLATES["uz"])]


@seller.get("/templates", response_model=list[TemplateIO])
def get_templates(sc: SellerCtx = Depends(seller_ctx), db: Session = Depends(get_db)):
    return _templates(sc.supplier, sc.c.user.locale)


@seller.put("/templates", response_model=list[TemplateIO])
def put_templates(body: list[TemplateIO], sc: SellerCtx = Depends(seller_ctx), db: Session = Depends(get_db)):
    if len(body) > 20:
        raise HTTPException(422, "At most 20 templates")
    sc.supplier.profile = {**(sc.supplier.profile or {}), "templates": [t.model_dump() for t in body]}
    db.commit()
    return _templates(sc.supplier, sc.c.user.locale)


@seller.get("/stats")
def seller_stats(sc: SellerCtx = Depends(seller_ctx), db: Session = Depends(get_db)):
    convs = db.scalars(select(T.SupplierConversation).where(T.SupplierConversation.supplier_id == sc.supplier.id)).all()
    won = db.scalar(select(func.count()).select_from(T.Quotation).where(T.Quotation.supplier_id == sc.supplier.id, T.Quotation.status == "selected")) or 0
    db.commit()
    return {"requests": len(convs), "active": sum(1 for c in convs if c.status not in ("declined", "closed")), "won": won,
            "products": db.scalar(select(func.count()).select_from(T.SellerProduct).where(T.SellerProduct.supplier_id == sc.supplier.id,
                                                                                          T.SellerProduct.is_active.is_(True))) or 0}


# ---------------------------------------------------------------- catalog (buyers)
def _active_rows(db):
    return db.execute(select(T.SellerProduct, T.Supplier).join(T.Supplier, T.SellerProduct.supplier_id == T.Supplier.id)
                      .where(T.SellerProduct.is_active.is_(True), T.Supplier.organization_id.is_not(None))).all()


@catalog.get("/recommended")
def recommended(limit: int = 12, c: Ctx = Depends(ctx), db: Session = Depends(get_db)):
    """Sponsored items (clearly labelled) first, then items matching what this buyer usually buys, then newest."""
    rows = _active_rows(db)
    history = " ".join(r.title for r in db.scalars(select(T.ProcurementRequest).where(T.ProcurementRequest.organization_id == c.org_id)
                                                   .order_by(T.ProcurementRequest.created_at.desc()).limit(20)).all()) if c.org_id else ""
    by_id = {str(p.id): (p, s) for p, s in rows}
    relevant = [pid for pid, _, _ in rank_products(history, [], [(pid, product_text(p)) for pid, (p, _) in by_id.items()], threshold=0.3, limit=limit)] if history else []
    sponsored = [str(p.id) for p, _ in rows if p.is_sponsored][:3]
    newest = [str(p.id) for p, _ in sorted(rows, key=lambda r: r[0].created_at or 0, reverse=True)]
    order, seen = [], set()
    for pid in sponsored + relevant + newest:
        if pid not in seen:
            seen.add(pid)
            order.append(pid)
    return [{**_product_out(by_id[pid][0], s=by_id[pid][1], db=db), "for_you": pid in relevant} for pid in order[:limit]]


@catalog.get("/search")
def search(q: str = "", category: str = "", c: Ctx = Depends(ctx), db: Session = Depends(get_db)):
    rows = _active_rows(db)
    if category:
        rows = [r for r in rows if r[0].category.lower() == category.lower()]
    if not q.strip():
        return [_product_out(p, s=s, db=db) for p, s in rows[:60]]
    by_id = {str(p.id): (p, s) for p, s in rows}
    ranked = rank_products(q, [], [(pid, product_text(p)) for pid, (p, _) in by_id.items()], threshold=0.3, limit=60)
    return [_product_out(by_id[pid][0], s=by_id[pid][1], db=db) for pid, _, _ in ranked]


@catalog.get("/categories")
def categories(c: Ctx = Depends(ctx), db: Session = Depends(get_db)):
    rows = db.execute(select(T.SellerProduct.category, func.count()).where(T.SellerProduct.is_active.is_(True), T.SellerProduct.category != "")
                      .group_by(T.SellerProduct.category).order_by(func.count().desc())).all()
    return [{"name": n, "count": k} for n, k in rows]


@catalog.get("/products/{pid}")
def product(pid: str, c: Ctx = Depends(ctx), db: Session = Depends(get_db)):
    try:
        p = db.get(T.SellerProduct, uuid.UUID(pid))
    except ValueError:
        p = None
    if not p or not p.is_active:
        raise HTTPException(404, "Not found")
    s = db.get(T.Supplier, p.supplier_id)
    return {**_product_out(p, s=s, db=db), "seller_about": (s.profile or {}).get("about", "")}


class BuyIn(BaseModel):
    quantity: int = Field(ge=1)
    destination_city: str = Field(min_length=2, max_length=100)
    required_arrival: str | None = None


@catalog.post("/products/{pid}/request")
def request_from_product(pid: str, body: BuyIn, c: Ctx = Depends(buyer), db: Session = Depends(get_db)):
    """Start a procurement for this product. Other matching sellers are invited too, so the buyer still compares."""
    try:
        p = db.get(T.SellerProduct, uuid.UUID(pid))
    except ValueError:
        p = None
    if not p or not p.is_active:
        raise HTTPException(404, "Not found")
    try:
        enforce_active_request_limit(db, c.org_id)
    except ServiceError as e:
        raise HTTPException(e.status, str(e))
    org = db.get(T.Organization, c.org_id)
    text = f"{body.quantity} x {p.title} → {body.destination_city}"
    req = T.ProcurementRequest(organization_id=c.org_id, created_by=c.user.id, title="", original_text=text, language=c.user.locale or "uz",
                               target_currency=org.default_currency, agent_mode=min(3, max_agent_mode(db, c.org_id)),
                               agent_policy={"preferred_product_id": str(p.id)})
    db.add(req)
    db.flush()
    attrs = [SpecAttribute(k.strip().lower().replace(" ", "_"), str(v), "text", None, True, "equals", "buyer") for k, v in (p.attributes or {}).items() if k.strip()]
    brief = BriefDC(product=p.title, quantity=body.quantity, attributes=attrs, destination_city=body.destination_city,
                    destination_country="UZ", required_arrival=body.required_arrival, language=c.user.locale or "uz")
    try:
        save_brief(db, req, brief, "catalog")
    except ValueError as e:
        raise HTTPException(422, str(e))
    unit = price_for_qty(catalog_of(p), body.quantity)
    db.add(T.ChatMessage(organization_id=c.org_id, request_id=req.id, role="assistant",
                         content=f"«{p.title}» uchun so‘rov tayyor. Katalog narxi {body.quantity} dona uchun {unit} {p.currency}/dona. "
                                 "Tasdiqlasangiz, shu sotuvchi va boshqa mos sotuvchilar bilan avtomatik savdolashuv boshlanadi."))
    db.commit()
    return {"id": str(req.id)}


# ---------------------------------------------------------------- Telegram linking
@me_router.post("/telegram-link")
def telegram_link(c: Ctx = Depends(ctx), db: Session = Depends(get_db)):
    code = secrets.token_urlsafe(9)[:12]
    u = db.get(T.User, c.user.id)
    u.telegram_link_code = code
    db.commit()
    bot = os.getenv("TELEGRAM_BOT_USERNAME", "")
    return {"code": code, "url": f"https://t.me/{bot}?start={code}" if bot else None, "configured": bool(os.getenv("TELEGRAM_BOT_TOKEN"))}


@me_router.get("/notifications")
def my_notifications(c: Ctx = Depends(ctx), db: Session = Depends(get_db)):
    if not c.org_id:
        return []
    rows = db.scalars(select(T.Notification).where(T.Notification.organization_id == c.org_id).order_by(T.Notification.created_at.desc()).limit(30)).all()
    return [{"id": str(n.id), "kind": n.kind, "text": n.text, "link": n.link, "read": n.read, "at": n.created_at.isoformat() if n.created_at else None} for n in rows]
