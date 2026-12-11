"""Source interface plus the politeness rules every network source must follow:
robots.txt is checked before each URL, and requests to one host are spaced by `min_interval_s`."""
from __future__ import annotations

import time
import urllib.parse
import urllib.robotparser
from dataclasses import dataclass
from datetime import date
from typing import Iterable

USER_AGENT = "BTWMarketMonitorBot/0.1 (+price monitoring for public-interest research)"


@dataclass
class RawObservation:
    seller_external_id: str
    seller_name: str
    listing_external_id: str
    title: str
    day: date
    price: float
    region_code: str | None = None
    seller_kind: str = "retail"
    url: str | None = None
    old_price: float | None = None
    currency: str = "UZS"


class Source:
    id: str = "base"
    kind: str = "base"

    def fetch(self, since: date | None, until: date | None = None) -> Iterable[RawObservation]:  # pragma: no cover
        raise NotImplementedError


class RobotsDisallowed(RuntimeError):
    pass


class RobotsGuard:
    """Caches robots.txt per host. When robots.txt cannot be fetched we treat the site as disallowed."""

    def __init__(self, user_agent: str = USER_AGENT):
        self.ua = user_agent
        self._cache: dict[str, urllib.robotparser.RobotFileParser | None] = {}

    def _parser(self, url: str):
        parts = urllib.parse.urlsplit(url)
        host = f"{parts.scheme}://{parts.netloc}"
        if host not in self._cache:
            rp = urllib.robotparser.RobotFileParser(host + "/robots.txt")
            try:
                rp.read()
                self._cache[host] = rp
            except Exception:  # noqa: BLE001
                self._cache[host] = None
        return self._cache[host]

    def check(self, url: str) -> None:
        rp = self._parser(url)
        if rp is None or not rp.can_fetch(self.ua, url):
            raise RobotsDisallowed(f"robots.txt does not allow {url}")

    def crawl_delay(self, url: str) -> float | None:
        rp = self._parser(url)
        d = rp.crawl_delay(self.ua) if rp else None
        return float(d) if d else None


class RateLimiter:
    def __init__(self, min_interval_s: float = 2.0):
        self.min_interval = min_interval_s
        self._last: dict[str, float] = {}

    def wait(self, url: str, override: float | None = None) -> None:
        host = urllib.parse.urlsplit(url).netloc
        gap = max(self.min_interval, override or 0)
        elapsed = time.monotonic() - self._last.get(host, 0)
        if elapsed < gap:
            time.sleep(gap - elapsed)
        self._last[host] = time.monotonic()
