"""Add sales orders with immutable line snapshots."""
from alembic import op
import sqlalchemy as sa

revision = "0012_erp_sales"
down_revision = "0011_accounting_foundation"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "sales_orders",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(36), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("reference", sa.String(48), nullable=False),
        sa.Column("customer_id", sa.String(36), sa.ForeignKey("customers.id"), nullable=False),
        sa.Column("order_date", sa.Date(), nullable=False),
        sa.Column("lines", sa.JSON(), nullable=False),
        sa.Column("total_minor", sa.BigInteger(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("created_by", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("decided_by", sa.String(36), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("dispatched_by", sa.String(36), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("dispatched_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("tenant_id", "reference", name="uq_sales_order_reference"),
        sa.CheckConstraint("status IN ('submitted','approved','rejected','dispatched')", name="ck_sales_order_status"),
        sa.CheckConstraint("total_minor > 0", name="ck_sales_order_total"),
    )
    op.create_index("ix_sales_orders_tenant_id", "sales_orders", ["tenant_id"])


def downgrade():
    op.drop_table("sales_orders")
