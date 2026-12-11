"""Agent-first deals: a buyer-facing deal stage on procurement requests and the deal event stream.

Revision ID: 0005_agent_deals
Revises: 0004_monitor
"""
import sqlalchemy as sa
from alembic import op

from app.models.tables import Base

revision = "0005_agent_deals"
down_revision = "0004_monitor"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    cols = {c["name"] for c in sa.inspect(bind).get_columns("procurement_requests")}
    if "deal_stage" not in cols:
        op.add_column("procurement_requests", sa.Column("deal_stage", sa.String(30), nullable=True))
    Base.metadata.create_all(bind=bind, tables=[Base.metadata.tables["deal_events"]])


def downgrade():
    op.drop_table("deal_events")
    op.drop_column("procurement_requests", "deal_stage")
