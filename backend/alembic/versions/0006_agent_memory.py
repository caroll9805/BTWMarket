"""Agent memory: buyer preferences on organizations (default limits, preferred suppliers, channels, quality notes).

Revision ID: 0006_agent_memory
Revises: 0005_agent_deals
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0006_agent_memory"
down_revision = "0005_agent_deals"
branch_labels = None
depends_on = None


def upgrade():
    cols = {c["name"] for c in sa.inspect(op.get_bind()).get_columns("organizations")}
    if "preferences" not in cols:
        op.add_column("organizations", sa.Column("preferences", sa.JSON().with_variant(postgresql.JSONB(), "postgresql"), nullable=True))


def downgrade():
    op.drop_column("organizations", "preferences")
