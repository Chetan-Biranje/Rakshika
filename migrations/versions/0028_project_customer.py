"""Allow workspace projects to reference a customer."""
import sqlalchemy as sa
from alembic import op

revision = "0028_project_customer"
down_revision = "0027_department_work_review"
branch_labels = None
depends_on = None

TABLE = "workspace_projects"
CONSTRAINT = "fk_workspace_projects_customer"


def upgrade():
    with op.batch_alter_table(TABLE) as batch:
        batch.add_column(sa.Column("customer_id", sa.String(36), nullable=True))
        batch.create_foreign_key(CONSTRAINT, "customers", ["customer_id"], ["id"])


def downgrade():
    with op.batch_alter_table(TABLE) as batch:
        batch.drop_constraint(CONSTRAINT, type_="foreignkey")
        batch.drop_column("customer_id")
