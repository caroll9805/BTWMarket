"""BTWMarket Monitor tables. Portable (PostgreSQL + SQLite for tests).

On PostgreSQL with TimescaleDB, `monitor_price_observations` is turned into a hypertable and
`monitor_products.embedding_vec` (pgvector) is added by migration 0004 when the extensions exist.
"""
from __future__ import annotations

import uuid
from datetime import date, datetime

from sqlalchemy import Boolean, Date, DateTime, Float, ForeignKey, Index, Integer, Numeric, String, Text, UniqueConstraint, func
from sqlalchemy import Uuid
from sqlalchemy.orm import Mapped, mapped_column

from ..models.tables import Base, JSONType, TimestampMixin, pk


class MonitorProduct(Base, TimestampMixin):
    __tablename__ = "monitor_products"
    slug: Mapped[str] = mapped_column(String(60), primary_key=True)
    name_uz: Mapped[str] = mapped_column(String(200))
    name_ru: Mapped[str] = mapped_column(String(200))
    name_en: Mapped[str] = mapped_column(String(200))
    category: Mapped[str] = mapped_column(String(30))
    size_value: Mapped[float] = mapped_column(Float)
    size_unit: Mapped[str] = mapped_column(String(10))
    basket_qty: Mapped[float] = mapped_column(Float)  # Laspeyres base quantity
    essential: Mapped[bool] = mapped_column(Boolean, default=True)
    embedding: Mapped[list | None] = mapped_column(JSONType)  # portable copy; pgvector column mirrors it


class MonitorRegion(Base):
    __tablename__ = "monitor_regions"
    code: Mapped[str] = mapped_column(String(10), primary_key=True)
    name_uz: Mapped[str] = mapped_column(String(100))
    name_ru: Mapped[str] = mapped_column(String(100))
    name_en: Mapped[str] = mapped_column(String(100))
    short: Mapped[str] = mapped_column(String(5))
    tile_col: Mapped[int] = mapped_column(Integer)
    tile_row: Mapped[int] = mapped_column(Integer)
    population_k: Mapped[int] = mapped_column(Integer, default=0)


class MonitorSource(Base, TimestampMixin):
    __tablename__ = "monitor_sources"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    kind: Mapped[str] = mapped_column(String(20))  # demo | csv | playwright
    base_url: Mapped[str | None] = mapped_column(String(500))
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    config: Mapped[dict] = mapped_column(JSONType, default=dict)
    min_interval_s: Mapped[float] = mapped_column(Float, default=2.0)  # politeness delay between requests
    status: Mapped[str] = mapped_column(String(20), default="idle")  # idle | running | ok | error | blocked
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_items: Mapped[int] = mapped_column(Integer, default=0)
    last_error: Mapped[str | None] = mapped_column(Text)


class MonitorSeller(Base, TimestampMixin):
    __tablename__ = "monitor_sellers"
    __table_args__ = (UniqueConstraint("source_id", "external_id"),)
    id: Mapped[uuid.UUID] = pk()
    source_id: Mapped[str] = mapped_column(ForeignKey("monitor_sources.id", ondelete="CASCADE"), index=True)
    external_id: Mapped[str] = mapped_column(String(120))
    name: Mapped[str] = mapped_column(String(200))
    region_code: Mapped[str | None] = mapped_column(ForeignKey("monitor_regions.code"), index=True)
    kind: Mapped[str] = mapped_column(String(20), default="retail")  # retail | wholesale | pharmacy | bazaar


class MonitorListing(Base, TimestampMixin):
    __tablename__ = "monitor_listings"
    __table_args__ = (UniqueConstraint("source_id", "external_id"),)
    id: Mapped[uuid.UUID] = pk()
    source_id: Mapped[str] = mapped_column(ForeignKey("monitor_sources.id", ondelete="CASCADE"), index=True)
    external_id: Mapped[str] = mapped_column(String(200))
    seller_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("monitor_sellers.id", ondelete="CASCADE"), index=True)
    region_code: Mapped[str | None] = mapped_column(ForeignKey("monitor_regions.code"), index=True)
    raw_title: Mapped[str] = mapped_column(String(500))
    url: Mapped[str | None] = mapped_column(String(1000))
    product_slug: Mapped[str | None] = mapped_column(ForeignKey("monitor_products.slug"), index=True)
    match_score: Mapped[float | None] = mapped_column(Float)
    match_method: Mapped[str | None] = mapped_column(String(40))  # rules+ngram | e5 | llm | manual
    match_status: Mapped[str] = mapped_column(String(20), default="pending")  # matched | unmatched | rejected | manual
    attrs: Mapped[dict] = mapped_column(JSONType, default=dict)


class MonitorPriceObservation(Base):
    """One price per listing per day (deduplicated). Hypertable on PostgreSQL+Timescale."""
    __tablename__ = "monitor_price_observations"
    __table_args__ = (Index("ix_mpo_product_region_day", "product_slug", "region_code", "observed_on"),)
    listing_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("monitor_listings.id", ondelete="CASCADE"), primary_key=True)
    observed_on: Mapped[date] = mapped_column(Date, primary_key=True)
    seller_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), index=True)
    product_slug: Mapped[str | None] = mapped_column(String(60))
    region_code: Mapped[str | None] = mapped_column(String(10))
    price: Mapped[float] = mapped_column(Numeric(16, 2))  # so'm per canonical unit
    old_price: Mapped[float | None] = mapped_column(Numeric(16, 2))  # strike-through "was" price, if shown
    currency: Mapped[str] = mapped_column(String(3), default="UZS")


class MonitorDailyPrice(Base):
    """Daily aggregate per product × region (and region 'UZ' = national). Rebuilt by the pipeline."""
    __tablename__ = "monitor_daily_prices"
    product_slug: Mapped[str] = mapped_column(String(60), primary_key=True)
    region_code: Mapped[str] = mapped_column(String(10), primary_key=True)
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    median: Mapped[float] = mapped_column(Float)
    p25: Mapped[float] = mapped_column(Float)
    p75: Mapped[float] = mapped_column(Float)
    n_sellers: Mapped[int] = mapped_column(Integer)


class MonitorCase(Base, TimestampMixin):
    __tablename__ = "monitor_cases"
    __table_args__ = (Index("ix_mcase_status_detected", "status", "detected_at"),)
    id: Mapped[uuid.UUID] = pk()
    number: Mapped[int] = mapped_column(Integer, unique=True, index=True)
    dedupe_key: Mapped[str] = mapped_column(String(200), index=True)
    kind: Mapped[str] = mapped_column(String(30))  # price_spike | coordinated | seller_outlier | fake_discount | regional_gap
    severity: Mapped[str] = mapped_column(String(10))  # critical | warning | info
    status: Mapped[str] = mapped_column(String(20), default="open")  # open | investigating | closed | false_positive
    product_slug: Mapped[str] = mapped_column(ForeignKey("monitor_products.slug"), index=True)
    region_code: Mapped[str | None] = mapped_column(ForeignKey("monitor_regions.code"))
    detected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    window_start: Mapped[date] = mapped_column(Date)
    window_end: Mapped[date] = mapped_column(Date)
    change_pct: Mapped[float | None] = mapped_column(Float)
    score: Mapped[float | None] = mapped_column(Float)  # robust z / anomaly score / claimed-vs-real gap
    metrics: Mapped[dict] = mapped_column(JSONType, default=dict)
    seller_ids: Mapped[list] = mapped_column(JSONType, default=list)
    title_uz: Mapped[str] = mapped_column(String(300))
    title_ru: Mapped[str] = mapped_column(String(300))
    title_en: Mapped[str] = mapped_column(String(300))
    summary_uz: Mapped[str] = mapped_column(Text)
    summary_ru: Mapped[str] = mapped_column(Text)
    summary_en: Mapped[str] = mapped_column(Text)
    written_by: Mapped[str] = mapped_column(String(40), default="template")  # template | llm:<provider>
    assignee_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    notes: Mapped[list] = mapped_column(JSONType, default=list)  # [{at, user, text, status?}]
    notified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    notified_channels: Mapped[list] = mapped_column(JSONType, default=list)


class MonitorRun(Base):
    __tablename__ = "monitor_runs"
    id: Mapped[uuid.UUID] = pk()
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(20), default="running")
    stats: Mapped[dict] = mapped_column(JSONType, default=dict)
    error: Mapped[str | None] = mapped_column(Text)
