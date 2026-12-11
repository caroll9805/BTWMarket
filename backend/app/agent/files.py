"""Excel / CSV purchase lists → one request sentence per row (bulk requests).

Columns are found by their header in Uzbek, Russian or English; without a header the first three columns are read
as product, quantity, unit. Each sentence is exactly what a buyer would type, so it goes through the same intake
(and the same guardrails) as a typed request.
"""
from __future__ import annotations

import csv
import io
import re
from decimal import Decimal, InvalidOperation

HEADERS = {
    "product": ("product", "item", "name", "description", "goods", "товар", "наименование", "продукт", "номенклатура", "mahsulot", "nomi",
                "tovar", "nomlanishi"),
    "quantity": ("qty", "quantity", "amount", "count", "кол-во", "количество", "кол", "miqdor", "miqdori", "soni", "son"),
    "unit": ("unit", "uom", "ед", "ед.", "ед.изм", "ед. изм.", "единица", "birlik", "o'lchov", "olchov"),
    "price": ("max price", "price", "max", "budget", "цена", "макс. цена", "бюджет", "narx", "narxi", "maks narx", "byudjet"),
    "note": ("note", "notes", "comment", "comments", "примечание", "комментарий", "izoh", "eslatma"),
}
SPREADSHEET_EXT = (".xlsx", ".xlsm", ".csv", ".tsv", ".txt")
MAX_ROWS = 50


def is_spreadsheet(filename: str, content_type: str | None = None) -> bool:
    n = (filename or "").lower()
    return n.endswith(SPREADSHEET_EXT) or (content_type or "") in (
        "text/csv", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "application/vnd.ms-excel")


def _cells(data: bytes, filename: str) -> list[list[str]]:
    if (filename or "").lower().endswith((".xlsx", ".xlsm")):
        from openpyxl import load_workbook

        wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        ws = wb.worksheets[0]
        rows = [["" if v is None else str(v).strip() for v in r] for r in ws.iter_rows(values_only=True, max_row=MAX_ROWS + 5)]
        wb.close()
        return rows
    for enc in ("utf-8-sig", "cp1251", "latin-1"):
        try:
            text = data.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    sample = text[:2000]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=";,\t|")
    except csv.Error:
        dialect = csv.excel
    return [[c.strip() for c in r] for r in csv.reader(io.StringIO(text), dialect)][: MAX_ROWS + 5]


def _norm(h: str) -> str:
    return re.sub(r"[\s_]+", " ", (h or "").strip().lower().replace("ʻ", "'").replace("’", "'"))


def _columns(header: list[str]) -> dict[str, int] | None:
    cols: dict[str, int] = {}
    for i, h in enumerate(header):
        n = _norm(h)
        for key, names in HEADERS.items():
            if key not in cols and (n in names or any(n.startswith(x) for x in names if len(x) > 3)):
                cols[key] = i
                break
    return cols if "product" in cols else None


def _num(x: str) -> Decimal | None:
    s = re.sub(r"[^\d.,]", "", x or "").replace(" ", "")
    if not s:
        return None
    if s.count(",") == 1 and s.count(".") == 0:
        s = s.replace(",", ".")
    s = s.replace(",", "")
    try:
        return Decimal(s)
    except InvalidOperation:
        return None


def _sentence(product: str, qty: str, unit: str, price: str, note: str, lang: str) -> str:
    q = _num(qty)
    qty_txt = f"{int(q) if q == q.to_integral_value() else q} {unit}".strip() if q else unit
    s = f"{qty_txt} {product}".strip() if qty_txt else product
    p = _num(price)
    if p:
        amount = f"{int(p):,}".replace(",", " ") if p >= 1000 else f"{p}"
        s += {"uz": f", donasiga {amount} so‘mgacha", "ru": f", до {amount} сум за единицу", "en": f", up to {amount} sum per unit"}.get(lang, f", up to {amount}")
        if p < 1000:  # small numbers are a foreign-currency price, never assume sum
            s = s.replace(" so‘mgacha", " USD gacha").replace(" сум ", " USD ").replace(" sum ", " USD ")
    if note:
        s += f", {note}"
    return s


def rows_to_requests(data: bytes, filename: str, lang: str = "uz") -> list[str]:
    rows = [r for r in _cells(data, filename) if any(c for c in r)]
    if not rows:
        return []
    cols = _columns(rows[0])
    body = rows[1:] if cols else rows
    cols = cols or {"product": 0, "quantity": 1, "unit": 2}

    def get(r, k):
        i = cols.get(k)
        return r[i].strip() if i is not None and i < len(r) and r[i] is not None else ""

    out = []
    for r in body:
        product = get(r, "product")
        if not product or re.fullmatch(r"[\d\s.,]+", product):
            continue
        out.append(_sentence(product, get(r, "quantity"), get(r, "unit"), get(r, "price"), get(r, "note"), lang))
        if len(out) >= MAX_ROWS:
            break
    return out
