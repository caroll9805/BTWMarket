"""PDF (case report) and Excel (case list, index) exports. PDF uses DejaVu Sans for Cyrillic and Uzbek."""
from __future__ import annotations

import io
import os
from datetime import datetime

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from .catalog import PRODUCT_BY_SLUG, REGION_BY_CODE

FONT_DIRS = ["/usr/share/fonts/truetype/dejavu", os.path.join(os.path.dirname(__file__), "fonts")]
KIND_LABEL = {"uz": {"price_spike": "Keskin narx oʻsishi", "coordinated": "Kelishilgan narx belgisi", "seller_outlier": "Sotuvchi anomaliyasi",
                     "fake_discount": "Soxta chegirma", "regional_gap": "Hududiy farq"},
              "ru": {"price_spike": "Резкий рост цены", "coordinated": "Признак согласованных цен", "seller_outlier": "Аномалия продавца",
                     "fake_discount": "Фиктивная скидка", "regional_gap": "Региональный разрыв"},
              "en": {"price_spike": "Price spike", "coordinated": "Coordinated pricing signal", "seller_outlier": "Seller outlier",
                     "fake_discount": "Fake discount", "regional_gap": "Regional gap"}}
STATUS_LABEL = {"uz": {"open": "Ochiq", "investigating": "Tekshiruvda", "closed": "Yopilgan", "false_positive": "Yolgʻon signal"},
                "ru": {"open": "Открыт", "investigating": "Проверка", "closed": "Закрыт", "false_positive": "Ложный сигнал"},
                "en": {"open": "Open", "investigating": "Investigating", "closed": "Closed", "false_positive": "False positive"}}
METRIC_LABEL = {
    "uz": {"robust_z": "Robust z", "excess_pct": "Mavsumiy kutilgandan, %", "median_change_pct": "Sotuvchilar oʻsishi (mediana), %",
           "mean_return_corr": "Narxlar korrelyatsiyasi", "sync_spread_days": "Boshlanish farqi, kun", "claimed_pct": "Eʼlon qilingan chegirma, %",
           "real_pct": "Haqiqiy chegirma, %", "raised_pct": "Oldindan oshirilgan, %", "reference_price": "Odatdagi narx, soʻm",
           "gap_vs_market_pct": "Bozordan farq, %", "gap_vs_national_pct": "Milliy medianadan farq, %", "iso_score": "Isolation Forest", "baseline": "Baza modeli"},
    "ru": {"robust_z": "Робастный z", "excess_pct": "Сверх сезонной нормы, %", "median_change_pct": "Рост у продавцов (медиана), %",
           "mean_return_corr": "Корреляция цен", "sync_spread_days": "Разброс старта, дн.", "claimed_pct": "Заявленная скидка, %",
           "real_pct": "Реальная скидка, %", "raised_pct": "Предварительное повышение, %", "reference_price": "Обычная цена, сум",
           "gap_vs_market_pct": "Отклонение от рынка, %", "gap_vs_national_pct": "Отклонение от медианы по стране, %", "iso_score": "Isolation Forest",
           "baseline": "Базовая модель"},
    "en": {"robust_z": "Robust z", "excess_pct": "Above seasonal norm, %", "median_change_pct": "Sellers' rise (median), %",
           "mean_return_corr": "Price correlation", "sync_spread_days": "Onset spread, days", "claimed_pct": "Advertised discount, %",
           "real_pct": "Real discount, %", "raised_pct": "Raised beforehand, %", "reference_price": "Usual price, UZS",
           "gap_vs_market_pct": "Gap to market, %", "gap_vs_national_pct": "Gap to national median, %", "iso_score": "Isolation Forest", "baseline": "Baseline model"},
}
HEAD = {"uz": ["№", "Aniqlangan", "Turi", "Darajasi", "Holat", "Mahsulot", "Hudud", "Oʻzgarish, %", "Sarlavha", "Tavsif"],
        "ru": ["№", "Обнаружен", "Тип", "Уровень", "Статус", "Товар", "Регион", "Изменение, %", "Заголовок", "Описание"],
        "en": ["No.", "Detected", "Type", "Severity", "Status", "Product", "Region", "Change, %", "Title", "Summary"]}


def _name(obj, lang):
    return getattr(obj, f"name_{lang}") if obj else ""


def cases_xlsx(cases, lang: str = "uz") -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Cases"
    ws.append(HEAD[lang])
    for c in cases:
        ws.append([f"MON-{c.number:04d}", c.detected_at.replace(tzinfo=None) if c.detected_at else None, KIND_LABEL[lang][c.kind],
                   c.severity, STATUS_LABEL[lang][c.status], _name(PRODUCT_BY_SLUG.get(c.product_slug), lang),
                   _name(REGION_BY_CODE.get(c.region_code), lang), round(c.change_pct, 2) if c.change_pct is not None else None,
                   getattr(c, f"title_{lang}"), getattr(c, f"summary_{lang}")])
    _style(ws, [12, 18, 24, 10, 14, 28, 22, 12, 48, 80])
    for row in ws.iter_rows(min_row=2, min_col=2, max_col=2):
        for cell in row:
            cell.number_format = "yyyy-mm-dd hh:mm"
    return _save(wb)


def index_xlsx(index_result, product_rows: list[dict], lang: str = "uz") -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Index"
    ws.append(["Date", "Index (base=100)"] + [_name(PRODUCT_BY_SLUG.get(c), lang) for c in index_result.relatives.columns])
    for day, v in index_result.series.items():
        ws.append([day.date(), round(float(v), 2)] + [round(float(x), 2) if x == x else None for x in index_result.relatives.loc[day]])
    _style(ws, [12, 16] + [20] * len(index_result.relatives.columns))
    ws2 = wb.create_sheet("Weights")
    ws2.append(["Product", "Weight"])
    for k, w in index_result.weights.items():
        ws2.append([_name(PRODUCT_BY_SLUG.get(k), lang), round(float(w), 5)])
    _style(ws2, [32, 12])
    ws3 = wb.create_sheet("Prices")
    ws3.append(["Product", "Median price, UZS", "7d %", "30d %", "Sellers"])
    for r in product_rows:
        ws3.append([r[f"name_{lang}"], r["price"], r["change_7d"], r["change_30d"], r["sellers"]])
    _style(ws3, [32, 18, 10, 10, 10])
    return _save(wb)


def _style(ws, widths):
    for i, w in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(i)].width = w
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="0B1120")
        cell.alignment = Alignment(vertical="center")
    ws.freeze_panes = "A2"


def _save(wb) -> bytes:
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


# ---------------- PDF ----------------
def _fonts():
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont

    if "DejaVu" in pdfmetrics.getRegisteredFontNames():
        return "DejaVu", "DejaVu-Bold"
    for d in FONT_DIRS:
        reg, bold = os.path.join(d, "DejaVuSans.ttf"), os.path.join(d, "DejaVuSans-Bold.ttf")
        if os.path.exists(reg):
            pdfmetrics.registerFont(TTFont("DejaVu", reg))
            pdfmetrics.registerFont(TTFont("DejaVu-Bold", bold if os.path.exists(bold) else reg))
            return "DejaVu", "DejaVu-Bold"
    return "Helvetica", "Helvetica-Bold"  # Latin only; install fonts-dejavu-core for Cyrillic


def case_pdf(case, market_series: list[dict], sellers: list[dict], lang: str = "uz") -> bytes:
    from reportlab.graphics.charts.lineplots import LinePlot
    from reportlab.graphics.shapes import Drawing, String
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    reg, bold = _fonts()
    ink, muted, accent = colors.HexColor("#0B1220"), colors.HexColor("#4A5568"), colors.HexColor("#0E7490")
    sev_col = {"critical": "#C81E1E", "warning": "#B45309", "info": "#0E7490"}[case.severity]
    H = ParagraphStyle("h", fontName=bold, fontSize=16, leading=20, textColor=ink)
    B = ParagraphStyle("b", fontName=reg, fontSize=10.5, leading=15, textColor=ink)
    S = ParagraphStyle("s", fontName=reg, fontSize=8.5, leading=11, textColor=muted)
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm, bottomMargin=16 * mm,
                            title=f"MON-{case.number:04d}", author="BTWMarket Monitor")
    product, region = PRODUCT_BY_SLUG.get(case.product_slug), REGION_BY_CODE.get(case.region_code)
    story = [
        Paragraph(f"BTWMarket Monitor · MON-{case.number:04d}", S),
        Spacer(1, 4),
        Paragraph(getattr(case, f"title_{lang}"), H),
        Spacer(1, 6),
        Paragraph(f'<font color="{sev_col}">● {case.severity.upper()}</font> · {KIND_LABEL[lang][case.kind]} · '
                  f"{STATUS_LABEL[lang][case.status]}", S),
        Spacer(1, 10),
        Paragraph(getattr(case, f"summary_{lang}"), B),
        Spacer(1, 12),
    ]
    facts = [["Mahsulot / Товар / Product", _name(product, lang)], ["Hudud / Регион / Region", _name(region, lang)],
             ["Davr / Период / Window", f"{case.window_start} → {case.window_end}"],
             ["Oʻzgarish / Изменение / Change", f"{case.change_pct:+.1f}%" if case.change_pct is not None else "—"]]
    m = case.metrics or {}
    for k in ("robust_z", "excess_pct", "median_change_pct", "mean_return_corr", "sync_spread_days", "claimed_pct", "real_pct",
              "raised_pct", "reference_price", "gap_vs_market_pct", "gap_vs_national_pct", "iso_score", "baseline"):
        if k in m and m[k] is not None:
            v = m[k]
            facts.append([METRIC_LABEL[lang][k], f"{v:,.2f}".replace(",", " ").rstrip("0").rstrip(".") if isinstance(v, float) else str(v)])
    t = Table(facts, colWidths=[62 * mm, 110 * mm])
    t.setStyle(TableStyle([("FONT", (0, 0), (-1, -1), reg, 9), ("TEXTCOLOR", (0, 0), (0, -1), muted),
                           ("LINEBELOW", (0, 0), (-1, -1), 0.3, colors.HexColor("#E2E8F0")), ("BOTTOMPADDING", (0, 0), (-1, -1), 5)]))
    story += [t, Spacer(1, 14)]
    if market_series:
        d = Drawing(170 * mm, 62 * mm)
        lp = LinePlot()
        lp.x, lp.y, lp.width, lp.height = 12 * mm, 8 * mm, 152 * mm, 48 * mm
        lines = [[(i, p["median"]) for i, p in enumerate(market_series)]]
        palette = [accent]
        for s in [s for s in sellers if s["flagged"]][:5]:
            idx = {p["day"]: i for i, p in enumerate(market_series)}
            pts = [(idx[p["day"]], p["price"]) for p in s["points"] if p["day"] in idx]
            if pts:
                lines.append(pts)
                palette.append(colors.HexColor("#DB2777"))
        lp.data = lines
        for i, c in enumerate(palette):
            lp.lines[i].strokeColor = c
            lp.lines[i].strokeWidth = 1.6 if i == 0 else 0.8
        lp.xValueAxis.visible = False
        lp.yValueAxis.labels.fontName, lp.yValueAxis.labels.fontSize = reg, 7
        lp.yValueAxis.labelTextFormat = lambda v: f"{v:,.0f}".replace(",", " ")
        d.add(lp)
        d.add(String(12 * mm, 58 * mm, "Median (cyan) · flagged sellers (pink), UZS", fontName=reg, fontSize=7, fillColor=muted))
        story += [d, Spacer(1, 10)]
    names = m.get("seller_names") or {}
    if names:
        rows = [["Sotuvchi / Продавец / Seller", "%"]] + [[n, str((m.get("seller_change_pct") or {}).get(sid, ""))] for sid, n in names.items()]
        st = Table(rows, colWidths=[120 * mm, 52 * mm])
        st.setStyle(TableStyle([("FONT", (0, 0), (-1, -1), reg, 9), ("FONT", (0, 0), (-1, 0), bold, 9),
                                ("LINEBELOW", (0, 0), (-1, -1), 0.3, colors.HexColor("#E2E8F0"))]))
        story += [st, Spacer(1, 10)]
    for n in case.notes or []:
        story.append(Paragraph(f"{n.get('at', '')[:16]} · {n.get('user', '')}: {n.get('text', '')}", S))
    story += [Spacer(1, 16), Paragraph(
        f"Generated {datetime.now().strftime('%Y-%m-%d %H:%M')} by BTWMarket Monitor. Automated screening signal based on public prices; "
        "it is not by itself proof of a violation. Text written by: " + case.written_by, S)]
    doc.build(story)
    return buf.getvalue()
