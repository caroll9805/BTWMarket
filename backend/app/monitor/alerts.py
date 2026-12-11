"""Plain-language alert text (uz / ru / en) and delivery to Telegram and email.

The facts behind an alert are computed by the analytics; the LLM only phrases them. Its output must be
valid JSON of the right shape and may not introduce any number that is not in the facts. Otherwise the
deterministic templates are used. Delivery failures are recorded and never break the pipeline.
"""
from __future__ import annotations

import logging
import os
import re
from datetime import datetime, timezone

from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..agents.llm import NoLLM, get_provider
from ..integrations.base import IntegrationUnavailable
from ..models import tables as T
from .catalog import PRODUCT_BY_SLUG, REGION_BY_CODE

log = logging.getLogger("monitor.alerts")

RU_LOC = {"UZ-QR": "в Каракалпакстане", "UZ-NW": "в Навои", "UZ-TK": "в Ташкенте", "UZ-TO": "в Ташкентской области",
          "UZ-NG": "в Намангане", "UZ-AN": "в Андижане", "UZ-XO": "в Хорезме", "UZ-BU": "в Бухаре", "UZ-SA": "в Самарканде",
          "UZ-JI": "в Джизаке", "UZ-SI": "в Сырдарьинской области", "UZ-FA": "в Фергане", "UZ-QA": "в Кашкадарьинской области",
          "UZ-SU": "в Сурхандарьинской области"}


def uz_loc(code: str) -> str:
    n = REGION_BY_CODE[code].name_uz
    if n.endswith("shahri"):
        return n[:-1] + "ida"
    if n.endswith("viloyati"):
        return n[:-1] + "ida"
    return n + "da"


def _pname(slug: str, lang: str) -> str:
    p = PRODUCT_BY_SLUG[slug]
    size = f"{p.size_value:g} {'kg' if p.size_unit == 'kg' else 'l' if p.size_unit == 'l' else 'dona'}"
    if lang == "ru":
        size = size.replace("kg", "кг").replace(" l", " л").replace("dona", "шт")
        base = p.name_ru
    elif lang == "en":
        size = size.replace("dona", "pcs")
        base = p.name_en
    else:
        base = p.name_uz
    if p.size_unit == "pcs" or p.size_value == 1:
        return base
    if ", " in base:
        head, tail = base.split(", ", 1)
        return f"{head} ({tail}, {size})"
    return f"{base} ({size})"


def _lc(s: str) -> str:
    """Lower-case the first letter only, keeping codes like M400 intact inside a sentence."""
    return s[:1].lower() + s[1:]


def _pct(v: float) -> str:
    return f"{abs(v):.0f}" if abs(v) >= 10 else f"{abs(v):.1f}".replace(".0", "")


def template(kind: str, f: dict) -> dict:
    """f: product, region, change_pct, days, sellers, claimed, real, gap, seller_name."""
    s, r = f["product"], f.get("region")
    P = {lang: _pname(s, lang) for lang in ("uz", "ru", "en")}
    if kind in ("price_spike", "coordinated"):
        up = f["change_pct"] >= 0
        ch, d = _pct(f["change_pct"]), f["days"]
        t = {
            "title_uz": f"{P['uz']} — {REGION_BY_CODE[r].name_uz}: {'+' if up else '−'}{ch}% {d} kunda",
            "title_ru": f"{P['ru']} — {REGION_BY_CODE[r].name_ru}: {'+' if up else '−'}{ch}% за {d} дн.",
            "title_en": f"{P['en']} — {REGION_BY_CODE[r].name_en}: {'+' if up else '−'}{ch}% in {d} days",
            "summary_uz": f"{uz_loc(r)} {_lc(P['uz'])} {d} kun ichida {ch}% {'qimmatladi' if up else 'arzonladi'}.",
            "summary_ru": f"{P['ru']} {RU_LOC[r]} {'подорожал(а)' if up else 'подешевел(а)'} на {ch}% за {d} дн.",
            "summary_en": f"{P['en']} {'rose' if up else 'fell'} {ch}% in {REGION_BY_CODE[r].name_en} in {d} days.",
        }
        if kind == "coordinated":
            n, sc = f["sellers"], f.get("sellers_change")
            if sc:
                t["summary_uz"] += f" {n} ta sotuvchi narxni bir vaqtda oʻrtacha {_pct(sc)}% oshirdi."
                t["summary_ru"] += f" {n} продавца(ов) одновременно подняли цену в среднем на {_pct(sc)}%."
                t["summary_en"] += f" {n} sellers raised prices at the same time, by {_pct(sc)}% on average."
            else:
                t["summary_uz"] += f" {n} ta sotuvchi narxni bir vaqtda oshirdi."
                t["summary_ru"] += f" {n} продавца(ов) подняли цену одновременно."
                t["summary_en"] += f" {n} sellers raised prices at the same time."
            for k in ("title_uz", "title_ru", "title_en"):
                t[k] += {"title_uz": f" · {n} sotuvchi", "title_ru": f" · {n} продавца", "title_en": f" · {n} sellers"}[k]
        else:
            ex = _pct(f.get("excess_pct", f["change_pct"]))
            t["summary_uz"] += f" Bu mavsumiy kutilgan darajadan {ex}% yuqori."
            t["summary_ru"] += f" Это на {ex}% выше ожидаемого сезонного уровня."
            t["summary_en"] += f" That is {ex}% above the expected seasonal level."
        return t
    if kind == "seller_outlier":
        g, name = _pct(f["gap"]), f["seller_name"]
        return {
            "title_uz": f"{P['uz']} — {name}: bozordan {g}% yuqori",
            "title_ru": f"{P['ru']} — {name}: на {g}% выше рынка",
            "title_en": f"{P['en']} — {name}: {g}% above market",
            "summary_uz": f"{uz_loc(r)} «{name}» {_lc(P['uz'])}ni hudud medianasidan {g}% qimmat sotmoqda.",
            "summary_ru": f"«{name}» {RU_LOC[r]} продаёт {_lc(P['ru'])} на {g}% дороже медианы региона.",
            "summary_en": f"“{name}” in {REGION_BY_CODE[r].name_en} sells {_lc(P['en'])} {g}% above the regional median.",
        }
    if kind == "fake_discount":
        c, name = _pct(f["claimed"]), f["seller_name"]
        real = f["real"]
        real_uz = f"aslida narx {_pct(-real)}% qimmat" if real < 0 else f"haqiqiy chegirma atigi {_pct(real)}%"
        real_ru = f"фактически цена на {_pct(-real)}% выше обычной" if real < 0 else f"реальная скидка лишь {_pct(real)}%"
        real_en = f"the price is actually {_pct(-real)}% above normal" if real < 0 else f"the real discount is only {_pct(real)}%"
        raised = _pct(f["raised"])
        return {
            "title_uz": f"Soxta chegirma: {P['uz']} — {name}",
            "title_ru": f"Фиктивная скидка: {P['ru']} — {name}",
            "title_en": f"Fake discount: {P['en']} — {name}",
            "summary_uz": f"«{name}» −{c}% chegirma eʼlon qildi, lekin undan oldin narxni {raised}% oshirgan; {real_uz}.",
            "summary_ru": f"«{name}» объявил скидку −{c}%, но перед этим поднял цену на {raised}%; {real_ru}.",
            "summary_en": f"“{name}” advertises −{c}%, but raised the price {raised}% just before; {real_en}.",
        }
    if kind == "regional_gap":
        g = f["gap"]
        hi = g > 0
        return {
            "title_uz": f"{P['uz']} — {REGION_BY_CODE[r].name_uz}: milliy darajadan {'+' if hi else '−'}{_pct(g)}%",
            "title_ru": f"{P['ru']} — {REGION_BY_CODE[r].name_ru}: {'+' if hi else '−'}{_pct(g)}% к среднему по стране",
            "title_en": f"{P['en']} — {REGION_BY_CODE[r].name_en}: {'+' if hi else '−'}{_pct(g)}% vs national",
            "summary_uz": f"{uz_loc(r)} {_lc(P['uz'])} milliy medianadan {_pct(g)}% {'qimmat' if hi else 'arzon'}.",
            "summary_ru": f"{P['ru']} {RU_LOC[r]} на {_pct(g)}% {'дороже' if hi else 'дешевле'} медианы по стране.",
            "summary_en": f"{P['en']} in {REGION_BY_CODE[r].name_en} is {_pct(g)}% {'above' if hi else 'below'} the national median.",
        }
    raise ValueError(kind)


class AlertText(BaseModel):
    title_uz: str = Field(max_length=300)
    title_ru: str = Field(max_length=300)
    title_en: str = Field(max_length=300)
    summary_uz: str = Field(max_length=1200)
    summary_ru: str = Field(max_length=1200)
    summary_en: str = Field(max_length=1200)


_NUMS = re.compile(r"\d+(?:[.,]\d+)?")


def _numbers(text: str) -> set[str]:
    return {n.replace(",", ".").rstrip("0").rstrip(".") if "." in n.replace(",", ".") else n for n in _NUMS.findall(text)}


SYSTEM = ("You write short alerts for price regulators (Uzbekistan Competition Committee). "
          "Use only the facts given. Do not add numbers, causes, names or accusations that are not in the facts. "
          "Neutral, factual tone. One or two sentences per language. Uzbek must be Latin script.")


def write(kind: str, facts: dict) -> tuple[dict, str]:
    """Returns (texts, written_by)."""
    base = template(kind, facts)
    provider = get_provider()
    if isinstance(provider, NoLLM) or os.getenv("MONITOR_LLM_ALERTS", "true").lower() != "true":
        return base, "template"
    try:
        raw = provider.complete_json(SYSTEM, f"Alert type: {kind}\nFacts: {facts}\nReference wording: {base}", {k: "string" for k in base})
        out = AlertText.model_validate(raw).model_dump()
    except (ValidationError, ValueError, Exception):  # noqa: BLE001 — any failure → template
        return base, "template"
    allowed = _numbers(" ".join(map(str, base.values())) + " " + " ".join(map(str, facts.values())))
    for v in out.values():
        if not _numbers(v) <= allowed:
            log.warning("LLM alert introduced numbers not in the facts; using template")
            return base, "template"
    return out, f"llm:{provider.name}"


# ---------------- delivery ----------------
def notify(db: Session, case) -> list[str]:
    channels: list[str] = []
    if case.severity not in ("critical", "warning"):
        return channels
    app_url = os.getenv("APP_URL", "http://localhost:3000").rstrip("/")
    link = f"{app_url}/monitor/cases/{case.id}"
    icon = "🔴" if case.severity == "critical" else "🟠"
    text = f"{icon} BTWMarket Monitor #MON-{case.number:04d}\n{case.title_uz}\n\n{case.summary_uz}\n\n{case.summary_ru}\n\n{link}"
    chat_ids = {c.strip() for c in os.getenv("MONITOR_TELEGRAM_CHAT_IDS", "").split(",") if c.strip()}
    chat_ids |= {u.telegram_chat_id for u in db.scalars(select(T.User).where(T.User.platform_role == "regulator", T.User.telegram_chat_id.is_not(None)))}
    if chat_ids:
        try:
            from ..integrations.telegram import TelegramBot

            bot = TelegramBot()
            for cid in chat_ids:
                bot.send(cid, text, url=link if link.startswith("https://") else None)
            channels.append(f"telegram:{len(chat_ids)}")
        except IntegrationUnavailable:
            pass
        except Exception as e:  # noqa: BLE001
            log.warning("telegram alert failed: %s", e)
    emails = [e.strip() for e in os.getenv("MONITOR_ALERT_EMAILS", "").split(",") if e.strip()]
    if emails:
        try:
            from ..integrations.messaging import EmailChannel

            ch = EmailChannel()
            for to in emails:
                ch.send(to, f"[MON-{case.number:04d}] {case.title_ru}", text, f"MON-{case.number:04d}")
            channels.append(f"email:{len(emails)}")
        except IntegrationUnavailable:
            pass
        except Exception as e:  # noqa: BLE001
            log.warning("email alert failed: %s", e)
    if channels:
        case.notified_at = datetime.now(timezone.utc)
        case.notified_channels = channels
    return channels
