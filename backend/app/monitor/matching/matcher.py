"""Match raw listing titles to canonical products.

Score = 0.45·cosine(embedding) + 0.35·fuzzy(token_set_ratio) + 0.20·attribute agreement.
Hard rules come first: the product's required tokens must be present, and a size, grade or dosage that
contradicts the canonical product rejects the match (a 25 kg bag is not a 50 kg bag, M500 is not M400).
Prices are only comparable between identical products, so a rejection is better than a near-miss.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from rapidfuzz import fuzz

from ..catalog import PRODUCTS, CanonicalProduct
from .embeddings import EmbeddingProvider, get_embeddings
from .normalize import Attributes, extract_attributes, normalize

ACCEPT = 0.62
PER_UNIT_SIZES = {("kg", 1.0), ("l", 1.0)}  # sold "per kg/l": a missing size is acceptable


@dataclass
class MatchResult:
    product_slug: str | None
    score: float
    status: str  # matched | unmatched | rejected
    method: str
    reason: str
    attrs: dict
    candidates: list[dict]


def canonical_text(p: CanonicalProduct) -> str:
    size = f"{p.size_value:g} {p.size_unit}"
    grade = f" {p.grade}" if p.grade else ""
    dosage = f" {p.dosage_mg} mg" if p.dosage_mg else ""
    return f"{p.name_uz} {p.name_ru} {p.name_en}{grade}{dosage} {size}"


def _attr_check(p: CanonicalProduct, a: Attributes) -> tuple[float, str | None]:
    """Returns (agreement 0..1, rejection reason or None)."""
    if not p.required <= a.tokens:
        return 0.0, f"missing {'/'.join(sorted(p.required - a.tokens))}"
    score, checks = 0.0, 0
    if a.size_unit is not None:
        checks += 1
        if a.size_unit != p.size_unit or abs((a.size_value or 0) - p.size_value) > 1e-6:
            return 0.0, f"size {a.size_value:g} {a.size_unit} ≠ {p.size_value:g} {p.size_unit}"
        score += 1
    elif (p.size_unit, p.size_value) not in PER_UNIT_SIZES:
        return 0.0, "size missing for a packaged product"
    if p.grade:
        checks += 1
        if a.grade and a.grade != p.grade:
            return 0.0, f"grade {a.grade} ≠ {p.grade}"
        score += 1 if a.grade == p.grade else 0.4
    elif a.grade in ("nav1", "nav2"):
        return 0.0, f"grade {a.grade} not tracked"
    if p.dosage_mg:
        checks += 1
        if a.dosage_mg and a.dosage_mg != p.dosage_mg:
            return 0.0, f"dosage {a.dosage_mg} mg ≠ {p.dosage_mg} mg"
        score += 1 if a.dosage_mg == p.dosage_mg else 0.4
    if p.category == "food" and ({"qoygosht"} & a.tokens) and p.slug.startswith("beef"):
        return 0.0, "different meat"
    return (score / checks if checks else 0.7), None


class Matcher:
    def __init__(self, products: list[CanonicalProduct] | None = None, embeddings: EmbeddingProvider | None = None):
        self.products = products or PRODUCTS
        self.emb = embeddings or get_embeddings()
        self.texts = [canonical_text(p) for p in self.products]
        self.norm = [normalize(t) for t in self.texts]
        self.matrix = self.emb.embed(self.texts)

    def product_vectors(self) -> dict[str, list[float]]:
        return {p.slug: self.matrix[i].round(5).tolist() for i, p in enumerate(self.products)}

    def match(self, title: str, extra_attrs: Attributes | None = None) -> MatchResult:
        attrs = extra_attrs or extract_attributes(title)
        q_norm = normalize(title)
        q_vec = self.emb.embed([title])[0]
        sims = self.matrix @ q_vec
        cands = []
        for i, p in enumerate(self.products):
            agree, reject = _attr_check(p, attrs)
            fz = fuzz.token_set_ratio(q_norm, self.norm[i]) / 100
            cos = float(max(0.0, sims[i]))
            score = 0.0 if reject else 0.45 * cos + 0.35 * fz + 0.20 * agree
            cands.append({"slug": p.slug, "score": round(score, 4), "cosine": round(cos, 4), "fuzzy": round(fz, 4),
                          "attr": round(agree, 3), "reject": reject})
        cands.sort(key=lambda c: c["score"], reverse=True)
        best = cands[0]
        method = f"rules+{self.emb.name}+fuzzy"
        if best["score"] >= ACCEPT:
            return MatchResult(best["slug"], best["score"], "matched", method, "ok", attrs.as_dict(), cands[:3])
        # explain the most plausible candidate (by raw similarity) so a reviewer sees why it was refused
        near = max(cands, key=lambda c: 0.55 * c["cosine"] + 0.45 * c["fuzzy"])
        if near["reject"] and (near["cosine"] > 0.45 or near["fuzzy"] > 0.6):
            return MatchResult(None, near["score"], "rejected", method, f"{near['slug']}: {near['reject']}", attrs.as_dict(), cands[:3])
        return MatchResult(None, best["score"], "unmatched", method, "no candidate above threshold", attrs.as_dict(), cands[:3])


def cosine(a, b) -> float:
    a, b = np.asarray(a, dtype=np.float32), np.asarray(b, dtype=np.float32)
    return float(a @ b / ((np.linalg.norm(a) * np.linalg.norm(b)) or 1))
