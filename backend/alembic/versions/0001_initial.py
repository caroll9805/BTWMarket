"""Initial schema baseline (all tables from app.models.tables as of v0.1).

Subsequent schema changes must be added as new revisions:
    alembic revision --autogenerate -m "describe change"

Revision ID: 0001_initial
"""
from alembic import op

from app.models.tables import Base

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    Base.metadata.create_all(bind=op.get_bind())


def downgrade():
    Base.metadata.drop_all(bind=op.get_bind())
