"""Deterministic synthetic marketplace so the Monitor demo works offline.

Every price is a pure function of (seed, listing, day). Any date range can be regenerated, and a daily
scheduled run simply continues the same world. Titles mix Uzbek Latin, Uzbek Cyrillic, Russian and English,
and include near-miss products (wrong grade or size), dirty values (typos ×10, zeros) and duplicate reports,
so matching and cleaning have real work to do.

Planted scenarios, relative to the anchor date (the day the demo was seeded):
  * Samarqand, flour 50 kg: 4 of 6 sellers raise prices ~25 % over the last 3 days (spike + coordination).
  * Toshkent shahri, sunflower oil: one seller marks up 30 %, then advertises "−20 %" (fake discount).
  * Navoiy, beef: one shop prices 45 % above the market for 4 days (seller outlier).
  * Qoraqalpogʻiston, cement: persistently ~20 % above the national level (regional gap).
  * Fargʻona, paracetamol: 3 of 4 pharmacies lift prices ~14 % within two days, 9 days ago.
"""
from __future__ import annotations

import hashlib
import math
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Iterable

from ..catalog import PRODUCTS, REGIONS, CanonicalProduct, Region
from .base import RawObservation, Source

TITLES: dict[str, list[str]] = {
    "flour-premium-50kg": ["Un oliy nav 50 kg", "Мука в/с 50кг", "Мука высший сорт 50 кг", "Ун олий нав 50 кг", "MUKA VYSSHIY SORT 50KG",
                           "Flour premium grade 50 kg", "Un premium, 50 kg qop"],
    "sunflower-oil-1l": ["Kungaboqar yogʻi 1 l", "Масло подсолнечное рафинированное 1 л", "Кунгабоқар ёғи 1 литр", "Sunflower oil 1L",
                         "Подсолнечное масло 1л"],
    "beef-1kg": ["Mol goʻshti 1 kg", "Говядина 1 кг", "Мол гўшти", "Beef, 1 kg", "Говядина мякоть кг"],
    "sugar-1kg": ["Shakar 1 kg", "Сахар-песок 1 кг", "Шакар 1 кг", "Sugar 1kg"],
    "rice-1kg": ["Guruch lazer 1 kg", "Рис лазер 1 кг", "Гуруч 1 кг", "Rice 1 kg"],
    "eggs-10": ["Tuxum C1, 10 dona", "Яйца куриные С1 10 шт", "Тухум 10 та", "Eggs 10 pcs"],
    "milk-1l": ["Sut 2.5% 1 l", "Молоко 2,5% 1 л", "Сут 1 литр", "Milk 1L"],
    "potato-1kg": ["Kartoshka 1 kg", "Картофель кг", "Картошка 1 кг", "Potatoes 1 kg"],
    "paracetamol-500-10": ["Paratsetamol 500 mg №10", "Парацетамол 500 мг №10 табл.", "Paracetamol 500 mg N10", "Парацетамол таблетки 500мг x10"],
    "cement-m400-50kg": ["Sement M400 50 kg", "Цемент М400 50 кг", "Портландцемент ПЦ 400 Д20, 50кг", "Cement M400 50kg"],
}
# Listings a matcher must NOT attach to the basket (different grade, size or product).
NEAR_MISSES = ["Un 1-nav 50 kg", "Мука в/с 2 кг", "Un oliy nav 25 kg", "Sement M500 50 kg", "Парацетамол 200 мг №10",
               "Qoʻy goʻshti 1 kg", "Sut 900 ml", "Масло сливочное 200 г"]
BRANDS = ["", "", "", "Doni Sharq", "Oq Bugʻdoy", "Zarafshon", "Tilla Don", "Bahor", "Toza", "Yashil Vodiy"]
SHOP_A = ["Baraka", "Nur", "Oila", "Sharq", "Yangi", "Dehqon", "Ishonch", "Barakat", "Sahiy", "Zamin", "Mehr", "Diyor"]
SHOP_B = ["Savdo", "Market", "Bozor", "Doʻkon", "Plus", "Trade", "Mart"]


def _u(*parts) -> float:
    """Deterministic uniform [0,1) from any parts."""
    h = hashlib.blake2b("|".join(map(str, parts)).encode(), digest_size=8).digest()
    return int.from_bytes(h, "little") / 2**64


def _n(*parts) -> float:
    """Deterministic standard normal (Box–Muller)."""
    u1, u2 = max(_u(*parts, "a"), 1e-12), _u(*parts, "b")
    return math.sqrt(-2 * math.log(u1)) * math.cos(2 * math.pi * u2)


@dataclass
class DemoListing:
    id: str
    seller_id: str
    seller_name: str
    seller_kind: str
    region: Region
    product: CanonicalProduct | None
    title: str
    level: float  # seller's price level vs market
    idx: int  # seller index inside its market


def _sellers_for(p: CanonicalProduct, r: Region) -> int:
    if p.slug == "flour-premium-50kg" and r.code == "UZ-SA":
        return 6
    if p.slug == "paracetamol-500-10" and r.code == "UZ-FA":
        return 4
    base = {"medicine": 4, "construction": 3}.get(p.category, 5)
    return base + int(_u("n", p.slug, r.code) * 3)


class DemoSource(Source):
    id = "demo"
    kind = "demo"

    def __init__(self, anchor: date, seed: int = 2026, regions: list[Region] | None = None,
                 products: list[CanonicalProduct] | None = None, coverage: float = 0.93):
        self.anchor, self.seed, self.coverage = anchor, seed, coverage
        self.regions = regions or REGIONS
        self.products = products or PRODUCTS
        self.listings = self._build_listings()

    def _build_listings(self) -> list[DemoListing]:
        out = []
        for r in self.regions:
            for p in self.products:
                for i in range(_sellers_for(p, r)):
                    kind = "pharmacy" if p.category == "medicine" else "wholesale" if p.category == "construction" else ("bazaar" if i % 3 == 2 else "retail")
                    a = SHOP_A[int(_u("a", r.code, p.category, i) * len(SHOP_A))]
                    b = SHOP_B[int(_u("b", r.code, p.category, i) * len(SHOP_B))]
                    name = f"Dorixona {a}" if kind == "pharmacy" else f"{a} Qurilish" if kind == "wholesale" else f"{a} {b}"
                    sid = f"{r.code}-{p.category}-{i}"
                    variants = TITLES[p.slug]
                    title = variants[int(_u("t", p.slug, r.code, i) * len(variants))]
                    brand = BRANDS[int(_u("br", p.slug, r.code, i) * len(BRANDS))] if p.category == "food" else ""
                    if brand:
                        title = f"{title} {brand}" if _u("bo", sid) > 0.5 else f"{brand} — {title}"
                    out.append(DemoListing(f"{sid}-{p.slug}", sid, f"{name} ({r.short})", kind, r, p, title,
                                           level=1 + 0.035 * _n("lvl", sid, p.slug), idx=i))
            # near-miss listings: real-looking titles that are different products
            for j, t in enumerate(NEAR_MISSES):
                if _u("nm", r.code, j) < 0.35:
                    sid = f"{r.code}-food-0"
                    out.append(DemoListing(f"{sid}-nm{j}", sid, f"{SHOP_A[j % len(SHOP_A)]} Market ({r.short})", "retail", r, None, t, 1.0, 0))
        return out

    # ---------------- price model ----------------
    def _scenario(self, l: DemoListing, d: date) -> tuple[float, float | None]:
        """Returns (multiplier, advertised old-price multiplier or None)."""
        k = (d - self.anchor).days  # 0 = anchor day, negative = past
        p, r = l.product.slug if l.product else "", l.region.code
        if p == "flour-premium-50kg" and r == "UZ-SA" and l.idx < 4:
            start = -3 + (l.idx % 2)  # onsets one day apart
            if k >= start:
                ramp = min(1.0, (k - start + 1) / (3 - (l.idx % 2)))
                return 1 + (0.24 + 0.012 * l.idx) * ramp, None
        if p == "sunflower-oil-1l" and r == "UZ-TK" and l.idx == 0:
            if k >= -5:
                return 1.04, 1.30 * 1.0  # "was" = the inflated price, now "−20 %"
            if k >= -17:
                return 1.30, None
        if p == "sunflower-oil-1l" and r == "UZ-TK" and l.idx == 1 and k >= -4:
            return 0.86, 1.0  # a genuine 14 % promotion
        if p == "beef-1kg" and r == "UZ-NW" and l.idx == 2 and k >= -3:
            return 1.45, None
        if p == "cement-m400-50kg" and r == "UZ-QR":
            return 1.15, None
        if p == "paracetamol-500-10" and r == "UZ-FA" and l.idx < 3 and k >= -9 - (l.idx % 2):
            return 1.14, None
        return 1.0, None

    def price(self, l: DemoListing, d: date) -> tuple[float, float | None] | None:
        if l.product is None:  # near-miss listing: plausible price, never in the basket
            return round(40_000 * (1 + 0.6 * _u("nmp", l.id)) * (1 + 0.01 * _n("nmn", l.id, d)), -2), None
        p = l.product
        t = (d - date(2026, 1, 1)).days
        inflation = math.exp(0.0085 / 30 * t)  # ≈ 10 % a year
        seasonal = 1.0
        if p.seasonal:
            m, frac = d.month - 1, (d.day - 1) / 30
            seasonal = p.seasonal[m] * (1 - frac) + p.seasonal[(m + 1) % 12] * frac
        # smooth seller-specific wander (sum of slow sines) + daily noise
        phase = _u("ph", l.id) * 2 * math.pi
        wander = 0.012 * math.sin(t / 23 + phase) + 0.006 * math.sin(t / 7.3 + 2 * phase)
        noise = p.volatility * _n("d", l.id, d.isoformat())
        mult, was = self._scenario(l, d)
        price = p.base_price * l.region.price_level * l.level * inflation * seasonal * (1 + wander + noise) * mult
        step = 100 if p.base_price >= 10_000 else 50
        price = round(price / step) * step
        old = round(price / mult * was / step) * step if was else None
        if old is not None and l.product.slug == "sunflower-oil-1l" and l.idx == 0:
            old = round(price / 1.04 * 1.30 / step) * step  # strike-through shows the marked-up price
        return float(price), (float(old) if old else None)

    def fetch(self, since: date | None, until: date | None = None) -> Iterable[RawObservation]:
        until = until or self.anchor
        since = since or until - timedelta(days=179)
        d = since
        while d <= until:
            for l in self.listings:
                if _u("cov", l.id, d) > self.coverage:
                    continue  # seller didn't publish that day
                pr = self.price(l, d)
                if pr is None:
                    continue
                price, old = pr
                dirty = _u("dirty", l.id, d)
                if dirty < 0.0015:
                    price *= 10  # typo: an extra zero
                elif dirty < 0.0025:
                    price = 0.0
                obs = RawObservation(l.seller_id, l.seller_name, l.id, l.title, d, price, l.region.code, l.seller_kind,
                                     f"demo://{l.id}", old)
                yield obs
                if _u("dup", l.id, d) < 0.02:
                    yield obs  # duplicate report of the same listing on the same day
            d += timedelta(days=1)
