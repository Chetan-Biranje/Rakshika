"""Site membership and idempotent attendance submission metadata."""
from alembic import op
import sqlalchemy as sa

revision = "0013_site_attendance"
down_revision = "0012_erp_sales"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("work_sites",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(36), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("code", sa.String(48), nullable=False),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("latitude_e6", sa.Integer(), nullable=False),
        sa.Column("longitude_e6", sa.Integer(), nullable=False),
        sa.Column("radius_m", sa.Integer(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.UniqueConstraint("tenant_id", "code", name="uq_work_site_code"),
        sa.CheckConstraint("latitude_e6 BETWEEN -90000000 AND 90000000", name="ck_site_latitude"),
        sa.CheckConstraint("longitude_e6 BETWEEN -180000000 AND 180000000", name="ck_site_longitude"),
        sa.CheckConstraint("radius_m BETWEEN 25 AND 1000", name="ck_site_radius"),
    )
    op.create_table("site_memberships",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(36), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("site_id", sa.String(36), sa.ForeignKey("work_sites.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("employee_id", sa.String(36), sa.ForeignKey("employee_records.id"), nullable=True),
        sa.Column("role", sa.String(16), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.UniqueConstraint("tenant_id", "site_id", "user_id", name="uq_site_user"),
        sa.CheckConstraint("role IN ('worker','supervisor')", name="ck_site_role"),
        sa.CheckConstraint("(role = 'worker' AND employee_id IS NOT NULL) OR (role = 'supervisor' AND employee_id IS NULL)", name="ck_site_employee"),
    )
    op.create_table("attendance_sync_events",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(36), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("site_id", sa.String(36), sa.ForeignKey("work_sites.id"), nullable=False),
        sa.Column("event_id", sa.String(36), nullable=False),
        sa.Column("attendance_id", sa.String(36), sa.ForeignKey("hr_attendance_records.id"), nullable=False),
        sa.Column("location_result", sa.String(20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("tenant_id", "user_id", "event_id", name="uq_site_attendance_sync_event"),
        sa.UniqueConstraint("attendance_id", name="uq_attendance_sync_record"),
        sa.CheckConstraint("location_result IN ('not_provided','within_radius','outside_radius','uncertain')", name="ck_attendance_location_result"),
    )
    for table in ("work_sites", "site_memberships", "attendance_sync_events"):
        op.create_index(f"ix_{table}_tenant_id", table, ["tenant_id"])


def downgrade():
    for table in ("attendance_sync_events", "site_memberships", "work_sites"):
        op.drop_table(table)
