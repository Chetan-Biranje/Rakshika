"""Optional encrypted attendance evidence and warehouse storage labels."""
from alembic import op
import sqlalchemy as sa

revision = "0014_evidence_warehouse"
down_revision = "0013_attendance_sync"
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
    op.create_table("attendance_evidence", *common(),
        sa.Column("attendance_id", sa.String(36), sa.ForeignKey("hr_attendance_records.id"), nullable=False),
        sa.Column("ciphertext", sa.LargeBinary(), nullable=False),
        sa.Column("nonce", sa.LargeBinary(12), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("tenant_id", "attendance_id", name="uq_attendance_evidence_record"),
    )
    op.create_index("ix_attendance_evidence_expires_at", "attendance_evidence", ["expires_at"])
    op.create_table("warehouse_locations", *common(),
        sa.Column("code", sa.String(48), nullable=False),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.UniqueConstraint("tenant_id", "code", name="uq_warehouse_code"),
    )
    op.create_table("inventory_placements", *common(),
        sa.Column("inventory_id", sa.String(36), sa.ForeignKey("inventory_items.id"), nullable=False),
        sa.Column("location_id", sa.String(36), sa.ForeignKey("warehouse_locations.id"), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.UniqueConstraint("tenant_id", "inventory_id", name="uq_inventory_placement"),
        sa.CheckConstraint("version >= 1", name="ck_placement_version"),
    )
    for table in ("attendance_evidence", "warehouse_locations", "inventory_placements"):
        op.create_index(f"ix_{table}_tenant_id", table, ["tenant_id"])


def downgrade():
    for table in ("inventory_placements", "warehouse_locations", "attendance_evidence"):
        op.drop_table(table)
