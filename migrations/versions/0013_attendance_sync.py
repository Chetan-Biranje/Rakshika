"""Scoped attendance assignments and idempotent synchronization receipts."""
from alembic import op
import sqlalchemy as sa

revision = "0013_attendance_sync"
down_revision = "0012_erp_sales"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "attendance_assignments",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(36), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("supervisor_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("employee_id", sa.String(36), sa.ForeignKey("employee_records.id"), nullable=False),
        sa.Column("site_code", sa.String(48), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.UniqueConstraint("tenant_id", "supervisor_id", "employee_id", "site_code",
                            name="uq_attendance_assignment"),
    )
    op.create_index("ix_attendance_assignments_tenant_id", "attendance_assignments", ["tenant_id"])
    op.create_table(
        "attendance_sync_receipts",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(36), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("actor_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("event_id", sa.String(36), nullable=False),
        sa.Column("payload_digest", sa.String(64), nullable=False),
        sa.Column("attendance_id", sa.String(36), sa.ForeignKey("hr_attendance_records.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("tenant_id", "actor_id", "event_id", name="uq_attendance_sync_event"),
    )
    op.create_index("ix_attendance_sync_receipts_tenant_id", "attendance_sync_receipts", ["tenant_id"])


def downgrade():
    op.drop_table("attendance_sync_receipts")
    op.drop_table("attendance_assignments")
