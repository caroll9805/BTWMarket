"""Procurement Understanding Agent + Clarification Agent.

Uses the configured LLM when available; otherwise a deterministic heuristic parser so the platform
still works (with lower extraction quality — clearly labelled `extractor: heuristic`).
"""
from __future__ import annotations

import re
from datetime import date, timedelta

from ..domain.specs import ProcurementBrief, SpecAttribute
from .llm import LLMProvider, LLMUnavailable
from .prompts import UNDERSTANDING as UNDERSTANDING_PROMPT

CITIES = {
    "tashkent": "Tashkent", "toshkent": "Tashkent", "ташкент": "Tashkent", "тошкент": "Tashkent",
    "samarkand": "Samarkand", "samarqand": "Samarkand", "самарканд": "Samarkand", "самарқанд": "Samarkand",
    "bukhara": "Bukhara", "buxoro": "Bukhara", "бухар": "Bukhara", "бухоро": "Bukhara",
    "andijan": "Andijan", "andijon": "Andijan", "андижан": "Andijan", "андижон": "Andijan",
    "namangan": "Namangan", "наманган": "Namangan", "fergana": "Fergana", "farg'ona": "Fergana", "fargona": "Fergana", "фергана": "Fergana",
    "фарғона": "Fergana", "navoi": "Navoiy", "navoiy": "Navoiy", "навои": "Navoiy", "qarshi": "Qarshi", "карши": "Qarshi",
    "termez": "Termez", "termiz": "Termez", "термез": "Termez", "nukus": "Nukus", "нукус": "Nukus", "urgench": "Urgench",
    "urganch": "Urgench", "ургенч": "Urgench", "jizzakh": "Jizzakh", "jizzax": "Jizzakh", "джизак": "Jizzakh",
    "gulistan": "Gulistan", "guliston": "Gulistan", "гулистан": "Gulistan", "kokand": "Kokand", "qo'qon": "Kokand", "коканд": "Kokand",
}
# Units that count what is being bought (vs. measurements that describe one unit, like "50 kg" per bag).
COUNT_UNITS = {
    "qop": "bag", "qoplar": "bag", "мешок": "bag", "мешка": "bag", "мешков": "bag", "bags": "bag", "bag": "bag", "sacks": "bag",
    "dona": "pcs", "ta": "pcs", "шт": "pcs", "штук": "pcs", "штуки": "pcs", "pcs": "pcs", "pieces": "pcs", "units": "pcs", "unit": "pcs",
    "quti": "box", "коробок": "box", "коробки": "box", "boxes": "box", "cartons": "box",
    "tonna": "t", "tonn": "t", "тонн": "t", "тонны": "t", "тонна": "t", "tons": "t", "tonnes": "t", "t": "t",
    "metr": "m", "метров": "m", "метра": "m", "metres": "m", "meters": "m", "m": "m", "pogon": "m",
    "m2": "m2", "m²": "m2", "кв.м": "m2", "kv.m": "m2", "sqm": "m2",
    "litr": "l", "литров": "l", "литра": "l", "liters": "l", "litres": "l",
    "juft": "pair", "пар": "pair", "pairs": "pair",
}
# Mass counts what is bought only when nothing else does: "300 kg shakar" (300 kg), but "200 qop un, 50 kg" (50 kg per bag).
MASS_UNITS = {"kg": "kg", "кг": "kg", "kilogram": "kg", "kilogramm": "kg", "килограмм": "kg", "килограммов": "kg", "kilos": "kg"}
FILLER = re.compile(r"^(?:menga|bizga|iltimos|please|i\s+need|we\s+need|need|нужно|нужна|нужен|нужны|мне|нам|требуется|купить)\b[\s,:]*", re.I)
GRADE_WORDS = [(r"\boliy nav\b|\bв\s*/\s*с\b|\bвысш\w* сорт\w*\b|\bpremium\b", "oliy nav"),
               (r"\b1[-\s]?(?:nav|сорт)\b|\bпервого сорта\b|\bfirst grade\b", "1-nav")]
COUNTRIES = {"china": "CN", "turkey": "TR", "türkiye": "TR", "india": "IN", "germany": "DE", "poland": "PL",
             "italy": "IT", "uae": "AE", "russia": "RU", "китай": "CN", "турция": "TR", "xitoy": "CN", "turkiya": "TR"}
UNIT_KEYS = {"pages": "page_count", "page": "page_count", "листов": "page_count", "страниц": "page_count", "varaq": "page_count",
             "ml": "capacity_ml", "мл": "capacity_ml", "gsm": "paper_weight_gsm", "g/m2": "paper_weight_gsm",
             "mm": "size_mm", "cm": "size_cm", "kg": "weight_kg", "l": "capacity_l"}

SYSTEM = UNDERSTANDING_PROMPT
SCHEMA = {
    "language": "uz|ru|en", "product": "string", "quantity": "integer", "quantity_unit": "string",
    "attributes": [{"key": "snake_case", "value": "string", "type": "text|number|boolean|enum|list", "unit": "string|null",
                    "mandatory": "bool", "match_kind": "equals|min|max|contains"}],
    "destination_city": "string|null", "destination_country": "ISO2", "required_arrival": "YYYY-MM-DD|null",
    "budget_amount": "string|null", "budget_currency": "ISO4217|null", "preferred_origins": ["ISO2"],
    "customization": "string|null", "packaging": "string|null", "certifications": ["string"],
    "additional_conditions": ["string"], "clarification_questions": ["string"],
}


def detect_language(text: str) -> str:
    if re.search(r"[а-яё]", text.lower()):
        return "ru"
    if re.search(r"\b(kerak|dona|yetkazib|ichida|sifatli|bilan|uchun|qog'oz|qop|nav|tonna|metr|kun)\b", text.lower()):
        return "uz"
    return "en"


def _num(x: str) -> float:
    return float(re.sub(r"[\s\u00a0\u202f]", "", x).replace(",", "."))


def _count_quantity(t: str):
    """A number followed by a counting unit (qop, dona, шт, tonna, metr…). Returns (qty, unit, span)."""
    best = mass = None
    for m in re.finditer(r"(?<![\w.,])(\d{1,3}(?:[\s\u00a0\u202f,]\d{3})+|\d+(?:[.,]\d+)?)\s*([a-zа-яё'²./]+)", t, re.I):
        unit = m.group(2).lower().rstrip(".")
        if unit not in COUNT_UNITS and unit not in MASS_UNITS:
            continue
        raw = m.group(1)
        # "1,000" / "1 000" are thousands; "2,5" is a decimal
        val = _num(raw.replace(",", "")) if re.fullmatch(r"\d{1,3}(?:[,\s\u00a0\u202f]\d{3})+", raw) else _num(raw)
        if unit in MASS_UNITS:
            mass = mass or (int(round(val)) if val >= 1 else None, "kg", m.span())
            continue
        cand = (int(round(val)) if val >= 1 else None, COUNT_UNITS[unit], m.span())
        if COUNT_UNITS[unit] in ("bag", "pcs", "box"):
            return cand  # explicit counts win over measures
        best = best or cand
    return best or mass or (None, None, None)


def _strip_need(x: str) -> str:
    return re.sub(r"\b(kerak|need(?:ed)?|нужн\w*)\b.*$", "", x, flags=re.I).strip(" -–—")


def _product_phrase(t: str, qty_span):
    """Text before the first number / comma, without filler words ("Мне нужна", "menga … kerak")."""
    head = re.split(r"[\n,;:.]|(?<!\w)\d", t, maxsplit=1)[0]
    head = head.strip()
    while FILLER.match(head):  # "Мне нужна …" → strip both words
        head = FILLER.sub("", head, count=1).strip()
    head = _strip_need(head)
    if len(head) >= 2:
        return head
    if qty_span:  # "300 qop un kerak" → the words after the counted unit
        tail = re.split(r"[\n,;:.]", t[qty_span[1]:], maxsplit=1)[0].strip()
        return _strip_need(tail) or None
    return None


def _inline_attributes(t: str, qty_span) -> list:
    low = t.lower()
    out, seen = [], set()

    def add(key, val, typ="text", unit=None):
        if key not in seen:
            seen.add(key)
            out.append({"key": key, "value": val, "type": typ, "unit": unit, "mandatory": True, "match_kind": "equals", "source": "ai_extracted"})

    for pat, grade in GRADE_WORDS:
        if re.search(pat, low):
            add("grade", grade)
            break
    if m := re.search(r"(?:\b|^)(?:m|м|пц)\s*-?\s*(300|400|500|550)\b", low):
        add("cement_grade", "M" + m.group(1))
    for m in re.finditer(r"(\d+(?:[.,]\d+)?)\s*(kg|кг|g|гр|l|л|ml|мл|litr)\b", low):
        if qty_span and m.start() >= qty_span[0] and m.end() <= qty_span[1]:
            continue
        unit = {"кг": "kg", "гр": "g", "л": "l", "мл": "ml", "litr": "l"}.get(m.group(2), m.group(2))
        add({"kg": "weight_kg", "g": "weight_g", "l": "capacity_l", "ml": "capacity_ml"}[unit], m.group(1).replace(",", "."), "number", unit)
    if m := re.search(r"(\d{2,4})\s*[x×х*]\s*(\d{2,4})(?:\s*[x×х*]\s*(\d{2,4}))?", low):
        add("size", "×".join(g for g in m.groups() if g))
    if m := re.search(r"(\d+(?:[.,]\d+)?)\s*(?:w|вт)\b", low):
        add("power_w", m.group(1), "number", "W")
    if m := re.search(r"(\d{2,4})\s*(?:g/m2|g/m²|г/м²|г/м2|gsm)", low):
        add("density_gsm", m.group(1), "number", "g/m²")
    if m := re.search(r"\b(\d{4})\s*k\b", low):
        add("color_temperature", m.group(1) + "K")
    return out


def heuristic_extract(text: str, today: date) -> dict:
    t = text.strip()
    low = t.lower()
    lang = detect_language(t)
    qty, unit, span = _count_quantity(t)
    product = _product_phrase(t, span) if qty else None
    if not qty:  # English-style "1,000 notebooks" / "Нужно 500 кружек"
        m = re.search(r"(\d[\d,\s]*)\s*(?:units?|pcs|pieces|шт\.?|dona|ta)?\s+(?:of\s+)?([^\n:,.\-]+)", t, re.I)
        if m:
            qty = int(re.sub(r"[,\s]", "", m.group(1)))
            product = m.group(2).strip()
            unit = "pcs"
            span = m.span(1)
    dest = next((v for k, v in CITIES.items() if k in low), None)
    days = None
    for pat in [r"within\s+(\d+)\s+days", r"(\d+)\s+kun(?:\s+ichida|da)?\b", r"(?:за|в течение)\s+(\d+)\s+(?:дн|день)", r"in\s+(\d+)\s+days"]:
        dm = re.search(pat, low)
        if dm:
            days = int(dm.group(1))
            break
    if days is None:
        if re.search(r"bir hafta|за неделю|в течение недели|within a week|haftada", low):
            days = 7
        elif re.search(r"bir oy|за месяц|в течение месяца|within a month", low):
            days = 30
    budget = re.search(r"(?:budget|бюджет|byudjet)[^\d$€]*([$€])?\s*([\d,.]+)\s*(usd|eur|uzs|сум|so'm)?", low)
    budget_amount = budget.group(2).replace(",", "") if budget else None
    budget_currency = None
    if budget:
        sym = budget.group(1) or budget.group(3) or ""
        budget_currency = {"$": "USD", "€": "EUR", "usd": "USD", "eur": "EUR", "uzs": "UZS", "сум": "UZS", "so'm": "UZS"}.get(sym, "USD")
    origins = sorted({v for k, v in COUNTRIES.items() if re.search(rf"\b{k}\b", low)})

    attrs, seen = [], set()
    for line in re.findall(r"^\s*[-•*]\s*(.+)$", t, re.M):
        line = line.strip().rstrip(".")
        l = line.lower()
        if any(k in l for k in CITIES) or re.search(r"\b(arrive|deliver|days|cheapest|find)\b", l):
            continue
        um = re.match(r"(\d+(?:[.,]\d+)?)\s*([a-zа-я/0-9]+)", l)
        if um and um.group(2) in UNIT_KEYS:
            key, val, typ, u = UNIT_KEYS[um.group(2)], um.group(1).replace(",", "."), "number", um.group(2)
        elif ":" in line:
            k, v = line.split(":", 1)
            key, val, typ, u = re.sub(r"\W+", "_", k.strip().lower()).strip("_"), v.strip(), "text", None
        else:
            key, val, typ, u = "requirement_" + re.sub(r"\W+", "_", l)[:40].strip("_"), line, "text", None
        if key in seen or not key:
            continue
        seen.add(key)
        attrs.append({"key": key, "value": val, "type": typ, "unit": u, "mandatory": True, "match_kind": "equals", "source": "ai_extracted"})
    if not attrs:  # one-line requests: pick up grade, pack size, dimensions, power, density
        attrs = _inline_attributes(t, span)
    if product:
        # "office chairs to Bukhara within 30 days" → "office chairs"
        product = re.split(r"\s+(?:to|within|delivered|delivery|доставк\w*|до|с доставкой)\b", product, maxsplit=1, flags=re.I)[0].strip()
        product = re.sub(r"^(?:of|из)\s+", "", product, flags=re.I) or product  # "200 bags of premium flour" → "premium flour"
        product = product[:1].upper() + product[1:]
    return {
        "language": lang, "product": product or t[:80], "quantity": qty or 0, "quantity_unit": unit or "pcs",
        "attributes": attrs, "destination_city": dest, "destination_country": "UZ",
        "required_arrival": (today + timedelta(days=days)).isoformat() if days else None,
        "budget_amount": budget_amount, "budget_currency": budget_currency, "preferred_origins": origins,
        "customization": None, "packaging": None, "certifications": [], "additional_conditions": [],
        "clarification_questions": [],
    }


QUESTIONS = {
    "quantity": {"en": "How many units do you need?", "ru": "Какое количество вам нужно?", "uz": "Qancha miqdor kerak?"},
    "destination_city": {"en": "Which city should the goods be delivered to?", "ru": "В какой город доставить товар?", "uz": "Tovar qaysi shaharga yetkazilishi kerak?"},
    "required_arrival": {"en": "By what date must the goods arrive?", "ru": "К какой дате товар должен прибыть?", "uz": "Tovar qaysi sanagacha yetib kelishi kerak?"},
    "specs": {"en": "Please describe the key specifications (material, size, quality, etc.).", "ru": "Опишите ключевые характеристики (материал, размер, качество и т.д.).", "uz": "Asosiy xususiyatlarini yozing (material, o'lcham, sifat va h.k.)."},
}


def clarification_questions(brief: ProcurementBrief, llm_questions: list[str] | None = None) -> list[str]:
    lang = brief.language if brief.language in ("en", "ru", "uz") else "en"
    qs = []
    if not brief.quantity:
        qs.append(QUESTIONS["quantity"][lang])
    for f in brief.missing_fields():
        qs.append(QUESTIONS[f][lang])
    if not brief.attributes:
        qs.append(QUESTIONS["specs"][lang])
    for q in llm_questions or []:
        if q not in qs and len(qs) < 5:
            qs.append(q)
    return qs


def _coerce(data: dict) -> ProcurementBrief:
    attrs = []
    for a in data.get("attributes") or []:
        attrs.append(SpecAttribute(
            key=str(a.get("key", "")).strip(), value=a.get("value"), type=a.get("type") or "text", unit=a.get("unit"),
            mandatory=bool(a.get("mandatory", True)), match_kind=a.get("match_kind") or "equals", source="ai_extracted"))
    qty = data.get("quantity") or 0
    try:
        qty = int(str(qty).replace(",", ""))
    except ValueError:
        qty = 0
    brief = ProcurementBrief(
        product=str(data.get("product") or "").strip(), quantity=max(qty, 0), attributes=attrs,
        quantity_unit=data.get("quantity_unit") or "pcs", destination_city=data.get("destination_city"),
        destination_country=(data.get("destination_country") or "UZ").upper()[:2], required_arrival=data.get("required_arrival"),
        budget_amount=data.get("budget_amount"), budget_currency=data.get("budget_currency"),
        preferred_origins=list(data.get("preferred_origins") or []), customization=data.get("customization"),
        packaging=data.get("packaging"), certifications=list(data.get("certifications") or []),
        additional_conditions=list(data.get("additional_conditions") or []), language=data.get("language") or "en",
    )
    valid = []
    for a in brief.attributes:  # drop invalid attributes rather than crash on LLM noise
        try:
            valid.append(a.validate())
        except Exception:
            pass
    brief.attributes = valid
    return brief


CANON_UNITS = {"pcs", "bag", "box", "t", "kg", "m", "m2", "l", "pair"}


def norm_unit(u) -> str | None:
    u = str(u or "").strip().lower().rstrip(".")
    if u in CANON_UNITS:
        return u
    return COUNT_UNITS.get(u) or MASS_UNITS.get(u) or {"piece": "pcs", "ton": "t", "liter": "l", "litre": "l", "meter": "m",
                                                       "metre": "m", "box": "box"}.get(u)


def _respell(product: str, text: str) -> str:
    """Keep the buyer's spelling: an LLM may 'correct' bug'doy to bug'day. Each word not in the buyer's text is
    replaced by the closest word that is."""
    import difflib
    norm = lambda w: re.sub(r"[ʻʼ’‘`´']", "'", w.lower())  # noqa: E731
    said = {norm(w): w for w in re.findall(r"[\wʻʼ’‘`´']+", text)}
    out = []
    for w in product.split():
        if norm(w) in said or len(w) < 4:
            out.append(w)
            continue
        close = difflib.get_close_matches(norm(w), list(said), n=1, cutoff=0.8)
        out.append(said[close[0]] if close else w)
    return " ".join(out)


def _reconcile(data: dict, h: dict, text: str = "") -> dict:
    """Trust the deterministic parser for what it reads unambiguously: the counting unit ("200 qop" is 200 bags, not
    200 pieces) and the quantity when the LLM missed it. LLMs often default the unit to "pcs"."""
    data = dict(data)
    unit = norm_unit(data.get("quantity_unit"))
    h_unit = h.get("quantity_unit") if h.get("quantity") else None
    if h_unit and (unit is None or (unit == "pcs" and h_unit != "pcs")):
        unit = h_unit
    data["quantity_unit"] = unit or "pcs"
    if not data.get("quantity") and h.get("quantity"):
        data["quantity"] = h["quantity"]
    if not str(data.get("product") or "").strip() and h.get("product"):
        data["product"] = h["product"]
    elif text:
        data["product"] = _respell(str(data["product"]), text)
    return data


def understand(text: str, llm: LLMProvider, today: date | None = None) -> dict:
    today = today or date.today()
    extractor = "llm"
    try:
        data = llm.complete_json(SYSTEM.format(today=today.isoformat()), text, SCHEMA)
    except LLMUnavailable:
        data, extractor = heuristic_extract(text, today), "heuristic"
    except Exception as exc:  # provider error → degrade gracefully, report it
        data, extractor = heuristic_extract(text, today), f"heuristic (llm error: {type(exc).__name__})"
    if extractor == "llm":
        data = _reconcile(data, heuristic_extract(text, today), text)
    brief = _coerce(data)
    return {"brief": brief, "questions": clarification_questions(brief, data.get("clarification_questions")), "extractor": extractor}
