"""Negotiation automation: conversation state, deposit %, RFQ deadline, buyer questions.

Revision ID: 0002_negotiation
Revises: 0001_initial
"""
import sqlalchemy as sa
from alembic import op

revision = "0002_negotiation"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def _has_column(table, column):
    insp = sa.inspect(op.get_bind())
    return column in {c["name"] for c in insp.get_columns(table)}


def upgrade():
    # 0001 runs create_all from the current models, so on a fresh database these already exist.
    cols = [
        ("supplier_conversations", sa.Column("status", sa.String(30), nullable=False, server_default="new")),
        ("supplier_conversations", sa.Column("language", sa.String(5), nullable=False, server_default="en")),
        ("supplier_conversations", sa.Column("autopilot", sa.Boolean(), nullable=False, server_default=sa.false())),
        ("supplier_conversations", sa.Column("followups_sent", sa.Integer(), nullable=False, server_default="0")),
        ("supplier_conversations", sa.Column("bafo_requested", sa.Boolean(), nullable=False, server_default=sa.false())),
        ("supplier_conversations", sa.Column("last_outbound_at", sa.DateTime(timezone=True))),
        ("supplier_conversations", sa.Column("last_inbound_at", sa.DateTime(timezone=True))),
        ("quotations", sa.Column("deposit_percent", sa.Numeric(6, 2))),
        ("rfqs", sa.Column("respond_by", sa.Date())),
    ]
    for table, col in cols:
        if not _has_column(table, col.name):
            op.add_column(table, col)
    insp = sa.inspect(op.get_bind())
    if "buyer_questions" not in insp.get_table_names():
        op.create_table(
            "buyer_questions",
            sa.Column("id", sa.Uuid(), primary_key=True),
            sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True),
            sa.Column("request_id", sa.Uuid(), sa.ForeignKey("procurement_requests.id", ondelete="CASCADE"), nullable=False, index=True),
            sa.Column("conversation_id", sa.Uuid(), sa.ForeignKey("supplier_conversations.id", ondelete="CASCADE"), index=True),
            sa.Column("kind", sa.String(30), nullable=False),
            sa.Column("text", sa.Text(), nullable=False),
            sa.Column("source_message_id", sa.Uuid()),
            sa.Column("status", sa.String(20), nullable=False, server_default="open"),
            sa.Column("answer", sa.Text()),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        )


def downgrade():
    op.drop_table("buyer_questions")
    for table, col in [("rfqs", "respond_by"), ("quotations", "deposit_percent")] + [("supplier_conversations", c) for c in (
            "last_inbound_at", "last_outbound_at", "bafo_requested", "followups_sent", "autopilot", "language", "status")]:
        op.drop_column(table, col)
