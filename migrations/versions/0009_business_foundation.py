"""Business foundation tables for HR, sales, expenses and inventory."""
from alembic import op
import sqlalchemy as sa

revision = "0009_business_foundation"
down_revision = "0008_department_operations"
branch_labels = None
depends_on = None


def common():
    return [
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(36), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_by", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    ]


def upgrade():
    op.create_table("employee_records", *common(),
        sa.Column("employee_code", sa.String(48), nullable=False),
        sa.Column("display_name", sa.String(160), nullable=False),
        sa.Column("job_title", sa.String(120), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.UniqueConstraint("tenant_id", "employee_code", name="uq_employee_code"),
        sa.CheckConstraint("status IN ('active','inactive')", name="ck_employee_status"),
    )
    op.create_table("sales_leads", *common(),
        sa.Column("company_name", sa.String(160), nullable=False),
        sa.Column("opportunity", sa.String(160), nullable=False),
        sa.Column("stage", sa.String(16), nullable=False),
        sa.CheckConstraint("stage IN ('new','qualified','won','lost')", name="ck_sales_lead_stage"),
    )
    op.create_table("expense_records", *common(),
        sa.Column("reference", sa.String(48), nullable=False),
        sa.Column("amount_minor", sa.BigInteger(), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("description", sa.String(240), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("decided_by", sa.String(36), sa.ForeignKey("users.id"), nullable=True),
        sa.UniqueConstraint("tenant_id", "reference", name="uq_expense_reference"),
        sa.CheckConstraint("amount_minor > 0", name="ck_expense_amount"),
        sa.CheckConstraint("status IN ('submitted','approved','rejected')", name="ck_expense_status"),
    )
    op.create_table("inventory_items", *common(),
        sa.Column("sku", sa.String(48), nullable=False),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.UniqueConstraint("tenant_id", "sku", name="uq_inventory_sku"),
        sa.CheckConstraint("quantity >= 0 AND quantity <= 1000000000", name="ck_inventory_quantity"),
        sa.CheckConstraint("version >= 1", name="ck_inventory_version"),
    )
    for table in ("employee_records", "sales_leads", "expense_records", "inventory_items"):
        op.create_index(f"ix_{table}_tenant_id", table, ["tenant_id"])


def downgrade():
    for table in ("inventory_items", "expense_records", "sales_leads", "employee_records"):
        op.drop_table(table)
