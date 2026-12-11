"""Search provider abstraction for supplier discovery.

Implemented:
- SearxngSearch: a self-hosted SearXNG instance (open-source metasearch, JSON API `/search?format=json`).
  You control it, so automated access is permitted by your own configuration.
Not implemented (require commercial agreements / ToS review before use): Alibaba, Made-in-China,
Global Sources, IndiaMART, Europages, Kompass APIs. We do NOT scrape these sites.
"""
from __future__ import annotations

import json
import os
import urllib.parse
import urllib.request
from dataclasses import dataclass

from .base import Health, IntegrationUnavailable, RateLimiter, with_retries

# Multilingual query terms used by the Global Research Agent
QUERY_TEMPLATES = {
    "en": ["{product} manufacturer", "{product} factory wholesale export", "{product} supplier OEM"],
    "zh": ["{product} 厂家", "{product} 生产厂家 批发"],
    "tr": ["{product} üretici", "{product} toptan imalatçı"],
    "ru": ["{product} производитель", "{product} оптом завод"],
}


@dataclass
class SearchHit:
    title: str
    url: str
    snippet: str
    engine: str


class SearchProvider:
    name = "none"

    def search(self, query: str, language: str = "en", limit: int = 10) -> list[SearchHit]:
        raise IntegrationUnavailable("No search provider configured (set SEARCH_PROVIDER=searxng and SEARXNG_URL)")

    def health(self) -> Health:
        return Health(self.name, False, False, "not configured")


class SearxngSearch(SearchProvider):
    name = "searxng"

    def __init__(self, base_url: str):
        self.base_url = base_url.rstrip("/")
        self.limiter = RateLimiter(int(os.getenv("SEARCH_RATE_PER_MIN", "30")))

    def search(self, query, language="en", limit=10):
        self.limiter.acquire()
        url = f"{self.base_url}/search?" + urllib.parse.urlencode({"q": query, "format": "json", "language": language})

        def call():
            with urllib.request.urlopen(urllib.request.Request(url, headers={"user-agent": "BTWMarket/0.1"}), timeout=20) as r:
                return json.loads(r.read())

        data = with_retries(call)
        return [SearchHit(x.get("title", ""), x.get("url", ""), x.get("content", ""), x.get("engine", "")) for x in data.get("results", [])[:limit]]

    def health(self):
        try:
            self.search("test", limit=1)
            return Health(self.name, True, True)
        except Exception as exc:
            return Health(self.name, True, False, str(exc))


def get_search_provider() -> SearchProvider:
    if os.getenv("SEARCH_PROVIDER", "none") == "searxng" and os.getenv("SEARXNG_URL"):
        return SearxngSearch(os.environ["SEARXNG_URL"])
    return SearchProvider()


def build_queries(product: str, languages=("en", "zh", "tr", "ru"), translations: dict | None = None) -> list[tuple[str, str]]:
    """translations: optional {lang: translated product name} produced by the LLM."""
    out = []
    for lang in languages:
        name = (translations or {}).get(lang, product)
        if lang != "en" and lang not in (translations or {}):
            continue  # don't send English product names with foreign templates
        out += [(t.format(product=name), lang) for t in QUERY_TEMPLATES[lang]]
    return out


def normalize_domain(url: str) -> str:
    host = urllib.parse.urlparse(url if "://" in url else "http://" + url).hostname or ""
    return host.lower().removeprefix("www.")


def dedupe_hits(hits: list[SearchHit]) -> dict[str, list[SearchHit]]:
    """Group results by company domain so one company found via many pages is one candidate."""
    groups: dict[str, list[SearchHit]] = {}
    for h in hits:
        groups.setdefault(normalize_domain(h.url), []).append(h)
    return groups


MARKETPLACE_DOMAINS = {"alibaba.com", "made-in-china.com", "globalsources.com", "indiamart.com", "europages.com", "kompass.com", "1688.com"}


def classify_hit_type(domain: str, text: str) -> str:
    t = text.lower()
    if any(domain.endswith(m) for m in MARKETPLACE_DOMAINS):
        return "marketplace_listing"
    if any(w in t for w in ("factory", "manufacturer", "厂家", "üretici", "производитель", "oem")):
        return "claims_manufacturer"
    if any(w in t for w in ("distributor", "wholesale", "trading", "дистрибьютор", "toptan")):
        return "distributor_or_wholesaler"
    return "unknown"
