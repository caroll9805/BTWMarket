"""Product matching: transliteration, normalization, attributes and the matcher. Pure Python, no DB."""
import pytest

pytest.importorskip("rapidfuzz")

from app.monitor.matching.matcher import Matcher  # noqa: E402
from app.monitor.matching.normalize import extract_attributes, normalize, to_cyrillic, to_latin  # noqa: E402


@pytest.fixture(scope="module")
def matcher():
    return Matcher()


def test_transliteration_both_ways():
    assert to_latin("Ўзбекистон") == "O'zbekiston"
    assert to_latin("Ғалла") == "G'alla"
    assert to_latin("Қовун ҳосили") == "Qovun hosili"
    assert to_cyrillic("oʻzbekiston") == "ўзбекистон"
    assert to_cyrillic("shakar") == "шакар"


def test_flour_titles_normalize_identically():
    assert normalize("Un oliy nav 50 kg") == normalize("Мука в/с 50кг") == "un oliy 50 kg"
    assert normalize("Ун олий нав, 50 кг") == "un oliy 50 kg"
    assert normalize("Flour premium grade 50kg") == "un oliy 50 kg"


def test_attributes():
    a = extract_attributes("Парацетамол 500 мг №10")
    assert (a.dosage_mg, a.size_value, a.size_unit) == (500, 10, "pcs")
    a = extract_attributes("Цемент ПЦ 400 Д20, 50 кг")
    assert a.grade == "m400" and a.size_value == 50 and a.size_unit == "kg"
    a = extract_attributes("Sut 900 ml")
    assert a.size_value == 0.9 and a.size_unit == "l"
    assert extract_attributes("Tuxum C1, 10 dona").size_value == 10


@pytest.mark.parametrize("title,slug", [
    ("Un oliy nav 50 kg", "flour-premium-50kg"),
    ("Мука в/с 50кг", "flour-premium-50kg"),
    ("MUKA VYSSHIY SORT 50KG Doni Sharq", "flour-premium-50kg"),
    ("Масло подсолнечное рафинированное 1 л", "sunflower-oil-1l"),
    ("Kungaboqar yogʻi 1 litr", "sunflower-oil-1l"),
    ("Говядина (мякоть) 1 кг", "beef-1kg"),
    ("Mol goʻshti", "beef-1kg"),
    ("Сахар-песок 1 кг", "sugar-1kg"),
    ("Яйца куриные С1 10 шт", "eggs-10"),
    ("Kartoshka", "potato-1kg"),
    ("Paracetamol 500 mg N10", "paracetamol-500-10"),
    ("Цемент М400 50 кг", "cement-m400-50kg"),
])
def test_matches_same_product_across_languages(matcher, title, slug):
    r = matcher.match(title)
    assert r.status == "matched", (title, r.reason, r.candidates)
    assert r.product_slug == slug


@pytest.mark.parametrize("title", [
    "Un 1-nav 50 kg",          # different grade
    "Мука в/с 2 кг",           # different pack size
    "Un oliy nav 25 kg",
    "Sement M500 50 kg",
    "Парацетамол 200 мг №10",
    "Qoʻy goʻshti 1 kg",       # lamb, not beef
])
def test_rejects_near_misses(matcher, title):
    r = matcher.match(title)
    assert r.product_slug is None, (title, r)


def test_unrelated_title_is_unmatched(matcher):
    assert matcher.match("iPhone 15 Pro 256 GB").status == "unmatched"
