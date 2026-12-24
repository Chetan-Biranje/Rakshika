"""Tenant-prefixed indexes for fabrication and dashboard query paths."""
from alembic import op

revision = "0024_performance_indexes"
down_revision = "0023_fabrication_site_scope"
branch_labels = None
depends_on = None

INDEXES = (
    ("ix_dept_work_tenant_dept_status", "department_work_items", ("tenant_id", "department_id", "status")),
    ("ix_fab_order_tenant_site_status", "fabrication_work_orders", ("tenant_id", "site_code", "status")),
    ("ix_fab_order_tenant_site_created", "fabrication_work_orders", ("tenant_id", "site_code", "created_at", "id")),
    ("ix_fab_report_tenant_site_status", "fabrication_daily_reports", ("tenant_id", "site_code", "status")),
    ("ix_fab_card_tenant_order_status", "fabrication_job_cards", ("tenant_id", "order_id", "status")),
    ("ix_fab_movement_tenant_order_kind", "fabrication_material_movements", ("tenant_id", "order_id", "kind")),
    ("ix_attendance_tenant_status", "hr_attendance_records", ("tenant_id", "status")),
    ("ix_reservation_tenant_inventory_status", "stock_reservations", ("tenant_id", "inventory_id", "status")),
)


def upgrade():
    for name, table, columns in INDEXES:
        op.create_index(name, table, list(columns))


def downgrade():
    for name, table, _columns in reversed(INDEXES):
        op.drop_index(name, table_name=table)
