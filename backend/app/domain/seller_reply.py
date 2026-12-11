"""A supplier's own words → accept / counter / decline, for replies typed in the cabinet or in Telegram.

Suppliers answer the way they talk ("365 mingdan bera olamiz, 50% oldindan", "согласны", "this size is out of stock").
The quotation extractor reads the numbers (LLM if configured, else rules); this module only decides what the reply
means. Nothing in the text can trigger an action other than these three, and a price is accepted only if it is a
plausible unit price for this conversation (within 0.3×–3× of the current one) — otherwise the supplier is asked.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

DECLINE = re.compile(
    r"\b(yo['ʻ‘’]?q|mavjud emas|qolmagan|bera olmaymiz|rad etamiz|uzr|нет в наличии|не можем|отказ\w*|не сможем|закончил\w*|"
    r"no stock|out of stock|can(?:no|')t|cannot|decline|not available|unable)\b", re.I)
ACCEPT = re.compile(
    r"\b(roziman|rozimiz|rozi|kelishdik|mayli|bo['ʻ‘’]?ladi|qabul|tasdiqlayman|согласн\w*|договорились|принимаем|подтверждаю|"
    r"идёт|идет|ok|okay|agree\w*|accept\w*|deal|confirmed?)\b", re.I)
_MULT = {"ming": 1000, "тыс": 1000, "k": 1000, "mln": 1_000_000, "million": 1_000_000, "млн": 1_000_000}
_NUM = re.compile(r"(\d{1,3}(?:[  ]\d{3})+|\d+(?:[.,]\d+)?)\s*(ming|тыс\w*|k\b|mln|million|млн)?", re.I)
_DEPOSIT = re.compile(r"(\d{1,3})\s*%")


@dataclass
class SellerReply:
    action: str | None  # accept | counter | decline | None (not understood)
    price: Decimal | None = None
    deposit_percent: Decimal | None = None
    why: str = ""


def _numbers(text: str) -> list[Decimal]:
    out = []
    for m in _NUM.finditer(text):
        raw = m.group(1).replace(" ", "").replace(" ", "")
        if m.end() < len(text) and text[m.end():m.end() + 2].lstrip().startswith("%"):
            continue  # a percentage, not a price
        raw = raw.replace(",", ".") if raw.count(",") == 1 and "." not in raw else raw.replace(",", "")
        try:
            v = Decimal(raw)
        except InvalidOperation:
            continue
        mult = next((k for k in _MULT if (m.group(2) or "").lower().startswith(k)), None)
        out.append(v * _MULT[mult] if mult else v)
    return out


def parse(text: str, current_price: Decimal, extracted_price: Decimal | None = None, buyer_ask: Decimal | None = None) -> SellerReply:
    t = (text or "").strip()
    dep = _DEPOSIT.search(t)
    deposit = Decimal(dep.group(1)) if dep and Decimal(dep.group(1)) <= 100 else None
    lo, hi = current_price * Decimal("0.3"), current_price * 3
    price = extracted_price if extracted_price and lo <= extracted_price <= hi else None
    if price is None:
        cands = [n for n in _numbers(t) if lo <= n <= hi]
        price = min(cands, key=lambda n: abs(n - current_price)) if cands else None
    if DECLINE.search(t) and not price:
        return SellerReply("decline", None, deposit, "decline words, no price")
    if price is not None:
        if buyer_ask is not None and price == buyer_ask:
            return SellerReply("accept", price, deposit, "agreed to the buyer's price")
        return SellerReply("counter", price, deposit, "price in reply")
    if ACCEPT.search(t):
        return SellerReply("accept", None, deposit, "agreement words, no new price")
    return SellerReply(None, None, deposit, "no price, no clear yes or no")
