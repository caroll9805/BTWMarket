"""Marketplace: seller organizations, catalog, seller rules, platform channel, Telegram.

Revision ID: 0003_marketplace
Revises: 0002_negotiation
"""
import json

import sqlalchemy as sa
from alembic import op

revision = "0003_marketplace"
down_revision = "0002_negotiation"
branch_labels = None
depends_on = None


def _cols(table):
    return {c["name"] for c in sa.inspect(op.get_bind()).get_columns(table)}


def upgrade():
    adds = [
        ("users", sa.Column("telegram_chat_id", sa.String(40))),
        ("users", sa.Column("telegram_link_code", sa.String(16))),
        ("users", sa.Column("telegram_state", sa.String(80))),
        ("organizations", sa.Column("kind", sa.String(10), nullable=False, server_default="buyer")),
        ("suppliers", sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id", ondelete="SET NULL"))),
        ("suppliers", sa.Column("seller_rules", sa.JSON(), nullable=False, server_default="{}")),
        ("supplier_conversations", sa.Column("channel", sa.String(20), nullable=False, server_default="email")),
        ("supplier_conversations", sa.Column("product_id", sa.Uuid())),
        ("notifications", sa.Column("link", sa.String(300))),
        ("notifications", sa.Column("buttons", sa.JSON(), nullable=False, server_default="[]")),
        ("notifications", sa.Column("telegram_sent", sa.Boolean(), nullable=False, server_default=sa.false())),
    ]
    for table, col in adds:
        if col.name not in _cols(table):
            op.add_column(table, col)
    insp = sa.inspect(op.get_bind())
    if "seller_products" not in insp.get_table_names():
        op.create_table(
            "seller_products",
            sa.Column("id", sa.Uuid(), primary_key=True),
            sa.Column("supplier_id", sa.Uuid(), sa.ForeignKey("suppliers.id", ondelete="CASCADE"), nullable=False, index=True),
            sa.Column("title", sa.String(300), nullable=False),
            sa.Column("category", sa.String(120), nullable=False, server_default="", index=True),
            sa.Column("description", sa.Text(), nullable=False, server_default=""),
            sa.Column("keywords", sa.Text(), nullable=False, server_default=""),
            sa.Column("attributes", sa.JSON(), nullable=False, server_default="{}"),
            sa.Column("image_url", sa.String(1000)),
            sa.Column("currency", sa.String(3), nullable=False, server_default="USD"),
            sa.Column("list_price", sa.Numeric(20, 6), nullable=False),
            sa.Column("floor_price", sa.Numeric(20, 6)),
            sa.Column("tiers", sa.JSON(), nullable=False, server_default="[]"),
            sa.Column("moq", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("stock", sa.Integer()),
            sa.Column("lead_days", sa.Integer()),
            sa.Column("incoterm", sa.String(3), nullable=False, server_default="EXW"),
            sa.Column("ships_from", sa.String(2)),
            sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("is_sponsored", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        )
    # Instant marketplace negotiation is the core product: let the free plan negotiate (level 3) unless an admin changed it.
    bind = op.get_bind()
    row = bind.execute(sa.text("SELECT pf.id, pf.value FROM plan_features pf JOIN subscription_plans p ON p.id = pf.plan_id "
                               "WHERE p.code = 'free' AND pf.key = 'max_agent_mode'")).first()
    if row:
        val = row[1] if isinstance(row[1], dict) else json.loads(row[1])
        if int(val.get("mode", 1)) == 1:
            cast = "CAST(:v AS jsonb)" if bind.dialect.name == "postgresql" else ":v"
            bind.execute(sa.text(f"UPDATE plan_features SET value = {cast} WHERE id = :i"), {"v": json.dumps({"mode": 3}), "i": row[0]})


def downgrade():
    op.drop_table("seller_products")
    for table, col in [("notifications", "telegram_sent"), ("notifications", "buttons"), ("notifications", "link"),
                       ("supplier_conversations", "product_id"), ("supplier_conversations", "channel"),
                       ("suppliers", "seller_rules"), ("suppliers", "organization_id"), ("organizations", "kind"),
                       ("users", "telegram_state"), ("users", "telegram_link_code"), ("users", "telegram_chat_id")]:
        op.drop_column(table, col)
