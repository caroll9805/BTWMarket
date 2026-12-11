"""BTWMarket Monitor: products, regions, sources, sellers, listings, price observations (hypertable),
daily aggregates, cases, runs. Enables TimescaleDB and pgvector when the server has them.

Revision ID: 0004_monitor
Revises: 0003_marketplace
"""
import sqlalchemy as sa
from alembic import op

from app.models.tables import Base

revision = "0004_monitor"
down_revision = "0003_marketplace"
branch_labels = None
depends_on = None

TABLES = ["monitor_products", "monitor_regions", "monitor_sources", "monitor_sellers", "monitor_listings",
          "monitor_price_observations", "monitor_daily_prices", "monitor_cases", "monitor_runs"]
EMBED_DIM = 512


def _available(bind, ext: str) -> bool:
    return bool(bind.execute(sa.text("SELECT 1 FROM pg_available_extensions WHERE name = :n"), {"n": ext}).scalar())


def upgrade():
    bind = op.get_bind()
    Base.metadata.create_all(bind=bind, tables=[Base.metadata.tables[t] for t in TABLES])  # checkfirst: 0001 may have made them
    if bind.dialect.name != "postgresql":
        return
    if _available(bind, "timescaledb"):
        op.execute("CREATE EXTENSION IF NOT EXISTS timescaledb")
        op.execute("SELECT create_hypertable('monitor_price_observations', 'observed_on', "
                   "chunk_time_interval => INTERVAL '30 days', if_not_exists => TRUE, migrate_data => TRUE)")
    if _available(bind, "vector"):
        op.execute("CREATE EXTENSION IF NOT EXISTS vector")
        op.execute(f"ALTER TABLE monitor_products ADD COLUMN IF NOT EXISTS embedding_vec vector({EMBED_DIM})")


def downgrade():
    for t in reversed(TABLES):
        op.drop_table(t)
