"""Supplier reply understanding: classify the reply, detect the supplier's language, and answer the
supplier's questions from the approved brief where possible. Anything the brief cannot answer (or that
is confidential) becomes a question for the buyer — the agent never invents an answer.
"""
from __future__ import annotations

import re

from ..domain.specs import ProcurementBrief

KINDS = ("quotation", "question", "declined", "out_of_office", "alternative_offered", "acknowledgement")

PATTERNS = {
    "declined": [r"\b(cannot|can't|unable to|not able to|no longer|do not produce|don't produce|out of stock|regret)\b",
                 r"(не можем|не производим|нет в наличии|к сожалению,? не)", r"(无法|不能|不生产|没有库存|抱歉)",
                 r"(yapamıyoruz|üretmiyoruz|stokta yok|maalesef)"],
    "out_of_office": [r"(out of (the )?office|on (annual )?leave|on vacation|holiday until|auto-?reply)",
                      r"(в отпуске|автоответ|вне офиса)", r"(休假|自动回复|不在办公室)", r"(izindeyim|otomatik yanıt|ofis dışında)"],
    "alternative_offered": [r"\b(instead|alternative|similar model|we can offer .{0,30}(other|different))\b",
                            r"(вместо|альтернатив|аналог)", r"(替代|类似款|代替)", r"(alternatif|yerine|benzer model)"],
    "question": [r"\?", r"\b(please (send|provide|confirm|advise|let us know)|could you (send|provide|confirm)|kindly (send|provide|confirm))\b",
                 r"(уточните|пришлите|сообщите|подскажите)", r"(请问|请提供|请告知|请确认)", r"(lütfen (gönderin|bildirin|teyit))"],
}

LANG_HINTS = [("zh", r"[一-鿿]"), ("ru", r"[а-яё]"), ("tr", r"[ğış]|\b(teşekkür|fiyat|adet|sipariş)\b")]


def detect_language(text: str) -> str:
    low = (text or "").lower()
    for lang, pat in LANG_HINTS:
        if re.search(pat, low):
            return lang
    return "en"


def classify(text: str, has_price: bool) -> list[str]:
    low = (text or "").lower()
    kinds = ["quotation"] if has_price else []
    for kind, pats in PATTERNS.items():
        if any(re.search(p, low) for p in pats):
            kinds.append(kind)
    if not kinds:
        kinds.append("acknowledgement")
    return kinds


def split_questions(text: str) -> list[str]:
    sentences = re.split(r"(?<=[?？。.!])\s+|\n+", text or "")
    out = []
    for s in sentences:
        s = s.strip()
        if not s:
            continue
        if any(re.search(p, s.lower()) for p in PATTERNS["question"]):
            out.append(s)
    return out


# question topic → keywords (all languages)
TOPICS = {
    "quantity": r"(quantity|qty|how many|количеств|сколько|数量|多少|miktar|kaç adet)",
    "destination": r"(destination|deliver(y)? (to|address)|which port|address|port of|куда|адрес|доставк|目的地|地址|港口|teslimat|adres|liman)",
    "deadline": r"(when do you need|deadline|delivery date|required date|срок|когда нужно|к какой дате|交货期|什么时候|ne zaman|teslim tarihi)",
    "customization": r"(logo|artwork|design file|print(ing)?|макет|логотип|печать|图案|印刷|logo dosyası|baskı)",
    "packaging": r"(packag|carton|упаковк|коробк|包装|纸箱|ambalaj|koli)",
    "certifications": r"(certif|сертификат|证书|认证|sertifika)",
    "budget": r"(budget|target price|your price|best price you|бюджет|целевая цена|ваша цена|预算|目标价|bütçe|hedef fiyat)",
    "sample": r"(sample|образец|样品|numune)",
}


def answer_questions(questions: list[str], brief: ProcurementBrief) -> tuple[list[str], list[str]]:
    """Return (answers to send, questions that need the buyer)."""
    answers, escalate = [], []
    for q in questions:
        low = q.lower()
        matched = [t for t, p in TOPICS.items() if re.search(p, low)]
        # spec attribute mentioned by name?
        attr_hits = [a for a in brief.attributes if a.key.replace("_", " ") in low or a.key in low]
        if not matched and not attr_hits:
            escalate.append(q)
            continue
        parts, unanswered = [], False
        for t in matched:
            if t == "quantity":
                parts.append(f"Quantity: {brief.quantity} {brief.quantity_unit}.")
            elif t == "destination":
                parts.append(f"Delivery to: {brief.destination_city or '-'}, {brief.destination_country}." if brief.destination_city else "")
                unanswered |= not brief.destination_city
            elif t == "deadline":
                parts.append(f"Required arrival: {brief.required_arrival}." if brief.required_arrival else "")
                unanswered |= not brief.required_arrival
            elif t == "customization":
                if brief.customization:
                    parts.append(f"Customization: {brief.customization}.")
                unanswered = True  # artwork files must come from the buyer
            elif t == "packaging":
                parts.append(f"Packaging: {brief.packaging}." if brief.packaging else "")
                unanswered |= not brief.packaging
            elif t == "certifications":
                parts.append(f"Required certifications: {', '.join(brief.certifications)}." if brief.certifications else "")
                unanswered |= not brief.certifications
            elif t == "budget":
                parts.append("We would like to receive your best price for the stated quantity and specification.")
            elif t == "sample":
                unanswered = True
        for a in attr_hits:
            parts.append(f"{a.key.replace('_', ' ').capitalize()}: {a.value}{(' ' + a.unit) if a.unit else ''}.")
        parts = [p for p in parts if p]
        if parts:
            answers.append(" ".join(parts))
        if unanswered:
            escalate.append(q)
    return answers, escalate
