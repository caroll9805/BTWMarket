"""Quotation Analysis Agent — extract structured quote fields from untrusted supplier messages.

The LLM (if configured) only EXTRACTS values as strings. Numbers are parsed by Decimal; nothing the
supplier writes can trigger an action. Fraud and injection signals are attached to the result.
"""
from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation

from ..domain.risk import scan_message_for_fraud
from .guard import UNTRUSTED_RULE, detect_injection, wrap_untrusted
from .llm import LLMProvider, LLMUnavailable
from .prompts import EXTRACTION as EXTRACTION_PROMPT

SYSTEM = EXTRACTION_PROMPT + "\n" + UNTRUSTED_RULE
SCHEMA = {"unit_price": "string|null", "currency": "ISO4217|null", "moq": "string|null", "available_quantity": "string|null",
          "production_lead_time_days": "string|null", "shipping_time_days": "string|null", "shipping_cost": "string|null",
          "incoterm": "EXW|FCA|FOB|CFR|CIF|CPT|CIP|DAP|DPU|DDP|null", "payment_terms": "string|null",
          "validity_days": "string|null", "deposit_percent": "string|null", "supplier_type": "manufacturer|distributor|wholesaler|trading_company|unknown",
          "accepted_requirements": ["string"], "rejected_requirements": ["string"], "alternatives_offered": ["string"],
          "additional_costs": ["string"]}

CURRENCY_SIGNS = {"$": "USD", "usd": "USD", "€": "EUR", "eur": "EUR", "¥": "CNY", "cny": "CNY", "rmb": "CNY", "yuan": "CNY",
                  "tl": "TRY", "try": "TRY", "₺": "TRY", "uzs": "UZS", "сум": "UZS", "rub": "RUB", "₽": "RUB"}
INCOTERMS = ["EXW", "FCA", "FOB", "CFR", "CIF", "CPT", "CIP", "DAP", "DPU", "DDP"]


def _dec(s):
    if s in (None, ""):
        return None
    try:
        return Decimal(str(s).replace(",", "").strip())
    except InvalidOperation:
        return None


PRICE_PATS = [
    r"(?:unit price|price per (?:unit|piece|pc|pcs)|price|цена за (?:единицу|шт\.?|штуку)|цена|单价|价格|birim fiyat[ıi]?|fiyat)[^\d$€¥₺\n]{0,20}([$€¥₺])?\s*([\d]+(?:[.,]\d+)?)\s*(usd|eur|cny|rmb|try|tl|uzs|rub|долл|руб|元|美元)?",
    r"([$€¥₺])\s*([\d]+(?:[.,]\d+)?)\s*(?:/|per)\s*(?:pc|pcs|piece|unit)",
]
CUR_WORDS = {"долл": "USD", "руб": "RUB", "元": "CNY", "美元": "USD"}


def _num(s):
    return s.replace(",", ".") if s and s.count(",") == 1 and "." not in s else (s or "").replace(",", "")


def heuristic_extract(text: str) -> dict:
    low = text.lower()
    out = {k: None for k in SCHEMA}
    out.update({"accepted_requirements": [], "rejected_requirements": [], "alternatives_offered": [], "additional_costs": []})
    for pat in PRICE_PATS:
        m = re.search(pat, low)
        if m:
            g = m.groups()
            out["unit_price"] = _num(g[1].rstrip("."))
            sym = g[0] or (g[2] if len(g) > 2 else None)
            out["currency"] = CURRENCY_SIGNS.get(sym) or CUR_WORDS.get(sym) if sym else None
            break
    if out["unit_price"] is None:
        m = re.search(r"([\d]+(?:[.,]\d+)?)\s*(usd|eur|cny|rmb|try|uzs|долл\w*|美元|元)\s*(?:per|/|a|за|每)\s*(?:pc|pcs|piece|unit|шт|件|个|adet)", low)
        if m:
            out["unit_price"] = _num(m.group(1))
            out["currency"] = CURRENCY_SIGNS.get(m.group(2)) or CUR_WORDS.get(m.group(2)[:4]) or CUR_WORDS.get(m.group(2))
    if not out["currency"]:
        for word, cur in (("usd", "USD"), ("eur", "EUR"), ("rmb", "CNY"), ("cny", "CNY"), ("美元", "USD"), ("人民币", "CNY")):
            if word in low:
                out["currency"] = cur
                break
    m = re.search(r"(?:moq|minimum order(?: quantity)?|min\.? order|минимальн\w* (?:заказ|партия|объ[её]м)|起订量|最小起订|minimum sipariş(?: miktarı)?)[^\d]{0,15}([\d][\d,\s]*)", low)
    if m:
        out["moq"] = re.sub(r"[,\s]", "", m.group(1))
    m = re.search(r"(?:lead time|production(?: time)?|срок производства|производств\w*|生产(?:周期|时间)?|交期|üretim(?: süresi)?)[^\d]{0,20}(\d+)\s*(?:-\s*\d+\s*)?(?:days|working days|дн|день|天|gün)", low)
    if m:
        out["production_lead_time_days"] = m.group(1)
    m = re.search(r"(?:shipping|delivery|transit|доставк\w*|运输|海运|空运|nakliye|teslimat)(?: time)?[^\d$]{0,20}(\d+)\s*(?:-\s*\d+\s*)?(?:days|дн|день|天|gün)", low)
    if m:
        out["shipping_time_days"] = m.group(1)
    m = re.search(r"(?:shipping cost|freight(?: cost)?|стоимость доставки|运费|nakliye (?:ücreti|bedeli))[^\d$€]{0,15}([$€])?\s*([\d.,]+)", low)
    if m:
        out["shipping_cost"] = _num(m.group(2).rstrip("."))
    for term in INCOTERMS:
        if re.search(rf"\b{term.lower()}\b", low):
            out["incoterm"] = term
            break
    m = re.search(r"(?:payment terms?|payment|условия оплаты|оплата|付款方式|付款|ödeme(?: koşulları)?)[:：\s]+([^\n.。]{3,60})", low)
    if m:
        out["payment_terms"] = m.group(1).strip()
    m = re.search(r"(\d{1,3})\s*%\s*(?:t/t\s*)?(?:deposit|advance|prepayment|предоплат|аванс|定金|预付|peşin|avans)", low) or \
        re.search(r"(?:deposit|advance|prepayment|предоплата|аванс|定金|预付|peşinat|avans)[^\d]{0,10}(\d{1,3})\s*%", low) or \
        re.search(r"%\s*(\d{1,3})\s*(?:peşin|avans|deposit|advance)", low)
    if m:
        out["deposit_percent"] = m.group(1)
    m = re.search(r"(?:valid (?:for )?|действительн\w* (?:в течение )?|有效期\s*|geçerli(?:lik)?\s*)(\d+)\s*(?:days|дн|天|gün)", low)
    if m:
        out["validity_days"] = m.group(1)
    if re.search(r"\b(we are (the |a )?(manufacturer|factory)|our factory|own factory)\b|(мы производител|наш завод|собственное производство)|(我们是(工厂|生产厂家)|自有工厂)|(üreticiyiz|fabrikamız)", low):
        out["supplier_type"] = "manufacturer"
    elif re.search(r"\b(distributor|trading company|we trade)\b|(дистрибьютор|торговая компания)|(贸易公司|经销商)|(distribütör|ticaret şirketi)", low):
        out["supplier_type"] = "distributor"
    else:
        out["supplier_type"] = "unknown"
    return out


def extract_quotation(message: str, llm: LLMProvider) -> dict:
    flags_injection = detect_injection(message)
    flags_fraud = scan_message_for_fraud(message)
    extractor = "llm"
    try:
        data = llm.complete_json(SYSTEM, wrap_untrusted(message), SCHEMA)
    except LLMUnavailable:
        data, extractor = heuristic_extract(message), "heuristic"
    except Exception as exc:
        data, extractor = heuristic_extract(message), f"heuristic (llm error: {type(exc).__name__})"
    # Validate & normalise — strings only become numbers through Decimal.
    norm = {
        "unit_price": _dec(data.get("unit_price")),
        "currency": (data.get("currency") or "").upper() or None,
        "moq": _dec(data.get("moq")),
        "available_quantity": _dec(data.get("available_quantity")),
        "production_lead_time_days": _dec(data.get("production_lead_time_days")),
        "shipping_time_days": _dec(data.get("shipping_time_days")),
        "shipping_cost": _dec(data.get("shipping_cost")),
        "incoterm": data.get("incoterm") if data.get("incoterm") in INCOTERMS else None,
        "payment_terms": data.get("payment_terms"),
        "validity_days": _dec(data.get("validity_days")),
        "deposit_percent": _dec(data.get("deposit_percent")),
        "supplier_type": data.get("supplier_type") or "unknown",
        "accepted_requirements": data.get("accepted_requirements") or [],
        "rejected_requirements": data.get("rejected_requirements") or [],
        "alternatives_offered": data.get("alternatives_offered") or [],
        "additional_costs": data.get("additional_costs") or [],
    }
    if norm["currency"] and len(norm["currency"]) != 3:
        norm["currency"] = None
    missing = [k for k in ("unit_price", "currency", "moq", "production_lead_time_days", "incoterm", "payment_terms") if norm[k] in (None, "")]
    return {"fields": norm, "missing": missing, "injection_flags": flags_injection, "fraud_flags": flags_fraud, "extractor": extractor}
