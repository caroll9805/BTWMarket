"""What the agent says, in the buyer's language (uz/ru/en). Short and plain: a shop owner reads this on a phone."""
from __future__ import annotations

from datetime import date
from decimal import Decimal

L = ("uz", "ru", "en")
MONTHS = {
    "uz": ["yanvar", "fevral", "mart", "aprel", "may", "iyun", "iyul", "avgust", "sentabr", "oktabr", "noyabr", "dekabr"],
    "ru": ["января", "февраля", "марта", "апреля", "мая", "июня", "июля", "августа", "сентября", "октября", "ноября", "декабря"],
    "en": ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"],
}
CUR = {"UZS": {"uz": "soʻm", "ru": "сум", "en": "sum"}}
UNITS = {
    "bag": {"uz": "qop", "ru": "мешков", "en": "bags"}, "pcs": {"uz": "dona", "ru": "шт.", "en": "pcs"}, "kg": {"uz": "kg", "ru": "кг", "en": "kg"},
    "t": {"uz": "tonna", "ru": "т", "en": "t"}, "m": {"uz": "metr", "ru": "м", "en": "m"}, "l": {"uz": "litr", "ru": "л", "en": "l"},
    "box": {"uz": "quti", "ru": "коробок", "en": "boxes"},
}
PER_UNIT = {"bag": {"uz": "qop", "ru": "мешок", "en": "bag"}, "pcs": {"uz": "dona", "ru": "шт.", "en": "unit"}}


def lang_of(x: str | None) -> str:
    return x if x in L else "uz"


def money(amount, currency: str, lang: str) -> str:
    a = Decimal(str(amount))
    digits = 0 if currency == "UZS" or a >= 1000 else 2
    s = f"{a:,.{digits}f}".replace(",", " ")
    if lang == "ru" and digits:
        s = s.replace(".", ",")
    return f"{s} {CUR.get(currency, {}).get(lang, currency)}"


def day(d: date | str | None, lang: str) -> str:
    if not d:
        return "—"
    if isinstance(d, str):
        d = date.fromisoformat(d[:10])
    if lang == "en":
        return f"{d.day} {MONTHS['en'][d.month - 1]}"
    if lang == "ru":
        return f"{d.day} {MONTHS['ru'][d.month - 1]}"
    return f"{d.day}-{MONTHS['uz'][d.month - 1]}"


def unit(u: str, lang: str) -> str:
    return UNITS.get(u, {}).get(lang, u)


def per(u: str, lang: str) -> str:
    if u in PER_UNIT:
        return PER_UNIT[u][lang]
    return UNITS[u][lang] if u in UNITS else PER_UNIT["pcs"][lang]


CITY_NAMES = {
    "tashkent": {"uz": "Toshkent", "ru": "Ташкент", "en": "Tashkent"}, "samarkand": {"uz": "Samarqand", "ru": "Самарканд", "en": "Samarkand"},
    "bukhara": {"uz": "Buxoro", "ru": "Бухара", "en": "Bukhara"}, "andijan": {"uz": "Andijon", "ru": "Андижан", "en": "Andijan"},
    "namangan": {"uz": "Namangan", "ru": "Наманган", "en": "Namangan"}, "fergana": {"uz": "Fargʻona", "ru": "Фергана", "en": "Fergana"},
    "navoi": {"uz": "Navoiy", "ru": "Навои", "en": "Navoi"}, "nukus": {"uz": "Nukus", "ru": "Нукус", "en": "Nukus"},
    "karshi": {"uz": "Qarshi", "ru": "Карши", "en": "Karshi"}, "termez": {"uz": "Termiz", "ru": "Термез", "en": "Termez"},
    "urgench": {"uz": "Urganch", "ru": "Ургенч", "en": "Urgench"}, "jizzakh": {"uz": "Jizzax", "ru": "Джизак", "en": "Jizzakh"},
}
_CITY_ALIAS = {"toshkent": "tashkent", "ташкент": "tashkent", "samarqand": "samarkand", "самарканд": "samarkand", "buxoro": "bukhara",
               "andijon": "andijan", "fargʻona": "fergana", "farg'ona": "fergana", "navoiy": "navoi", "qarshi": "karshi", "termiz": "termez",
               "urganch": "urgench", "jizzax": "jizzakh"}


def city(name: str | None, lang: str) -> str:
    """The buyer's city in the buyer's language (the parser stores English names)."""
    if not name:
        return "—"
    k = name.strip().lower()
    k = _CITY_ALIAS.get(k, k)
    return CITY_NAMES.get(k, {}).get(lang_of(lang), name)


_UNIT_FIX = {
    "uz": [(r"\b1 dona\b", "1 {per}"), (r"\b(\d[\d ]*) dona\b", r"\1 {unit}"), (r"\bdona\b", "{unit}")],
    "ru": [(r"за единицу", "за {per}"), (r"(\d[\d ]*) шт\.", r"\1 {unit}")],
    "en": [(r"\bper unit\b", "per {per}"), (r"(\d[\d ]*) units\b", r"\1 {unit}")],
}


def unitize(text: str, lang: str, u: str) -> str:
    """The negotiation and seller templates count in pieces; say the deal's real unit (qop, мешков, bags) and print
    whole-sum prices without kopecks. Used for agent deals only; other languages are left as written."""
    import re
    out = re.sub(r"(\d+)\.00 (UZS|сум|soʻm)", lambda m: f"{int(m.group(1)):,}".replace(",", " ") + f" {m.group(2)}", text or "")
    if u == "pcs" or lang not in _UNIT_FIX:
        return out
    for pat, rep in _UNIT_FIX[lang]:
        out = re.sub(pat, rep.replace("{per}", per(u, lang)).replace("{unit}", unit(u, lang)), out)
    return out


SPEC_LABELS = {
    "product": {"uz": "Mahsulot", "ru": "Товар", "en": "Product"},
    "quantity": {"uz": "Miqdor", "ru": "Количество", "en": "Quantity"},
    "destination": {"uz": "Manzil", "ru": "Куда", "en": "Deliver to"},
    "deadline": {"uz": "Muddat", "ru": "Срок", "en": "Deadline"},
    "max_price": {"uz": "Maks. narx", "ru": "Макс. цена", "en": "Max price"},
    "grade": {"uz": "Nav", "ru": "Сорт", "en": "Grade"},
    "weight_kg": {"uz": "Qadoq", "ru": "Фасовка", "en": "Pack"},
}


def T(key: str, lang: str, **kw) -> str:
    lang = lang_of(lang)
    return MSG[key][lang].format(**kw)


MSG = {
    "understood": {
        "uz": "Tushundim: **{qty} {product}**, {city}ga {deadline}gacha, {per} uchun koʻpi bilan **{max}**.",
        "ru": "Понял: **{qty} — {product}**, в {city} до {deadline}, не дороже **{max}** за {per}.",
        "en": "Got it: **{qty} of {product}**, to {city} by {deadline}, at most **{max}** per {per}.",
    },
    "understood_partial": {
        "uz": "Tushundim: **{qty} {product}**. Aniqlashtirib olay:",
        "ru": "Понял: **{qty} — {product}**. Уточню:",
        "en": "Got it: **{qty} of {product}**. Just to check:",
    },
    "limits": {
        "uz": "Chegaralar: {per} uchun {max}, {deadline}gacha{extra}. Bu chegaralardan hech qachon chiqmayman. Qidiruvni boshladim.",
        "ru": "Лимиты: {max} за {per}, до {deadline}{extra}. Я никогда не выйду за них. Начинаю поиск.",
        "en": "Limits: {max} per {per}, by {deadline}{extra}. I will never go outside them. Searching now.",
    },
    "searched": {
        "uz": "{screened} ta yetkazib beruvchini {countries} ta davlatda koʻrib chiqdim, {matched} tasi mos keladi.",
        "ru": "Проверил {screened} поставщиков в {countries} странах, подходят {matched}.",
        "en": "I screened {screened} suppliers in {countries} countries; {matched} match.",
    },
    "contacting": {
        "uz": "{n} ta yetkazib beruvchiga ularning tilida yozdim ({channels}). Javoblarni kutyapman.",
        "ru": "Написал {n} поставщикам на их языке ({channels}). Жду ответов.",
        "en": "I wrote to {n} suppliers in their own language ({channels}). Waiting for replies.",
    },
    "web_found": {
        "uz": "Internetda yana {n} ta ishlab chiqaruvchi va dillerni topdim. Ular BTWMarket'da roʻyxatdan oʻtmagan va tekshirilmagan, shuning uchun oʻzim yozmadim — roʻyxat bitim panelida, xohlaganingizdan email orqali narx soʻrayman.",
        "ru": "В интернете нашёл ещё {n} производителей и дилеров. Они не зарегистрированы в BTWMarket и не проверены, поэтому сам им не писал — список в панели сделки, у любого могу запросить цену по email.",
        "en": "I found {n} more manufacturers and dealers on the web. They are not on BTWMarket and not verified, so I did not write to them — the list is in the deal panel and I can ask any of them for a quote by email.",
    },
    "lead_contacted": {
        "uz": "**{supplier}** ga email orqali narx soʻrovi yubordim. Javob kelsa, uni boshqa takliflar bilan solishtiraman.",
        "ru": "Отправил запрос цены в **{supplier}** по email. Когда ответят, сравню с остальными предложениями.",
        "en": "I emailed a quote request to **{supplier}**. When they reply, I'll compare it with the other offers.",
    },
    "rfq_subject": {"uz": "Narx soʻrovi: {product}", "ru": "Запрос цены: {product}", "en": "Request for quotation: {product}"},
    "none_found": {
        "uz": "Hozircha mos yetkazib beruvchi topilmadi. Mahsulotni boshqacha ta'riflab koʻring yoki chegaralarni oʻzgartiring.",
        "ru": "Подходящих поставщиков пока не нашлось. Опишите товар иначе или измените лимиты.",
        "en": "No matching suppliers yet. Try describing the product differently or adjust your limits.",
    },
    "negotiating": {
        "uz": "{offers} ta taklif keldi. Eng yaxshi {n} tasi bilan narxni tushirishga harakat qilyapman.",
        "ru": "Пришло предложений: {offers}. С лучшими ({n}) торгуюсь о цене.",
        "en": "{offers} offers are in. I'm negotiating the price with the best {n}.",
    },
    "ready": {
        "uz": "Tayyor. Eng yaxshi taklif — **{supplier}**, {per} uchun {price}. {why} Byudjetingizga nisbatan {saved} tejaysiz. Bitta tugma bilan tasdiqlang.",
        "ru": "Готово. Лучшее предложение — **{supplier}**, {price} за {per}. {why} Экономия к вашему бюджету — {saved}. Подтвердите одним нажатием.",
        "en": "Done. Best offer: **{supplier}**, {price} per {per}. {why} You save {saved} against your budget. Approve with one tap.",
    },
    "nothing_inside": {
        "uz": "{offers} ta taklif keldi, lekin hech biri chegaralaringizga sigʻmadi. Eng yaqini — {supplier}, {price}. Chegarani oʻzgartirasizmi?",
        "ru": "Пришло предложений: {offers}, но ни одно не укладывается в ваши лимиты. Ближайшее — {supplier}, {price}. Изменить лимит?",
        "en": "{offers} offers came in, but none fits your limits. Closest: {supplier}, {price}. Change a limit?",
    },
    "no_offers": {
        "uz": "Yetkazib beruvchilar hali javob bermadi. Kuzatib boraman va javob kelishi bilan xabar beraman.",
        "ru": "Поставщики пока не ответили. Я слежу и сообщу, как только придут ответы.",
        "en": "Suppliers haven't replied yet. I'm watching and will tell you as soon as they do.",
    },
    "approved": {
        "uz": "Tasdiqlandi. **{supplier}** bilan buyurtma rasmiylashtirilmoqda — shartnoma loyihasi tayyorlanadi. Kontaktlar endi ochiq.",
        "ru": "Подтверждено. Оформляем заказ у **{supplier}** — готовим проект договора. Контакты теперь открыты.",
        "en": "Approved. Placing the order with **{supplier}** — the contract draft comes next. Their contacts are now visible.",
    },
    "paused": {"uz": "Pauza. Siz davom ettirmaguningizcha hech kimga yozmayman.", "ru": "Пауза. Никому не пишу, пока вы не продолжите.",
               "en": "Paused. I won't message anyone until you resume."},
    "resumed": {"uz": "Davom etyapman.", "ru": "Продолжаю.", "en": "Resuming."},
    "cancelled": {"uz": "Bitim bekor qilindi. Yetkazib beruvchilarga boshqa yozmayman.", "ru": "Сделка отменена. Больше не пишу поставщикам.",
                  "en": "Deal cancelled. I won't contact suppliers about it again."},
    "rfq": {
        "uz": "Assalomu alaykum! Men BTWMarket sunʼiy intellekt yordamchisiman va xaridor nomidan yozyapman. Kerak: {qty} {product}{attrs}, {city}ga {deadline}gacha. Yetkazish bilan eng yaxshi narxingiz, muddat va toʻlov shartlarini yuboring.",
        "ru": "Здравствуйте! Я ИИ-ассистент BTWMarket и пишу от имени покупателя. Нужно: {qty} {product}{attrs}, в {city} до {deadline}. Пришлите лучшую цену с доставкой, срок и условия оплаты.",
        "en": "Hello! I'm BTWMarket's AI assistant, writing on behalf of a buyer. Needed: {qty} {product}{attrs}, to {city} by {deadline}. Please send your best delivered price, lead time and payment terms.",
    },
    "decline_moq": {"uz": "Minimal buyurtma {moq}", "ru": "Минимальный заказ {moq}", "en": "Minimum order {moq}"},
}

VIOLATION = {
    "price_above_max": {"uz": "narx chegaradan yuqori", "ru": "цена выше лимита", "en": "price above your limit"},
    "arrives_after_deadline": {"uz": "muddatdan keyin yetadi", "ru": "позже срока", "en": "arrives after your deadline"},
    "arrival_unknown": {"uz": "yetkazish muddati nomaʼlum", "ru": "срок доставки неизвестен", "en": "delivery date unknown"},
    "country_not_allowed": {"uz": "davlat ruxsat etilmagan", "ru": "страна не разрешена", "en": "country not allowed"},
    "prepayment_above_max": {"uz": "oldindan toʻlov chegaradan yuqori", "ru": "предоплата выше лимита", "en": "prepayment above your limit"},
    "no_exchange_rate": {"uz": "valyuta kursi yoʻq", "ru": "нет курса валюты", "en": "no exchange rate"},
}

RISK = {
    "deposit": {"uz": "{p}% oldindan toʻlov", "ru": "Предоплата {p}%", "en": "{p}% prepayment"},
    "cross_border": {"uz": "{country}dan: bojxona va yetkazish xarajati taxminiy", "ru": "Из-за рубежа ({country}): таможня и доставка — оценка",
                     "en": "From {country}: customs and freight are estimates"},
    "tight": {"uz": "Muddatdan atigi {d} kun oldin yetadi", "ru": "Прибытие всего за {d} дн. до срока", "en": "Only {d} day(s) of margin before your deadline"},
    "unverified": {"uz": "Kompaniya hali tasdiqlanmagan", "ru": "Компания ещё не проверена", "en": "Company not yet verified"},
    "none": {"uz": "Jiddiy xavf topilmadi", "ru": "Серьёзных рисков не найдено", "en": "No significant risks found"},
}


def violations_text(codes: list[str], lang: str) -> str:
    lang = lang_of(lang)
    return "; ".join(VIOLATION.get(c, {}).get(lang, c) for c in codes)


# ---------------- why this offer (multi-criteria recommendation) ----------------
WHY = {
    "lead": {"uz": "Sababi: {list}.", "ru": "Почему: {list}.", "en": "Why: {list}."},
    "price": {"uz": "eng arzon narx", "ru": "самая низкая цена", "en": "lowest price"},
    "speed": {"uz": "eng tez yetkazish ({d} kun)", "ru": "самая быстрая доставка ({d} дн.)", "en": "fastest delivery ({d} days)"},
    "speed_nd": {"uz": "eng tez yetkazish", "ru": "самая быстрая доставка", "en": "fastest delivery"},
    "reliability": {"uz": "eng ishonchli", "ru": "самый надёжный", "en": "most reliable"},
    "local": {"uz": "mahalliy, bojxonasiz", "ru": "местный, без таможни", "en": "local, no customs"},
    "preferred": {"uz": "siz tanlagan yetkazib beruvchi", "ru": "ваш предпочтительный поставщик", "en": "your preferred supplier"},
    "balance": {"uz": "narx, muddat va ishonchlilik bo‘yicha eng yaxshi muvozanat", "ru": "лучший баланс цены, срока и надёжности",
                "en": "the best balance of price, delivery and reliability"},
    "cheaper": {"uz": "{name} {pct}% arzonroq, lekin {cons}.", "ru": "{name} дешевле на {pct}%, но {cons}.", "en": "{name} is {pct}% cheaper, but {cons}."},
    "slower": {"uz": "{d} kunda keladi", "ru": "доставка {d} дн.", "en": "it takes {d} days"},
    "tight": {"uz": "muddatdan atigi {m} kun oldin yetadi", "ru": "приходит всего за {m} дн. до срока", "en": "it arrives only {m} day(s) before the deadline"},
    "foreign": {"uz": "chet eldan (bojxona bor)", "ru": "из-за рубежа (таможня)", "en": "it is cross-border (customs)"},
    "unproven": {"uz": "ishonchliligi pastroq", "ru": "надёжность ниже", "en": "it is less proven"},
    "offplatform": {"uz": "BTWMarket'da emas, tekshirilmagan", "ru": "не на BTWMarket и не проверен", "en": "it is not on BTWMarket and not verified"},
    "and": {"uz": " va ", "ru": " и ", "en": " and "},
}


def why(ranked, names: dict, currency: str, lang: str) -> str:
    """One or two sentences: what makes the winner best, and why the cheapest offer (if different) lost."""
    lang = lang_of(lang)
    w = lambda k, **kw: WHY[k][lang].format(**kw)  # noqa: E731
    best = ranked[0]
    items = []
    for k in best.strengths:
        if k == "speed":
            items.append(w("speed", d=best.offer.days) if best.offer.days is not None else w("speed_nd"))
        else:
            items.append(w(k))
    out = w("lead", list=", ".join(items) if items else w("balance"))
    cheapest = min(ranked, key=lambda s: s.offer.price)
    if cheapest is not best and cheapest.offer.price < best.offer.price:
        pct = round(float((best.offer.price - cheapest.offer.price) / best.offer.price) * 100)
        c, b, cons = cheapest.offer, best.offer, []
        if c.days is not None and b.days is not None and c.days > b.days:
            cons.append(w("slower", d=c.days))
        if c.margin is not None and c.margin <= 2:
            cons.append(w("tight", m=c.margin))
        if not c.local and b.local:
            cons.append(w("foreign"))
        if c.reliability + 0.1 < b.reliability:
            cons.append(w("unproven"))
        if not c.on_platform and b.on_platform:
            cons.append(w("offplatform"))
        if cons and pct >= 1:
            out += " " + w("cheaper", name=names.get(c.key, "?"), pct=pct, cons=WHY["and"][lang].join(cons))
    return out
