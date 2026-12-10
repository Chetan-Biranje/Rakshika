"""Explicit fabrication site grants; no automatic broad access backfill."""
from alembic import op
import sqlalchemy as sa

revision = "0023_fabrication_site_scope"
down_revision = "0022_integration_events"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "fabrication_site_grants",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(36), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("site_code", sa.String(64), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("tenant_id", "user_id", "site_code", name="uq_fabrication_site_grant"),
    )
    for column in ("tenant_id", "user_id"):
        op.create_index("ix_fabrication_site_grants_" + column, "fabrication_site_grants", [column])


def downgrade():
    op.drop_table("fabrication_site_grants")
