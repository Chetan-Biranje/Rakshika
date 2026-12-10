"""Full-order quality inspection history."""
from alembic import op
import sqlalchemy as sa

revision = "0020_fabrication_quality"
down_revision = "0019_fabrication_materials"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "fabrication_quality_inspections",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(36), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("order_id", sa.String(36), sa.ForeignKey("fabrication_work_orders.id"), nullable=False),
        sa.Column("reference", sa.String(48), nullable=False),
        sa.Column("attempt", sa.Integer(), nullable=False),
        sa.Column("checked_quantity", sa.Integer(), nullable=False),
        sa.Column("defect_quantity", sa.Integer(), nullable=False),
        sa.Column("findings", sa.Text(), nullable=False),
        sa.Column("corrective_action", sa.Text(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("created_by", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("decided_by", sa.String(36), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("decision_note", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("tenant_id", "reference", name="uq_fab_inspection_reference"),
        sa.UniqueConstraint("tenant_id", "order_id", "attempt", name="uq_fab_inspection_attempt"),
        sa.CheckConstraint("attempt >= 1", name="ck_fab_inspection_attempt"),
        sa.CheckConstraint("checked_quantity BETWEEN 1 AND 1000000", name="ck_fab_inspection_quantity"),
        sa.CheckConstraint("defect_quantity BETWEEN 0 AND checked_quantity", name="ck_fab_inspection_defects"),
        sa.CheckConstraint("status IN ('submitted','accepted','rejected')", name="ck_fab_inspection_status"),
    )
    for column in ("tenant_id", "order_id"):
        op.create_index("ix_fabrication_quality_inspections_" + column,
                        "fabrication_quality_inspections", [column])


def downgrade():
    op.drop_table("fabrication_quality_inspections")
