"""Add tenant-scoped projects and work items."""
from alembic import op
import sqlalchemy as sa

revision = "0003_workspace_projects"
down_revision = "0002_tenant_modules"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "workspace_projects",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(36), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("status", sa.String(20), nullable=False, server_default="active"),
        sa.Column("created_by", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("tenant_id", "id", name="uq_workspace_projects_tenant_id"),
        sa.CheckConstraint("status IN ('active','on_hold','archived')", name="ck_workspace_projects_status"),
    )
    op.create_index("ix_workspace_projects_tenant_id", "workspace_projects", ["tenant_id"])
    op.create_table(
        "workspace_tasks",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(36), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("project_id", sa.String(36), sa.ForeignKey("workspace_projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("title", sa.String(240), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("status", sa.String(20), nullable=False, server_default="open"),
        sa.Column("priority", sa.String(20), nullable=False, server_default="normal"),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("assigned_to", sa.String(36), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("created_by", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("status IN ('open','in_progress','blocked','done','cancelled')", name="ck_workspace_tasks_status"),
        sa.CheckConstraint("priority IN ('low','normal','high','critical')", name="ck_workspace_tasks_priority"),
    )
    op.create_index("ix_workspace_tasks_tenant_id", "workspace_tasks", ["tenant_id"])
    op.create_index("ix_workspace_tasks_project_id", "workspace_tasks", ["project_id"])
    op.create_index("ix_workspace_tasks_assigned_to", "workspace_tasks", ["assigned_to"])


def downgrade() -> None:
    op.drop_index("ix_workspace_tasks_assigned_to", table_name="workspace_tasks")
    op.drop_index("ix_workspace_tasks_project_id", table_name="workspace_tasks")
    op.drop_index("ix_workspace_tasks_tenant_id", table_name="workspace_tasks")
    op.drop_table("workspace_tasks")
    op.drop_index("ix_workspace_projects_tenant_id", table_name="workspace_projects")
    op.drop_table("workspace_projects")
