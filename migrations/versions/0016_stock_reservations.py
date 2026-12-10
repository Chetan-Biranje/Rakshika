"""Inventory identifiers and order reservation lines."""
from alembic import op
import sqlalchemy as sa

revision = "0016_stock_reservations"
down_revision = "0015_warehouse_stock"
branch_labels = None
depends_on = None


def common():
    return [
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(36), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("inventory_id", sa.String(36), sa.ForeignKey("inventory_items.id"), nullable=False),
        sa.Column("created_by", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    ]


def upgrade():
    op.create_table("inventory_identifiers", *common(),
        sa.Column("value", sa.String(128), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.UniqueConstraint("tenant_id", "value", name="uq_inventory_identifier"),
        sa.CheckConstraint("kind IN ('barcode','qr')", name="ck_identifier_kind"),
    )
    op.create_table("stock_reservations", *common(),
        sa.Column("order_id", sa.String(36), sa.ForeignKey("sales_orders.id"), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.UniqueConstraint("tenant_id", "order_id", "inventory_id", name="uq_order_reservation_line"),
        sa.CheckConstraint("quantity > 0 AND quantity <= 1000000", name="ck_reservation_qty"),
        sa.CheckConstraint("status IN ('held','released','consumed')", name="ck_reservation_status"),
    )
    for table in ("inventory_identifiers", "stock_reservations"):
        op.create_index(f"ix_{table}_tenant_id", table, ["tenant_id"])


def downgrade():
    op.drop_table("stock_reservations")
    op.drop_table("inventory_identifiers")
