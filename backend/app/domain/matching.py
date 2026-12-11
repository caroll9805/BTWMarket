"""Match a buyer's brief to catalog products of registered sellers (no LLM needed).

Multilingual: product words in Uzbek, Russian and English are normalised through a synonym map,
and sellers can add their own keywords. Scores are explainable (which words matched).
"""
from __future__ import annotations

import re

SYNONYMS = {
    "notebook": ["notebook", "notebooks", "daftar", "daftarlar", "тетрадь", "тетради", "тетрадей", "блокнот", "笔记本", "defter"],
    "bottle": ["bottle", "bottles", "flakon", "флакон", "флаконы", "флаконов", "бутылка", "бутылки", "shisha", "瓶", "şişe"],
    "tshirt": ["t-shirt", "tshirt", "t-shirts", "футболка", "футболки", "futbolka", "futbolkalar", "tişört"],
    "cup": ["cup", "cups", "mug", "mugs", "кружка", "кружки", "кружек", "piyola", "krujka", "杯", "kupa"],
    "bag": ["bag", "bags", "pouch", "пакет", "пакеты", "сумка", "paket", "sumka", "袋", "çanta", "poşet"],
    "chair": ["chair", "chairs", "стул", "стулья", "кресло", "кресла", "stul", "kreslo", "椅子", "sandalye"],
    "paper": ["paper", "бумага", "qog'oz", "qogoz", "纸", "kağıt"],
    "glass": ["glass", "стекло", "стеклянный", "стеклянных", "shisha", "玻璃", "cam"],
    "cotton": ["cotton", "хлопок", "хлопковый", "paxta", "棉", "pamuk"],
    "spiral": ["spiral", "спираль", "спиралью", "pruzhina", "螺旋"],
    "ceramic": ["ceramic", "керамика", "керамических", "керамический", "keramika", "陶瓷", "seramik"],
    "plastic": ["plastic", "пластик", "пластиковый", "plastik", "塑料"],
    "metal": ["metal", "металл", "металлический", "metall", "金属"],
    "packaging": ["packaging", "box", "boxes", "упаковка", "коробка", "коробки", "quti", "qadoq", "包装", "kutu"],
    # bulk staples that Uzbek buyers order every week; short words ("un") are kept when they are listed here
    "flour": ["flour", "un", "uni", "unu", "unni", "мука", "муки", "муку", "мукой", "muka", "ун", "面粉"],
    "wheat": ["wheat", "bugdoy", "bugday", "buğday", "пшеница", "пшеницы", "пшеничная", "пшеничной", "пшеничный", "pshenichnaya", "pshenitsa", "小麦"],
    "sugar": ["sugar", "shakar", "сахар", "сахара", "sakhar", "şeker", "seker", "糖"],
    "oil": ["oil", "yog", "yogi", "масло", "масла", "maslo", "yağ", "yag", "油"],
    "cement": ["cement", "sement", "цемент", "цемента", "tsement", "çimento", "cimento", "水泥"],
    "rice": ["rice", "guruch", "рис", "риса", "ris", "pirinç", "pirinc", "大米"],
}
_WORD2KEY = {w: k for k, words in SYNONYMS.items() for w in words}
STOP = {"need", "kerak", "нужно", "нужны", "for", "with", "and", "the", "dona", "ta", "шт", "pcs", "of", "va", "и", "bilan", "с"}


_APOS = re.compile(r"[ʻʼ’‘`´']")


def _words(text: str) -> list[str]:
    # one apostrophe style: "yog'i", "yogʻi" and "yog’i" are the same word
    return re.findall(r"[\w\-]+", _APOS.sub("", (text or "").lower()))


def tokens(text: str) -> set[str]:
    words = _words(text)
    try:  # also index the Latin transliteration, so "Мука"/"Ун" titles meet "muka"/"un" requests
        from ..monitor.matching.normalize import to_latin

        words += [w for w in _words(to_latin(text or "")) if w not in words]
    except Exception:  # noqa: BLE001 — transliteration is a bonus, never a failure
        pass
    out = set()
    for w in words:
        key = _WORD2KEY.get(w) or _WORD2KEY.get(w.rstrip("s"))
        if key:
            out.add(key)
            continue
        if w in STOP or w.isdigit() or len(w) < 3:
            continue
        out.add(_ru_stem(w))
    return out


_CYR = re.compile(r"[а-яё]")
_RU_ENDINGS = ("ами", "ями", "ого", "его", "ому", "ему", "ой", "ей", "ий", "ый", "ая", "яя", "ое", "ее", "ов", "ев", "ам", "ям", "ах", "ях",
               "ом", "ем", "а", "я", "ы", "и", "у", "ю", "е", "о")


def _ru_stem(w: str) -> str:
    """A light Russian stem, applied to both sides: "цемента"/"цемент", "муки"/"мука" meet. Short words are kept."""
    if len(w) < 4 or not _CYR.search(w):
        return w
    for e in _RU_ENDINGS:
        if w.endswith(e) and len(w) - len(e) >= 3:
            return w[: -len(e)]
    return w


def score(brief_product: str, brief_attrs: list[str], product_text: str) -> tuple[float, list[str]]:
    want_core = tokens(brief_product)
    want_all = want_core | tokens(" ".join(brief_attrs))
    have = tokens(product_text)
    if not want_core or not have:
        return 0.0, []
    core_hit = want_core & have
    if not core_hit:
        return 0.0, []
    all_hit = want_all & have
    s = 0.7 * len(core_hit) / len(want_core) + 0.3 * (len(all_hit) / len(want_all) if want_all else 0)
    return round(s, 3), sorted(all_hit)


def rank_products(brief_product: str, brief_attrs: list[str], products: list[tuple[str, str]], threshold: float = 0.5, limit: int = 10):
    """products: [(id, searchable_text)] → [(id, score, matched_words)] best first."""
    res = []
    for pid, text in products:
        sc, hit = score(brief_product, brief_attrs, text)
        if sc >= threshold:
            res.append((pid, sc, hit))
    return sorted(res, key=lambda x: -x[1])[:limit]
