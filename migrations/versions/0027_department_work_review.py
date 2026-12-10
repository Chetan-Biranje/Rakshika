"""Add optional review to shared department work queues."""
import sqlalchemy as sa
from alembic import op

revision = "0027_department_work_review"
down_revision = "0026_merge_site_attendance"
branch_labels = None
depends_on = None

TABLE = "department_work_items"
STATUS_CHECK = "ck_department_work_status"


def upgrade():
    with op.batch_alter_table(TABLE) as batch:
        batch.add_column(sa.Column("review_required", sa.Boolean(), server_default=sa.false(), nullable=False))
        batch.drop_constraint(STATUS_CHECK, type_="check")
        batch.create_check_constraint(STATUS_CHECK, "status IN ('open','in_progress','in_review','completed','cancelled')")


def downgrade():
    op.execute(sa.text("UPDATE department_work_items SET status = 'in_progress' WHERE status = 'in_review'"))
    with op.batch_alter_table(TABLE) as batch:
        batch.drop_constraint(STATUS_CHECK, type_="check")
        batch.create_check_constraint(STATUS_CHECK, "status IN ('open','in_progress','completed','cancelled')")
        batch.drop_column("review_required")
