"""Shift roster and versioned attendance correction history."""
from alembic import op
import sqlalchemy as sa

revision = "0021_shift_corrections"
down_revision = "0020_fabrication_quality"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("hr_attendance_records") as batch:
        batch.add_column(sa.Column("version", sa.Integer(), server_default="1", nullable=False))
        batch.create_check_constraint("ck_attendance_version", "version >= 1")
    op.create_table(
        "hr_shift_rosters",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(36), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("employee_id", sa.String(36), sa.ForeignKey("employee_records.id"), nullable=False),
        sa.Column("work_date", sa.Date(), nullable=False),
        sa.Column("site_code", sa.String(48), nullable=False),
        sa.Column("shift", sa.String(16), nullable=False),
        sa.Column("planned_minutes", sa.Integer(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("created_by", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("tenant_id", "employee_id", "work_date", name="uq_roster_employee_day"),
        sa.CheckConstraint("shift IN ('day','night')", name="ck_roster_shift"),
        sa.CheckConstraint("planned_minutes BETWEEN 1 AND 1440", name="ck_roster_minutes"),
        sa.CheckConstraint("version >= 1", name="ck_roster_version"),
    )
    op.create_index("ix_hr_shift_rosters_tenant_id", "hr_shift_rosters", ["tenant_id"])
    op.create_table(
        "hr_attendance_corrections",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(36), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("attendance_id", sa.String(36), sa.ForeignKey("hr_attendance_records.id"), nullable=False),
        sa.Column("reference", sa.String(48), nullable=False),
        sa.Column("old_minutes", sa.Integer(), nullable=False),
        sa.Column("new_minutes", sa.Integer(), nullable=False),
        sa.Column("attendance_version", sa.Integer(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("created_by", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("decided_by", sa.String(36), sa.ForeignKey("users.id")),
        sa.Column("decision_note", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("decided_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("tenant_id", "reference", name="uq_attendance_correction_ref"),
        sa.CheckConstraint("old_minutes BETWEEN 0 AND 1440 AND new_minutes BETWEEN 0 AND 1440 AND old_minutes != new_minutes", name="ck_correction_minutes"),
        sa.CheckConstraint("attendance_version >= 1", name="ck_correction_version"),
        sa.CheckConstraint("status IN ('submitted','approved','rejected')", name="ck_correction_status"),
    )
    for column in ("tenant_id", "attendance_id"):
        op.create_index("ix_hr_attendance_corrections_" + column, "hr_attendance_corrections", [column])


def downgrade():
    op.drop_table("hr_attendance_corrections")
    op.drop_table("hr_shift_rosters")
    with op.batch_alter_table("hr_attendance_records") as batch:
        batch.drop_constraint("ck_attendance_version", type_="check")
        batch.drop_column("version")
