"""BTWMarket Telegram bot service:  python -m app.telegram_bot

- Delivers notifications (new requests, offers that need a decision, questions for buyers).
- Lets sellers answer the buyer's agent with one tap: accept / counter (type a price) / decline.
- Buyers talk to the agent here: any text starts (or answers) a deal; the agent's chips and the Approve button work as on the web.
Long-polling: works on a laptop or server without a public HTTPS address.
"""
from __future__ import annotations

import logging
import time
import uuid
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from .core import engine
from .integrations.base import IntegrationUnavailable
from .integrations.telegram import TelegramBot
from .marketplace_service import seller_respond
from .models import tables as T

log = logging.getLogger("btw.telegram")

HELP = ("BTWMarket bot.\n\nHisobingizni ulash uchun saytda Profil → «Telegram’ni ulash» tugmasini bosing.\n"
        "Sotuvchilar shu yerda so‘rovlarni oladi va bir tugma bilan javob beradi.")


def flush_notifications(db: Session, bot: TelegramBot) -> int:
    sent = 0
    for n in db.scalars(select(T.Notification).where(T.Notification.telegram_sent.is_(False)).order_by(T.Notification.created_at).limit(50)).all():
        chats = db.scalars(select(T.User.telegram_chat_id).join(T.OrganizationMember, T.OrganizationMember.user_id == T.User.id)
                           .where(T.OrganizationMember.organization_id == n.organization_id, T.User.telegram_chat_id.is_not(None))).all()
        for chat in chats:
            try:
                bot.send(chat, n.text, n.buttons or None, n.link)
                sent += 1
            except Exception:  # noqa: BLE001 — one bad chat must not block others
                log.exception("send failed")
        n.telegram_sent = True  # also marks notifications for orgs without Telegram, so they are not retried forever
    db.commit()
    return sent


def _seller_conv(db, user: T.User, cid: str):
    try:
        conv = db.get(T.SupplierConversation, uuid.UUID(cid))
    except ValueError:
        return None
    if not conv:
        return None
    s = db.get(T.Supplier, conv.supplier_id)
    member = db.scalar(select(T.OrganizationMember).where(T.OrganizationMember.user_id == user.id,
                                                          T.OrganizationMember.organization_id == s.organization_id))
    return conv if member else None


BUYER_TXT = {
    "denied": {"uz": "Tasdiqlash huquqi faqat egasi, admin yoki tasdiqlovchida.", "ru": "Подтверждать могут только владелец, админ или утверждающий.",
               "en": "Only owners, admins or approvers can approve."},
    "stale": {"uz": "Bu taklif endi dolzarb emas.", "ru": "Это предложение уже неактуально.", "en": "This offer is no longer current."},
    "ok": {"uz": "Tasdiqlandi", "ru": "Подтверждено", "en": "Approved"},
}


def _member(db, user: T.User, org_id):
    return db.scalar(select(T.OrganizationMember).where(T.OrganizationMember.user_id == user.id, T.OrganizationMember.organization_id == org_id))


def _buyer_deal(db, user: T.User, rid: str):
    try:
        req = db.get(T.ProcurementRequest, uuid.UUID(rid))
    except ValueError:
        return None, None
    if not req or not req.deal_stage:
        return None, None
    m = _member(db, user, req.organization_id)
    return (req, m) if m else (None, None)


def _buyer_org(db, user: T.User):
    return db.scalar(select(T.OrganizationMember).join(T.Organization, T.Organization.id == T.OrganizationMember.organization_id)
                     .where(T.OrganizationMember.user_id == user.id, T.Organization.kind == "buyer"))


def handle_buyer_callback(db: Session, bot: TelegramBot, cq: dict, user: T.User, action: str, rest: str) -> None:
    from .agent import orchestrator as O
    rid, _, idx = rest.partition(":")
    req, m = _buyer_deal(db, user, rid)
    if not req:
        bot.answer_callback(cq["id"], "Ruxsat yo‘q yoki bitim topilmadi")
        return
    lang = req.language if req.language in ("uz", "ru", "en") else "uz"
    if action == "chip":
        chips = O.last_chips(db, req)
        if not idx.isdigit() or int(idx) >= len(chips):
            bot.answer_callback(cq["id"], BUYER_TXT["stale"][lang])
            return
        bot.answer_callback(cq["id"])
        O.buyer_message(db, req, user.id, chips[int(idx)])
    else:  # apv: the buyer's one tap; same role rule as POST /api/deals/{id}/approve
        if m.role not in ("owner", "admin", "approver"):
            bot.answer_callback(cq["id"], BUYER_TXT["denied"][lang])
            return
        best = O.recommended(db, req)
        if not best or (req.deal_stage or "") not in ("awaiting_approval", "offers_ready"):
            bot.answer_callback(cq["id"], BUYER_TXT["stale"][lang])
            return
        O.approve(db, req, user.id, best)
        bot.answer_callback(cq["id"], BUYER_TXT["ok"][lang])
    db.commit()
    O.flush_pending(req.id)


def handle_buyer_text(db: Session, bot: TelegramBot, user: T.User, text: str) -> bool:
    """Free text from a linked buyer: answers the open intake question, or starts a new deal. /new always starts fresh."""
    from .agent import orchestrator as O
    m = _buyer_org(db, user)
    if not m:
        return False
    fresh = text.startswith("/new")
    text = text[4:].strip() if fresh else text
    if not text:
        bot.send(user.telegram_chat_id, "Nima xarid qilmoqchisiz? Masalan: 200 qop 1-nav un, Toshkentga 15-dekabrgacha, qopi 350 ming so‘mgacha")
        return True
    open_deal = None if fresh else db.scalar(
        select(T.ProcurementRequest).where(T.ProcurementRequest.organization_id == m.organization_id, T.ProcurementRequest.created_by == user.id,
                                           T.ProcurementRequest.deal_stage == "clarifying").order_by(T.ProcurementRequest.created_at.desc()))
    if open_deal:
        O.buyer_message(db, open_deal, user.id, text)
        rid = open_deal.id
    else:
        from .services import ServiceError, enforce_active_request_limit
        try:
            enforce_active_request_limit(db, m.organization_id)
        except ServiceError as e:
            bot.send(user.telegram_chat_id, str(e))
            return True
        rid = O.start_deal(db, m.organization_id, user.id, text).id
    db.commit()
    O.flush_pending(rid)
    return True


MEDIA_TXT = {
    "voice_off": {"uz": "Ovozli xabarni tushunish hali sozlanmagan. Iltimos, matn bilan yozing.",
                  "ru": "Распознавание голоса пока не настроено. Пожалуйста, напишите текстом.",
                  "en": "Voice recognition isn't set up yet. Please type your request."},
    "photo_off": {"uz": "Rasmni tanish hali sozlanmagan. Mahsulotni bir qatorda yozib bering.",
                  "ru": "Распознавание фото пока не настроено. Опишите товар одной строкой.",
                  "en": "Photo recognition isn't set up yet. Describe the item in one line."},
    "heard": {"uz": "🎙 Eshitdim: «{t}»", "ru": "🎙 Услышал: «{t}»", "en": "🎙 Heard: “{t}”"},
    "seen": {"uz": "📷 Rasmda: «{t}»", "ru": "📷 На фото: «{t}»", "en": "📷 In the photo: “{t}”"},
    "list": {"uz": "📄 Ro‘yxatdan {n} ta bitim ochildi. Har biri bo‘yicha alohida xabar beraman.",
             "ru": "📄 По списку открыто сделок: {n}. По каждой напишу отдельно.",
             "en": "📄 Opened {n} deals from the list. I'll report on each one separately."},
    "list_bad": {"uz": "Faylda mahsulot qatorlari topilmadi. Ustunlar: mahsulot, miqdor, birlik.",
                 "ru": "В файле не нашлось строк с товарами. Колонки: товар, количество, ед.",
                 "en": "No product rows in this file. Columns: product, quantity, unit."},
}


def _lang_of(user: T.User) -> str:
    return user.locale if user.locale in ("uz", "ru", "en") else "uz"


def handle_buyer_media(db: Session, bot: TelegramBot, user: T.User, msg: dict, caption: str) -> str:
    """Voice → text, photo → a request sentence, Excel/CSV → one deal per row. Returns text to handle as typed, or ""."""
    from .agent import orchestrator as O
    from .agent.files import is_spreadsheet, rows_to_requests
    from .integrations.speech import get_stt
    from .integrations.vision import get_vision

    lang = _lang_of(user)
    T_ = lambda k, **kw: MEDIA_TXT[k][lang].format(**kw)  # noqa: E731
    try:
        if "voice" in msg or "audio" in msg:
            f = msg.get("voice") or msg.get("audio")
            data, path = bot.download(f["file_id"])
            text = get_stt().transcribe(data, path.rsplit("/", 1)[-1] or "voice.ogg", lang)
            bot.send(user.telegram_chat_id, T_("heard", t=text))
            return f"{text} {caption}".strip()
        if "photo" in msg:
            data, _ = bot.download(msg["photo"][-1]["file_id"])  # the largest size
            text = get_vision().describe_purchase(data, "image/jpeg", lang)
            bot.send(user.telegram_chat_id, T_("seen", t=text))
            return f"{text}. {caption}".strip(". ") if caption else text
        doc = msg.get("document") or {}
        if is_spreadsheet(doc.get("file_name") or "", doc.get("mime_type")):
            data, _ = bot.download(doc["file_id"])
            lines = rows_to_requests(data, doc.get("file_name") or "list.csv", lang)
            if not lines:
                bot.send(user.telegram_chat_id, T_("list_bad"))
                return ""
            m = _buyer_org(db, user)
            from .services import ServiceError, enforce_active_request_limit
            n = 0
            for line in lines[:20]:
                try:
                    enforce_active_request_limit(db, m.organization_id)
                except ServiceError as e:
                    bot.send(user.telegram_chat_id, str(e))
                    break
                rid = O.start_deal(db, m.organization_id, user.id, line).id
                db.commit()
                O.flush_pending(rid)
                n += 1
            bot.send(user.telegram_chat_id, T_("list", n=n))
            return ""
    except IntegrationUnavailable:
        bot.send(user.telegram_chat_id, T_("voice_off" if ("voice" in msg or "audio" in msg) else "photo_off"))
        return ""
    except RuntimeError as e:  # file too large / Telegram download error
        bot.send(user.telegram_chat_id, str(e))
        return ""
    return caption


def _waiting_seller_conv(db: Session, user: T.User):
    """The supplier's most recent conversation that waits for their answer, if any."""
    org_ids = db.scalars(select(T.OrganizationMember.organization_id).where(T.OrganizationMember.user_id == user.id)).all()
    if not org_ids:
        return None
    return db.scalar(select(T.SupplierConversation).join(T.Supplier, T.Supplier.id == T.SupplierConversation.supplier_id)
                     .where(T.Supplier.organization_id.in_(org_ids), T.SupplierConversation.status == "awaiting_supplier")
                     .order_by(T.SupplierConversation.last_outbound_at.desc().nullslast()))


def seller_free_text(db: Session, bot: TelegramBot, user: T.User, conv: T.SupplierConversation, text: str, counter_only: bool = False) -> None:
    from .domain import seller_reply
    from .marketplace_service import reference_price
    from .negotiation_service import current_quote
    ref = reference_price(db, conv)
    if ref is None:
        bot.send(user.telegram_chat_id, HELP)
        return
    ask = db.scalar(select(T.NegotiationEvent).where(T.NegotiationEvent.conversation_id == conv.id).order_by(T.NegotiationEvent.created_at.desc()))
    ask_p = (ask.payload or {}).get("proposed_unit_price") if ask else None
    r = seller_reply.parse(text, ref, None, Decimal(ask_p) if ask_p else None)
    if counter_only and r.price is None:
        r = seller_reply.SellerReply(None)
    if r.action is None:
        bot.send(user.telegram_chat_id, "Narxni yoki javobni tushunmadim. Masalan: «365 000, 50% oldindan» yoki «kelishdik» yoki «mavjud emas».")
        return
    res = seller_respond(db, conv, r.action, r.price, own_words=text.strip(), deposit=r.deposit_percent)
    q = current_quote(db, conv)
    what = {"accept": "Qabul qilindi", "counter": f"Narxingiz yuborildi: {r.price} {q.currency if q else ''}".strip(), "decline": "Rad etildi"}[r.action]
    bot.send(user.telegram_chat_id, f"{what}. Holat: {res['status']}.")


def handle_update(db: Session, bot: TelegramBot, u: dict):
    if "callback_query" in u:
        cq = u["callback_query"]
        chat = str(cq["message"]["chat"]["id"])
        user = db.scalar(select(T.User).where(T.User.telegram_chat_id == chat))
        action, _, cid = (cq.get("data") or "").partition(":")
        if user and action in ("chip", "apv"):
            handle_buyer_callback(db, bot, cq, user, action, cid)
            return
        conv = _seller_conv(db, user, cid) if user else None
        if not conv:
            bot.answer_callback(cq["id"], "Ruxsat yo‘q yoki so‘rov topilmadi")
            return
        if action == "acc":
            r = seller_respond(db, conv, "accept")
            db.commit()
            bot.answer_callback(cq["id"], "Qabul qilindi")
            bot.send(chat, f"Qabul qilindi. Holat: {r['status']}.")
        elif action == "dec":
            seller_respond(db, conv, "decline")
            db.commit()
            bot.answer_callback(cq["id"], "Rad etildi")
        elif action == "cnt":
            user.telegram_state = f"cnt:{conv.id}"
            db.commit()
            bot.answer_callback(cq["id"])
            bot.send(chat, "1 dona uchun narxingizni yozing (masalan: 2.15)")
        return
    msg = u.get("message") or {}
    chat = str(msg.get("chat", {}).get("id", ""))
    text = (msg.get("text") or msg.get("caption") or "").strip()
    if chat and any(k in msg for k in ("voice", "audio", "photo", "document")):
        user = db.scalar(select(T.User).where(T.User.telegram_chat_id == chat))
        if user and _buyer_org(db, user):
            text = handle_buyer_media(db, bot, user, msg, text)
            if not text:
                return
    if not chat or not text:
        return
    if text.startswith("/start"):
        code = text.split(maxsplit=1)[1].strip() if " " in text else ""
        user = db.scalar(select(T.User).where(T.User.telegram_link_code == code)) if code else None
        if user:
            user.telegram_chat_id, user.telegram_link_code = chat, None
            db.commit()
            bot.send(chat, f"Hisobingiz ulandi: {user.email}. Yangi so‘rov va takliflar shu yerga keladi.")
        else:
            bot.send(chat, HELP)
        return
    user = db.scalar(select(T.User).where(T.User.telegram_chat_id == chat))
    if user and (user.telegram_state or "").startswith("cnt:"):
        conv = _seller_conv(db, user, user.telegram_state[4:])
        user.telegram_state = None
        if conv:
            seller_free_text(db, bot, user, conv, text, counter_only=True)
        db.commit()
        return
    if user and not _buyer_org(db, user):
        conv = _waiting_seller_conv(db, user)
        if conv:  # a supplier answering in their own words ("365 mingdan, 50% oldindan", "согласны", "нет в наличии")
            seller_free_text(db, bot, user, conv, text)
            db.commit()
            return
    if user and handle_buyer_text(db, bot, user, text):
        return
    bot.send(chat, HELP)


def main():
    logging.basicConfig(level=logging.INFO)
    try:
        bot = TelegramBot()
    except IntegrationUnavailable as e:
        log.warning("%s — Telegram bot disabled. Sleeping.", e)
        while True:
            time.sleep(3600)
    offset = None
    while True:
        try:
            with Session(engine()) as db:
                flush_notifications(db, bot)
            for u in bot.updates(offset, timeout=20):
                offset = u["update_id"] + 1
                with Session(engine()) as db:
                    try:
                        handle_update(db, bot, u)
                    except Exception:  # noqa: BLE001
                        db.rollback()
                        log.exception("update failed")
        except Exception:  # noqa: BLE001 — network hiccups: wait and retry
            log.exception("telegram loop error")
            time.sleep(5)


if __name__ == "__main__":
    main()
