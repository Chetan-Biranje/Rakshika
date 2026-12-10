"""Track material issues and linked returns."""
from alembic import op
import sqlalchemy as sa

revision = "0019_fabrication_materials"
down_revision = "0018_fabrication_job_cards"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "fabrication_material_movements",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(36), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("order_id", sa.String(36), sa.ForeignKey("fabrication_work_orders.id"), nullable=False),
        sa.Column("inventory_id", sa.String(36), sa.ForeignKey("inventory_items.id"), nullable=False),
        sa.Column("issue_id", sa.String(36), sa.ForeignKey("fabrication_material_movements.id"), nullable=True),
        sa.Column("reference", sa.String(48), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("stock_version", sa.Integer(), nullable=False),
        sa.Column("created_by", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("tenant_id", "reference", name="uq_fab_material_reference"),
        sa.CheckConstraint("quantity BETWEEN 1 AND 1000000", name="ck_fab_material_qty"),
        sa.CheckConstraint("stock_version >= 1", name="ck_fab_material_version"),
        sa.CheckConstraint(
            "(kind = 'issue' AND issue_id IS NULL) OR (kind = 'return' AND issue_id IS NOT NULL)",
            name="ck_fab_material_kind",
        ),
    )
    for column in ("tenant_id", "order_id", "issue_id"):
        op.create_index("ix_fabrication_material_movements_" + column, "fabrication_material_movements", [column])


def downgrade():
    op.drop_table("fabrication_material_movements")
