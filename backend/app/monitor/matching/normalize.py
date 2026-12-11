"""Text normalization for multilingual product titles (Uzbek Latin/Cyrillic, Russian, English).

Pipeline: lowercase → Cyrillic→Latin transliteration → apostrophe folding → phrase synonyms →
unit normalization → token synonyms. Two titles that name the same product in different
languages end up with the same canonical tokens, e.g.

    "Un oliy nav 50 kg"  → "un oliy 50 kg"
    "Мука в/с 50кг"      → "un oliy 50 kg"
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

# Official Uzbek Cyrillic → Latin (2023 orthography), extended with Russian letters.
_CYR2LAT = {
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "yo", "ж": "j", "з": "z", "и": "i",
    "й": "y", "к": "k", "л": "l", "м": "m", "н": "n", "о": "o", "п": "p", "р": "r", "с": "s", "т": "t",
    "у": "u", "ф": "f", "х": "x", "ц": "ts", "ч": "ch", "ш": "sh", "щ": "sh", "ъ": "'", "ы": "i", "ь": "",
    "э": "e", "ю": "yu", "я": "ya", "ў": "o'", "қ": "q", "ғ": "g'", "ҳ": "h",
}
_LAT2CYR_MULTI = [("o'", "ў"), ("g'", "ғ"), ("sh", "ш"), ("ch", "ч"), ("yo", "ё"), ("yu", "ю"), ("ya", "я"), ("ts", "ц")]
_LAT2CYR = {"a": "а", "b": "б", "d": "д", "e": "е", "f": "ф", "g": "г", "h": "ҳ", "i": "и", "j": "ж", "k": "к",
            "l": "л", "m": "м", "n": "н", "o": "о", "p": "п", "q": "қ", "r": "р", "s": "с", "t": "т", "u": "у",
            "v": "в", "x": "х", "y": "й", "z": "з", "'": "ъ"}
_APOSTROPHES = re.compile(r"[ʻʼ’‘`´ʹ′]")


def to_latin(text: str) -> str:
    """Uzbek/Russian Cyrillic → Uzbek Latin. Latin input passes through unchanged."""
    text = _APOSTROPHES.sub("'", text)
    out = []
    for ch in text:
        low = ch.lower()
        if low in _CYR2LAT:
            lat = _CYR2LAT[low]
            out.append(lat.capitalize() if ch != low and lat else lat)
        else:
            out.append(ch)
    return "".join(out)


def to_cyrillic(text: str) -> str:
    """Uzbek Latin → Uzbek Cyrillic (used to expand search queries; lossy for Russian words)."""
    s = _APOSTROPHES.sub("'", text.lower())
    for lat, cyr in _LAT2CYR_MULTI:
        s = s.replace(lat, cyr)
    return "".join(_LAT2CYR.get(ch, ch) for ch in s)


# Phrase-level synonyms, applied after transliteration and apostrophe removal. Order matters (longest first).
_PHRASES: list[tuple[str, str]] = [
    (r"\bvysshego sorta\b|\bvysshiy sort\b|\bvissh(?:iy|ego) sort(?:a)?\b|\bv\s*/\s*s\b|\bpremium(?: grade)?\b|\boliy nav\b|\boliy\b", " oliy "),
    (r"\bpervogo sorta\b|\bpervyy sort\b|\b1\s*-?\s*(?:sort|nav)\b|\bbirinchi nav\b|\bfirst grade\b", " nav1 "),
    (r"\bvtorogo sorta\b|\b2\s*-?\s*(?:sort|nav)\b|\bikkinchi nav\b", " nav2 "),
    (r"\bmol go'?shti\b|\bmol goshti\b|\bgovyadina\b|\bbeef\b|\bmyaso govyazhe\b", " molgosht "),
    (r"\bqo'?y go'?shti\b|\bbaranina\b|\blamb\b", " qoygosht "),
    (r"\bmaslo podsolnechnoe\b|\bpodsolnechnoe maslo\b|\bsunflower oil\b|\bkungaboqar yog'?i?\b", " kungaboqar yog "),
    (r"\bportlandtsement\b|\bportland cement\b", " sement "),
]
# Token-level synonyms.
_TOKENS = {
    "muka": "un", "flour": "un", "un": "un", "ун": "un",
    "maslo": "yog", "oil": "yog", "yog'i": "yog", "yogi": "yog", "yog": "yog",
    "podsolnechnoe": "kungaboqar", "podsolnechnoye": "kungaboqar", "sunflower": "kungaboqar", "kungaboqar": "kungaboqar",
    "saxar": "shakar", "sakhar": "shakar", "sugar": "shakar", "shakar": "shakar",
    "ris": "guruch", "rice": "guruch", "guruch": "guruch",
    "yaytsa": "tuxum", "yaitsa": "tuxum", "yaytso": "tuxum", "egg": "tuxum", "eggs": "tuxum", "tuxum": "tuxum",
    "moloko": "sut", "milk": "sut", "sut": "sut",
    "kartofel": "kartoshka", "kartoshka": "kartoshka", "potato": "kartoshka", "potatoes": "kartoshka", "kartoshkа": "kartoshka",
    "paratsetamol": "paratsetamol", "paracetamol": "paratsetamol", "paratsetamol'": "paratsetamol",
    "tsement": "sement", "cement": "sement", "sement": "sement",
    # units
    "kilogramm": "kg", "kilogram": "kg", "kgs": "kg", "kilo": "kg",
    "gramm": "g", "gr": "g", "litr": "l", "litra": "l", "liter": "l", "litre": "l", "lt": "l",
    "dona": "pcs", "sht": "pcs", "pcs": "pcs", "pc": "pcs", "ta": "pcs", "pieces": "pcs",
    # stop-words / packaging noise
    "qop": "", "meshok": "", "bag": "", "paket": "", "upakovka": "", "tabletki": "", "tabletka": "", "tab": "",
    "tabl": "", "tabs": "", "tablets": "", "rafinirovannoe": "", "rafinirovannoye": "", "tozalangan": "", "refined": "",
    "svejiy": "", "yangi": "", "fresh": "", "va": "", "i": "", "and": "", "s": "", "dlya": "",
}
_UNIT_GLUE = re.compile(r"(\d)\s*(kg|g|ml|l|mg|pcs)\b")
_NUM_UNIT = re.compile(r"(\d+(?:[.,]\d+)?)\s*(kg|g|ml|l|pcs)\b")
_PACK = re.compile(r"(?:№|\bn|#|x|×)\s*(\d{1,3})\b")
_DOSAGE = re.compile(r"(\d{2,4})\s*mg\b")
_CEMENT = re.compile(r"\b[mм]\s*-?\s*(300|400|500|550)\b|\bpts\s*(300|400|500)\b")


def fold(text: str) -> str:
    """Lowercase, transliterate, drop apostrophes and punctuation (keeps digits, '/', '№', '.')."""
    s = to_latin(text).lower()
    s = s.replace("ё", "yo")
    s = re.sub(r"(\d),(\d)", r"\1.\2", s)
    s = re.sub(r"(\d)\s*kg\b|(\d)\s*кг", lambda m: (m.group(1) or m.group(2)) + " kg", s)
    return s


def normalize(text: str) -> str:
    s = fold(text)
    for pattern, repl in _PHRASES:
        s = re.sub(pattern, repl, s)
    s = s.replace("'", "")
    s = re.sub(r"[^\w\s/.№#×]", " ", s)
    s = _UNIT_GLUE.sub(r"\1 \2", s)
    s = re.sub(r"(\d+)(kg|g|ml|l|mg)\b", r"\1 \2", s)
    tokens = []
    for tok in s.split():
        mapped = _TOKENS.get(tok, tok)
        if mapped:
            tokens.append(mapped)
    return " ".join(tokens)


@dataclass
class Attributes:
    size_value: float | None = None
    size_unit: str | None = None  # kg | l | pcs
    pack_count: int | None = None
    dosage_mg: int | None = None
    grade: str | None = None  # oliy | nav1 | nav2 | m400 ...
    tokens: set[str] = field(default_factory=set)

    def as_dict(self) -> dict:
        return {"size_value": self.size_value, "size_unit": self.size_unit, "pack_count": self.pack_count,
                "dosage_mg": self.dosage_mg, "grade": self.grade}


def extract_attributes(text: str) -> Attributes:
    """Deterministic attribute extraction from a raw title. The LLM extractor (llm_extract) is only a fallback."""
    folded = fold(text)
    norm = normalize(text)
    a = Attributes(tokens=set(norm.split()))
    if m := _DOSAGE.search(norm):
        a.dosage_mg = int(m.group(1))
    if m := _CEMENT.search(folded):
        a.grade = "m" + (m.group(1) or m.group(2))
    elif "oliy" in a.tokens:
        a.grade = "oliy"
    elif "nav1" in a.tokens:
        a.grade = "nav1"
    elif "nav2" in a.tokens:
        a.grade = "nav2"
    if m := _PACK.search(folded):
        a.pack_count = int(m.group(1))
    sizes = [(float(v.replace(",", ".")), u) for v, u in _NUM_UNIT.findall(norm)]
    for value, unit in sizes:
        if unit == "g":
            value, unit = value / 1000, "kg"
        elif unit == "ml":
            value, unit = value / 1000, "l"
        if unit == "pcs" and a.size_unit in ("kg", "l"):
            continue
        a.size_value, a.size_unit = round(value, 4), unit
        if unit in ("kg", "l"):
            break
    if a.size_unit is None and a.pack_count:
        a.size_value, a.size_unit = float(a.pack_count), "pcs"
    return a
