"""Department work items and aggregate fabrication shift reports."""
from alembic import op
import sqlalchemy as sa

revision = "0008_department_operations"
down_revision = "0007_token_revocation"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "department_work_items",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(36), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("department_id", sa.String(3), nullable=False),
        sa.Column("kind", sa.String(48), nullable=False),
        sa.Column("title", sa.String(160), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("created_by", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("status IN ('open','in_progress','completed','cancelled')", name="ck_department_work_status"),
        sa.CheckConstraint("version >= 1", name="ck_department_work_version"),
    )
    op.create_index("ix_department_work_items_tenant_id", "department_work_items", ["tenant_id"])
    op.create_index("ix_department_work_items_department_id", "department_work_items", ["department_id"])
    op.create_table(
        "fabrication_daily_reports",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(36), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("site_code", sa.String(64), nullable=False),
        sa.Column("work_date", sa.Date(), nullable=False),
        sa.Column("shift", sa.String(8), nullable=False),
        sa.Column("manpower", sa.Integer(), nullable=False),
        sa.Column("work_summary", sa.Text(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("submitted_by", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("decided_by", sa.String(36), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("decision_note", sa.Text(), nullable=False),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("tenant_id", "site_code", "work_date", "shift", name="uq_fab_daily_shift"),
        sa.CheckConstraint("manpower >= 0 AND manpower <= 10000", name="ck_fab_manpower"),
        sa.CheckConstraint("shift IN ('day','night')", name="ck_fab_shift"),
        sa.CheckConstraint("status IN ('submitted','approved','rejected')", name="ck_fab_report_status"),
    )
    op.create_index("ix_fabrication_daily_reports_tenant_id", "fabrication_daily_reports", ["tenant_id"])


def downgrade():
    op.drop_table("fabrication_daily_reports")
    op.drop_table("department_work_items")
