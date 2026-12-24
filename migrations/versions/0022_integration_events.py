"""Durable minimal integration event outbox."""
from alembic import op
import sqlalchemy as sa

revision = "0022_integration_events"
down_revision = "0021_shift_corrections"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "integration_events",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(36), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("action", sa.String(120), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("lease_id", sa.String(36)),
        sa.Column("leased_by", sa.String(36), sa.ForeignKey("users.id")),
        sa.Column("lease_until", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("acknowledged_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint("status IN ('pending','leased','acknowledged','blocked')", name="ck_integration_event_status"),
        sa.CheckConstraint("attempts BETWEEN 0 AND 5", name="ck_integration_event_attempts"),
    )
    op.create_index("ix_integration_events_tenant_id", "integration_events", ["tenant_id"])
    op.create_index("ix_integration_events_claim", "integration_events", ["tenant_id", "status", "created_at"])


def downgrade():
    op.drop_table("integration_events")
