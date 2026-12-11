"""Intake agent: free text → a complete deal spec + hard limits, asking only for what is missing.

Builds on the uz/ru/en parser in app/agents/understanding.py (which handles product, quantity, units, attributes,
city and deadline). This module adds the price limit ("qopiga 380 000 soʻmgacha", "до 380 000 сум за мешок",
"up to $26 per bag", "budget 70 mln") and the list of missing fields the agent should ask about.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

from ..domain.specs import ProcurementBrief

REQUIRED = ("product", "quantity", "destination_city", "required_arrival", "max_price")

_NUM = r"(\d{1,3}(?:[  .,]\d{3})+|\d+(?:[.,]\d+)?)"
_SCALE = r"(?:\s*(mln|млн|million|m\b|ming|тыс|k\b|thousand))?"
_CUR = r"\s*(soʻm|so'm|so‘m|sum|сум|uzs|usd|\$|eur|€|rub|руб|kzt|тенге|cny|юан)?"
_CAP_BEFORE = r"(?:gacha|до|up to|upto|max(?:imum)?|не дороже|не более|no more than|budget|бюджет|byudjet|koʻpi bilan|ko'pi bilan)"
_CAP_AFTER = r"(?:gacha|dan oshmasin|maksimum)"
_PER_UNIT = re.compile(
    r"(qopiga|donasiga|tonnasiga|kilosiga|metriga|litriga|birligiga|za\s|за\s(?:мешок|штуку|тонну|кг|метр|литр|единицу|шт)|per\s(?:bag|unit|piece|pc|ton|tonne|kg|meter|litre)|/\s*(?:qop|dona|bag|unit|шт|мешок|kg|кг|t|т))",
    re.I,
)
_CURRENCY = {"soʻm": "UZS", "so'm": "UZS", "so‘m": "UZS", "sum": "UZS", "сум": "UZS", "uzs": "UZS", "usd": "USD", "$": "USD", "eur": "EUR",
             "€": "EUR", "rub": "RUB", "руб": "RUB", "kzt": "KZT", "тенге": "KZT", "cny": "CNY", "юан": "CNY"}
_SCALES = {"mln": 10**6, "млн": 10**6, "million": 10**6, "m": 10**6, "ming": 1000, "тыс": 1000, "k": 1000, "thousand": 1000}


@dataclass
class PriceLimit:
    amount: Decimal
    currency: str
    per_unit: bool


def _num(s: str) -> Decimal | None:
    s = s.replace(" ", " ").strip()
    if re.fullmatch(r"\d{1,3}(?:[ .,]\d{3})+", s):
        s = re.sub(r"[ .,]", "", s)
    else:
        s = s.replace(",", ".")
    try:
        return Decimal(s)
    except InvalidOperation:
        return None


def parse_price_limit(text: str, default_currency: str = "UZS") -> PriceLimit | None:
    """The buyer's ceiling, if the text states one. Only amounts next to a cap word count ("up to", "gacha", "до"…),
    so quantities like "200 qop" or "50 kg" are never mistaken for a price."""
    low = text.lower()
    pats = [
        re.compile(_CAP_BEFORE + r"[^\d$€]{0,24}([$€])?\s*" + _NUM + _SCALE + _CUR, re.I),
        re.compile(r"([$€])?\s*" + _NUM + _SCALE + _CUR + r"\s*" + _CAP_AFTER, re.I),
    ]
    for pat in pats:
        for m in pat.finditer(low):
            sym, num, scale, cur = m.group(1), m.group(2), m.group(3), m.group(4)
            amount = _num(num)
            if amount is None or amount <= 0:
                continue
            if scale:
                amount *= _SCALES.get(scale.strip(), 1)
            currency = _CURRENCY.get((cur or sym or "").strip(), None)
            if currency is None and amount < 1000 and not sym:
                continue  # "10 kun gacha" — a small bare number next to "gacha" is not a price
            window = low[max(0, m.start() - 30): m.end() + 30]
            per_unit = bool(_PER_UNIT.search(window)) and not re.search(r"budget|бюджет|byudjet|jami|итого|total", window)
            return PriceLimit(amount, currency or default_currency, per_unit)
    return None


def unit_cap(limit: PriceLimit | None, quantity: int) -> Decimal | None:
    if limit is None:
        return None
    if limit.per_unit or quantity <= 0:
        return limit.amount
    return (limit.amount / Decimal(quantity)).quantize(Decimal("0.01"))


def missing(brief: ProcurementBrief, max_unit_price) -> list[str]:
    out = []
    if not brief.product:
        out.append("product")
    if brief.quantity <= 1 and "QUANTITY NOT YET CONFIRMED" in brief.additional_conditions:
        out.append("quantity")
    if not brief.destination_city:
        out.append("destination_city")
    if not brief.required_arrival:
        out.append("required_arrival")
    if max_unit_price is None:
        out.append("max_price")
    return out


QUESTIONS = {
    "quantity": {"uz": "Qancha kerak (miqdori va birligi)?", "ru": "Сколько нужно (количество и единица)?", "en": "How much do you need (quantity and unit)?"},
    "destination_city": {"uz": "Qaysi shaharga yetkazish kerak?", "ru": "В какой город доставить?", "en": "Which city should it be delivered to?"},
    "required_arrival": {"uz": "Qaysi muddatgacha kerak?", "ru": "К какому сроку нужно?", "en": "By when do you need it?"},
    "max_price": {"uz": "Bir birlik uchun eng koʻpi bilan qancha toʻlaysiz?", "ru": "Какая максимальная цена за единицу?", "en": "What is the most you'll pay per unit?"},
    "product": {"uz": "Aynan qaysi mahsulot kerak?", "ru": "Какой именно товар нужен?", "en": "Which product exactly?"},
}

CHIPS = {
    "required_arrival": {"uz": ["3 kun ichida", "1 hafta ichida", "2 hafta ichida"], "ru": ["За 3 дня", "За неделю", "За 2 недели"],
                         "en": ["Within 3 days", "Within a week", "Within 2 weeks"]},
    "destination_city": {"uz": ["Toshkent", "Samarqand", "Fargʻona"], "ru": ["Ташкент", "Самарканд", "Фергана"], "en": ["Tashkent", "Samarkand", "Fergana"]},
}


def ask(fields: list[str], lang: str) -> tuple[str, list[str]]:
    lang = lang if lang in ("uz", "ru", "en") else "uz"
    qs = [QUESTIONS[f][lang] for f in fields if f in QUESTIONS]
    chips = CHIPS.get(fields[0], {}).get(lang, []) if len(fields) == 1 else []
    return " ".join(qs), chips


# ---------------- answers the agent remembers ----------------
_UZ_PER = {"bag": "qopiga", "pcs": "donasiga", "kg": "kilosiga", "t": "tonnasiga"}
_AGAIN = {"uz": "avvalgidek", "ru": "как в прошлый раз", "en": "as last time"}


def memory_chips(fields: list[str], row: dict | None, lang: str) -> list[str]:
    """One-tap answers from the buyer's last deal for the same product. Each chip is a sentence the parser
    understands, so tapping it is exactly like typing it."""
    from . import texts

    if not row:
        return []
    lang = lang if lang in ("uz", "ru", "en") else "uz"
    unit = row.get("unit") or "pcs"
    again = _AGAIN[lang]
    out = []
    if "max_price" in fields and row.get("last_cap"):
        cur = (row.get("cap_currency") or "UZS").upper()
        amt = texts.money(row["last_cap"], cur, lang)
        out.append({"uz": f"{_UZ_PER.get(unit, 'donasiga')} {amt}gacha ({again})",
                    "ru": f"до {amt} за {texts.per(unit, 'ru')} ({again})",
                    "en": f"up to {amt} per {texts.per(unit, 'en')} ({again})"}[lang])
    if "destination_city" in fields and row.get("city"):
        c = texts.city(row["city"], lang)
        out.append({"uz": f"{c}ga", "ru": f"в {c}", "en": f"to {c}"}[lang])
    if "quantity" in fields and row.get("last_quantity"):
        out.append(f"{row['last_quantity']} {texts.unit(unit, lang)}")
    return out[:3]
