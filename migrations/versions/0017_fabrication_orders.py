"""Fabrication work orders with bounded progress and version checks."""
from alembic import op
import sqlalchemy as sa

revision = "0017_fabrication_orders"
down_revision = "0016_stock_reservations"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "fabrication_work_orders",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(36), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("reference", sa.String(48), nullable=False),
        sa.Column("site_code", sa.String(48), nullable=False),
        sa.Column("title", sa.String(160), nullable=False),
        sa.Column("planned_date", sa.Date(), nullable=False),
        sa.Column("target_quantity", sa.Integer(), nullable=False),
        sa.Column("completed_quantity", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("created_by", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("decided_by", sa.String(36), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("tenant_id", "reference", name="uq_fabrication_order_reference"),
        sa.CheckConstraint("target_quantity BETWEEN 1 AND 1000000", name="ck_fab_order_target"),
        sa.CheckConstraint("completed_quantity BETWEEN 0 AND target_quantity", name="ck_fab_order_progress"),
        sa.CheckConstraint("version >= 1", name="ck_fab_order_version"),
        sa.CheckConstraint("status IN ('submitted','approved','rejected','in_progress','completed')",
                           name="ck_fab_order_status"),
        sa.CheckConstraint(
            "(status = 'completed' AND completed_quantity = target_quantity) OR "
            "(status != 'completed' AND completed_quantity < target_quantity)",
            name="ck_fab_order_completion",
        ),
    )
    op.create_index("ix_fabrication_work_orders_tenant_id", "fabrication_work_orders", ["tenant_id"])


def downgrade():
    op.drop_table("fabrication_work_orders")
