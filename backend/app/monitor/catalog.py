"""Reference data for BTWMarket Monitor: the essential-goods basket and Uzbekistan's 14 regions.

Prices are typical retail levels in so'm (late 2026) and only seed the demo generator.
`basket_qty` is the Laspeyres base quantity: monthly consumption of a household of five.
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class CanonicalProduct:
    slug: str
    name_uz: str
    name_ru: str
    name_en: str
    category: str  # food | medicine | construction
    size_value: float
    size_unit: str  # kg | l | pcs
    basket_qty: float
    base_price: float  # so'm, demo seed only
    # tokens after normalization (see matching.normalize) that a listing title must contain
    required: frozenset[str]
    grade: str | None = None  # "oliy", "nav1", "m400"...
    dosage_mg: int | None = None
    volatility: float = 0.006  # daily noise for the demo generator
    seasonal: tuple[float, ...] = field(default=())  # 12 monthly multipliers (demo only)


PRODUCTS: list[CanonicalProduct] = [
    CanonicalProduct("flour-premium-50kg", "Un, oliy nav", "Мука высшего сорта", "Wheat flour, premium", "food",
                     50, "kg", 0.5, 330_000, frozenset({"un"}), grade="oliy", volatility=0.004),
    CanonicalProduct("sunflower-oil-1l", "Kungaboqar yogʻi", "Масло подсолнечное", "Sunflower oil", "food",
                     1, "l", 4, 22_000, frozenset({"yog", "kungaboqar"}), volatility=0.005),
    CanonicalProduct("beef-1kg", "Mol goʻshti", "Говядина", "Beef", "food",
                     1, "kg", 6, 110_000, frozenset({"molgosht"}), volatility=0.006),
    CanonicalProduct("sugar-1kg", "Shakar", "Сахар", "Sugar", "food",
                     1, "kg", 4, 14_000, frozenset({"shakar"}), volatility=0.005),
    CanonicalProduct("rice-1kg", "Guruch", "Рис", "Rice", "food",
                     1, "kg", 6, 19_000, frozenset({"guruch"}), volatility=0.005),
    CanonicalProduct("eggs-10", "Tuxum, 10 dona", "Яйца, 10 шт", "Eggs, 10 pcs", "food",
                     10, "pcs", 6, 16_000, frozenset({"tuxum"}), volatility=0.008,
                     seasonal=(1.06, 1.05, 1.02, 0.98, 0.95, 0.93, 0.93, 0.95, 0.98, 1.01, 1.04, 1.07)),
    CanonicalProduct("milk-1l", "Sut", "Молоко", "Milk", "food",
                     1, "l", 20, 12_000, frozenset({"sut"}), volatility=0.004),
    CanonicalProduct("potato-1kg", "Kartoshka", "Картофель", "Potatoes", "food",
                     1, "kg", 15, 6_000, frozenset({"kartoshka"}), volatility=0.01,
                     seasonal=(1.08, 1.12, 1.18, 1.25, 1.2, 1.0, 0.85, 0.8, 0.82, 0.86, 0.92, 1.0)),
    CanonicalProduct("paracetamol-500-10", "Paratsetamol 500 mg, №10", "Парацетамол 500 мг №10", "Paracetamol 500 mg ×10", "medicine",
                     10, "pcs", 1, 3_500, frozenset({"paratsetamol"}), dosage_mg=500, volatility=0.003),
    CanonicalProduct("cement-m400-50kg", "Sement M400", "Цемент М400", "Cement M400", "construction",
                     50, "kg", 0.5, 55_000, frozenset({"sement"}), grade="m400", volatility=0.005),
]
PRODUCT_BY_SLUG = {p.slug: p for p in PRODUCTS}


@dataclass(frozen=True)
class Region:
    code: str
    name_uz: str
    name_ru: str
    name_en: str
    short: str
    col: int  # tile-map position (≈ longitude)
    row: int  # (≈ latitude)
    price_level: float  # demo seed: regional price multiplier
    population_k: int


REGIONS: list[Region] = [
    Region("UZ-QR", "Qoraqalpogʻiston", "Каракалпакстан", "Karakalpakstan", "QQR", 0, 0, 1.05, 2_000),
    Region("UZ-NW", "Navoiy", "Навои", "Navoiy", "NAV", 2, 0, 1.02, 1_050),
    Region("UZ-TK", "Toshkent shahri", "г. Ташкент", "Tashkent city", "TSH", 5, 0, 1.06, 3_000),
    Region("UZ-TO", "Toshkent viloyati", "Ташкентская обл.", "Tashkent region", "TOV", 6, 0, 1.01, 3_000),
    Region("UZ-NG", "Namangan", "Наманган", "Namangan", "NAM", 7, 0, 0.97, 3_000),
    Region("UZ-AN", "Andijon", "Андижан", "Andijan", "AND", 8, 0, 0.96, 3_300),
    Region("UZ-XO", "Xorazm", "Хорезм", "Khorezm", "XOR", 1, 1, 1.03, 1_950),
    Region("UZ-BU", "Buxoro", "Бухара", "Bukhara", "BUX", 2, 1, 0.99, 2_000),
    Region("UZ-SA", "Samarqand", "Самарканд", "Samarkand", "SAM", 3, 1, 1.0, 4_100),
    Region("UZ-JI", "Jizzax", "Джизак", "Jizzakh", "JIZ", 4, 1, 1.0, 1_450),
    Region("UZ-SI", "Sirdaryo", "Сырдарья", "Syrdarya", "SIR", 5, 1, 0.99, 900),
    Region("UZ-FA", "Fargʻona", "Фергана", "Fergana", "FAR", 7, 1, 0.97, 4_000),
    Region("UZ-QA", "Qashqadaryo", "Кашкадарья", "Kashkadarya", "QAS", 3, 2, 1.0, 3_500),
    Region("UZ-SU", "Surxondaryo", "Сурхандарья", "Surkhandarya", "SUR", 4, 2, 1.03, 2_800),
]
REGION_BY_CODE = {r.code: r for r in REGIONS}
