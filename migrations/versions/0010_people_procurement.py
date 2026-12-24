"""People operations and purchasing foundation."""
from alembic import op
import sqlalchemy as sa

revision = "0010_people_procurement"
down_revision = "0009_business_foundation"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("hr_leave_requests",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(36), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_by", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("employee_id", sa.String(36), sa.ForeignKey("employee_records.id"), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=False),
        sa.Column("category", sa.String(16), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("decided_by", sa.String(36), sa.ForeignKey("users.id"), nullable=True),
        sa.UniqueConstraint("tenant_id", "employee_id", "start_date", "end_date", name="uq_leave_period"),
        sa.CheckConstraint("end_date >= start_date", name="ck_leave_dates"),
        sa.CheckConstraint("category IN ('annual','sick','unpaid','other')", name="ck_leave_category"),
        sa.CheckConstraint("status IN ('submitted','approved','rejected')", name="ck_leave_status"),
    )
    op.create_index("ix_hr_leave_requests_tenant_id", "hr_leave_requests", ["tenant_id"])
    op.create_table("hr_attendance_records",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(36), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_by", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("employee_id", sa.String(36), sa.ForeignKey("employee_records.id"), nullable=False),
        sa.Column("work_date", sa.Date(), nullable=False),
        sa.Column("site_code", sa.String(48), nullable=False),
        sa.Column("minutes_worked", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("decided_by", sa.String(36), sa.ForeignKey("users.id"), nullable=True),
        sa.UniqueConstraint("tenant_id", "employee_id", "work_date", name="uq_employee_attendance_day"),
        sa.CheckConstraint("minutes_worked >= 0 AND minutes_worked <= 1440", name="ck_attendance_minutes"),
        sa.CheckConstraint("status IN ('submitted','approved','rejected')", name="ck_attendance_status"),
    )
    op.create_index("ix_hr_attendance_records_tenant_id", "hr_attendance_records", ["tenant_id"])
    op.create_table("payroll_drafts",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(36), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_by", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("employee_id", sa.String(36), sa.ForeignKey("employee_records.id"), nullable=False),
        sa.Column("period_start", sa.Date(), nullable=False),
        sa.Column("gross_minor", sa.BigInteger(), nullable=False),
        sa.Column("deductions_minor", sa.BigInteger(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("decided_by", sa.String(36), sa.ForeignKey("users.id"), nullable=True),
        sa.UniqueConstraint("tenant_id", "employee_id", "period_start", name="uq_payroll_employee_period"),
        sa.CheckConstraint("gross_minor >= 0 AND deductions_minor >= 0 AND deductions_minor <= gross_minor", name="ck_payroll_amounts"),
        sa.CheckConstraint("status IN ('submitted','approved','rejected')", name="ck_payroll_status"),
    )
    op.create_index("ix_payroll_drafts_tenant_id", "payroll_drafts", ["tenant_id"])
    op.create_table("purchase_requests",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(36), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_by", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reference", sa.String(48), nullable=False),
        sa.Column("inventory_id", sa.String(36), sa.ForeignKey("inventory_items.id"), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("unit_cost_minor", sa.BigInteger(), nullable=False),
        sa.Column("supplier_name", sa.String(160), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("decided_by", sa.String(36), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("received_by", sa.String(36), sa.ForeignKey("users.id"), nullable=True),
        sa.UniqueConstraint("tenant_id", "reference", name="uq_purchase_reference"),
        sa.CheckConstraint("quantity > 0 AND quantity <= 1000000", name="ck_purchase_quantity"),
        sa.CheckConstraint("unit_cost_minor >= 0", name="ck_purchase_cost"),
        sa.CheckConstraint("status IN ('submitted','approved','rejected','received')", name="ck_purchase_status"),
    )
    op.create_index("ix_purchase_requests_tenant_id", "purchase_requests", ["tenant_id"])


def downgrade():
    op.drop_table("purchase_requests")
    op.drop_table("payroll_drafts")
    op.drop_table("hr_attendance_records")
    op.drop_table("hr_leave_requests")
