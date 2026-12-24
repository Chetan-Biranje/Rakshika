"""Piece-count job card allocations for fabrication work orders."""
from alembic import op
import sqlalchemy as sa

revision = "0018_fabrication_job_cards"
down_revision = "0017_fabrication_orders"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "fabrication_job_cards",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(36), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("order_id", sa.String(36), sa.ForeignKey("fabrication_work_orders.id"), nullable=False),
        sa.Column("reference", sa.String(48), nullable=False),
        sa.Column("operation", sa.String(160), nullable=False),
        sa.Column("team_code", sa.String(48), nullable=False),
        sa.Column("target_quantity", sa.Integer(), nullable=False),
        sa.Column("completed_quantity", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("created_by", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("tenant_id", "reference", name="uq_fab_card_reference"),
        sa.CheckConstraint("target_quantity BETWEEN 1 AND 1000000", name="ck_fab_card_target"),
        sa.CheckConstraint("completed_quantity BETWEEN 0 AND target_quantity", name="ck_fab_card_progress"),
        sa.CheckConstraint("version >= 1", name="ck_fab_card_version"),
        sa.CheckConstraint("status IN ('planned','in_progress','completed')", name="ck_fab_card_status"),
        sa.CheckConstraint(
            "(status = 'completed' AND completed_quantity = target_quantity) OR "
            "(status != 'completed' AND completed_quantity < target_quantity)",
            name="ck_fab_card_completion",
        ),
    )
    for column in ("tenant_id", "order_id"):
        op.create_index("ix_fabrication_job_cards_" + column, "fabrication_job_cards", [column])


def downgrade():
    op.drop_table("fabrication_job_cards")
