"""Network sources: a configurable Playwright scraper and a CSV/open-data importer.

PlaywrightListingSource is disabled until an admin configures it for a site whose terms allow automated
collection. It checks robots.txt before every page, honours Crawl-delay, waits at least `min_interval_s`
between requests, and stops at `max_pages`. Selectors are configuration, not code:

    {"start_urls": ["https://example.uz/catalog/flour"], "item": ".product-card", "title": ".name",
     "price": ".price", "old_price": ".price-old", "seller": ".shop", "region_code": "UZ-TK",
     "next": "a.next", "max_pages": 5}
"""
from __future__ import annotations

import csv
import io
import re
import urllib.request
from datetime import date
from typing import Iterable

from .base import USER_AGENT, RateLimiter, RawObservation, RobotsGuard, Source

_NUM = re.compile(r"[^\d.,]")


def parse_price(text: str | None) -> float | None:
    if not text:
        return None
    s = _NUM.sub("", text.replace(" ", " ").replace(" ", ""))
    if not s:
        return None
    if s.count(",") and s.count("."):
        s = s.replace(",", "")
    elif s.count(",") == 1 and len(s.split(",")[1]) <= 2:
        s = s.replace(",", ".")
    else:
        s = s.replace(",", "")
    try:
        return float(s)
    except ValueError:
        return None


class PlaywrightListingSource(Source):
    kind = "playwright"

    def __init__(self, source_id: str, config: dict, min_interval_s: float = 3.0):
        self.id, self.cfg = source_id, config
        self.robots, self.limiter = RobotsGuard(), RateLimiter(min_interval_s)

    def fetch(self, since: date | None, until: date | None = None) -> Iterable[RawObservation]:
        try:
            from playwright.sync_api import sync_playwright  # optional: requirements-scrape.txt
        except ImportError as e:
            raise RuntimeError("Playwright is not installed (use the `scraper` compose profile)") from e
        today = date.today()
        c = self.cfg
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            page = browser.new_page(user_agent=USER_AGENT)
            for url in c.get("start_urls", []):
                pages = 0
                while url and pages < int(c.get("max_pages", 3)):
                    self.robots.check(url)
                    self.limiter.wait(url, self.robots.crawl_delay(url))
                    page.goto(url, wait_until="domcontentloaded", timeout=30_000)
                    for el in page.query_selector_all(c["item"]):
                        title = (el.query_selector(c["title"]) or el).inner_text().strip()
                        price = parse_price((el.query_selector(c["price"]) or el).inner_text())
                        old_el = el.query_selector(c["old_price"]) if c.get("old_price") else None
                        seller_el = el.query_selector(c["seller"]) if c.get("seller") else None
                        link = el.query_selector("a")
                        href = link.get_attribute("href") if link else None
                        if not title or not price:
                            continue
                        seller = seller_el.inner_text().strip() if seller_el else c.get("seller_name", self.id)
                        yield RawObservation(seller_external_id=seller.lower()[:120], seller_name=seller[:200],
                                             listing_external_id=(href or title)[:200], title=title[:500], day=today, price=price,
                                             region_code=c.get("region_code"), url=href, old_price=parse_price(old_el.inner_text()) if old_el else None)
                    nxt = page.query_selector(c["next"]) if c.get("next") else None
                    url = nxt.get_attribute("href") if nxt else None
                    if url and url.startswith("/"):
                        from urllib.parse import urljoin
                        url = urljoin(page.url, url)
                    pages += 1
            browser.close()


class CsvSource(Source):
    """Open-data or partner CSV with columns: date,seller,region_code,title,price[,old_price,url,listing_id]."""
    kind = "csv"

    def __init__(self, source_id: str, url: str | None = None, text: str | None = None):
        self.id, self.url, self.text = source_id, url, text

    def fetch(self, since: date | None, until: date | None = None) -> Iterable[RawObservation]:
        data = self.text
        if data is None and self.url:
            RobotsGuard().check(self.url)
            req = urllib.request.Request(self.url, headers={"user-agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=60) as r:
                data = r.read().decode("utf-8-sig")
        for row in csv.DictReader(io.StringIO(data or "")):
            d = date.fromisoformat(row["date"][:10])
            if (since and d < since) or (until and d > until):
                continue
            price = parse_price(row.get("price"))
            if not price:
                continue
            yield RawObservation(row["seller"].lower()[:120], row["seller"][:200], (row.get("listing_id") or f"{row['seller']}|{row['title']}")[:200],
                                 row["title"][:500], d, price, row.get("region_code") or None, url=row.get("url") or None,
                                 old_price=parse_price(row.get("old_price")))
