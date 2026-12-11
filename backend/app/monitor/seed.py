"""Idempotent Monitor seed + scheduled refresh.

    python -m app.monitor.seed            # first run: reference data, demo source, 180 days of history, detection
                                          # later runs: only the days missing up to today
    python -m app.monitor.seed --reset    # wipe Monitor data and rebuild the demo

Optional demo login for the regulator dashboard: MONITOR_DEMO_EMAIL / MONITOR_DEMO_PASSWORD (.env).
"""
from __future__ import annotations

import logging
import os
import sys
from datetime import date, timedelta

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from ..core import engine, hash_password
from ..models import tables as T
from .ingest.base import Source
from .ingest.demo import DemoSource
from .ingest.web import CsvSource, PlaywrightListingSource
from .models import (MonitorCase, MonitorDailyPrice, MonitorListing, MonitorPriceObservation, MonitorRun, MonitorSeller,
                     MonitorSource)
from .pipeline import run_pipeline

log = logging.getLogger("monitor.seed")


def build_source(row: MonitorSource) -> Source:
    if row.kind == "demo":
        return DemoSource(anchor=date.fromisoformat(row.config["anchor"]), seed=int(row.config.get("seed", 2026)))
    if row.kind == "playwright":
        return PlaywrightListingSource(row.id, row.config, row.min_interval_s)
    if row.kind == "csv":
        return CsvSource(row.id, url=row.base_url)
    raise ValueError(f"unknown source kind {row.kind}")


def ensure_sources(db: Session, today: date) -> None:
    if not db.get(MonitorSource, "demo"):
        db.add(MonitorSource(id="demo", name="Demo marketplace (synthetic, offline)", kind="demo", enabled=True,
                             config={"anchor": today.isoformat(), "seed": 2026}, min_interval_s=0))
    if not db.get(MonitorSource, "open-data-csv"):
        db.add(MonitorSource(id="open-data-csv", name="Open data CSV import", kind="csv", enabled=False,
                             base_url=os.getenv("MONITOR_CSV_URL") or None, config={}, min_interval_s=5))
    if not db.get(MonitorSource, "marketplace-web"):
        db.add(MonitorSource(id="marketplace-web", name="Marketplace scraper (Playwright, configure selectors first)", kind="playwright",
                             enabled=False, base_url=None, min_interval_s=3,
                             config={"start_urls": [], "item": ".product-card", "title": ".title", "price": ".price",
                                     "old_price": ".old-price", "seller": ".seller", "region_code": "UZ-TK", "max_pages": 3}))
    db.flush()


def ensure_demo_user(db: Session) -> None:
    email, pw = os.getenv("MONITOR_DEMO_EMAIL"), os.getenv("MONITOR_DEMO_PASSWORD")
    if email and pw and not db.scalar(select(T.User).where(T.User.email == email.lower())):
        db.add(T.User(email=email.lower(), full_name="Demo regulator", password_hash=hash_password(pw), platform_role="regulator", locale="uz"))


def reset(db: Session) -> None:
    for model in (MonitorCase, MonitorDailyPrice, MonitorPriceObservation, MonitorListing, MonitorSeller, MonitorRun):
        db.execute(delete(model))
    db.execute(delete(MonitorSource))
    db.flush()


def refresh(db: Session, today: date | None = None, notify: bool = True) -> MonitorRun | None:
    """Bring every enabled source up to `today` and run detection. Used by the seed and by Celery beat."""
    today = today or date.today()
    ensure_sources(db, today)
    sources = [(r, build_source(r)) for r in db.scalars(select(MonitorSource).where(MonitorSource.enabled.is_(True)))]
    last = db.scalar(select(func.max(MonitorPriceObservation.observed_on)))
    days = int(os.getenv("MONITOR_DEMO_DAYS", "180"))
    if last is None:
        since, notify = today - timedelta(days=days - 1), False  # first load: build history quietly
    elif last >= today:
        since = today  # re-scrape today (prices can change during the day)
    else:
        since = last + timedelta(days=1)
    return run_pipeline(db, sources, since=since, as_of=today, notify=notify)


def main(argv: list[str]) -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    with Session(engine()) as db:
        if "--reset" in argv:
            reset(db)
        ensure_demo_user(db)
        run = refresh(db)
        db.commit()
        print(f"Monitor seed: {run.status if run else 'skipped'} {run.stats if run else ''} {run.error or '' if run else ''}")


if __name__ == "__main__":
    main(sys.argv[1:])
