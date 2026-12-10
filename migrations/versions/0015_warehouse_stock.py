"""Warehouse allocations within the existing stock total."""
from alembic import op
import sqlalchemy as sa

revision = "0015_warehouse_stock"
down_revision = "0014_evidence_warehouse"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("warehouse_balances",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(36), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("inventory_id", sa.String(36), sa.ForeignKey("inventory_items.id"), nullable=False),
        sa.Column("location_id", sa.String(36), sa.ForeignKey("warehouse_locations.id"), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.UniqueConstraint("tenant_id", "inventory_id", "location_id", name="uq_warehouse_balance"),
        sa.CheckConstraint("quantity >= 0 AND quantity <= 1000000000", name="ck_warehouse_balance_qty"),
    )
    op.create_index("ix_warehouse_balances_tenant_id", "warehouse_balances", ["tenant_id"])
    op.create_table("warehouse_movements",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(36), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("inventory_id", sa.String(36), sa.ForeignKey("inventory_items.id"), nullable=False),
        sa.Column("reference", sa.String(48), nullable=False),
        sa.Column("source_location_id", sa.String(36), sa.ForeignKey("warehouse_locations.id"), nullable=True),
        sa.Column("destination_location_id", sa.String(36), sa.ForeignKey("warehouse_locations.id"), nullable=True),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("stock_version", sa.Integer(), nullable=False),
        sa.Column("created_by", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("tenant_id", "reference", name="uq_warehouse_movement_ref"),
        sa.CheckConstraint("quantity > 0 AND quantity <= 1000000000", name="ck_warehouse_movement_qty"),
        sa.CheckConstraint("source_location_id IS NOT NULL OR destination_location_id IS NOT NULL",
                           name="ck_warehouse_movement_location"),
        sa.CheckConstraint("source_location_id IS NULL OR destination_location_id IS NULL OR source_location_id <> destination_location_id",
                           name="ck_warehouse_movement_distinct"),
    )
    op.create_index("ix_warehouse_movements_tenant_id", "warehouse_movements", ["tenant_id"])


def downgrade():
    op.drop_table("warehouse_movements")
    op.drop_table("warehouse_balances")
