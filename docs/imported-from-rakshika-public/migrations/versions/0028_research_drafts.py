"""Store one private research draft per user account."""
import sqlalchemy as sa
from alembic import op

revision = "0028_research_drafts"
down_revision = "0027_department_work_review"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "research_drafts",
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("document", sa.JSON(), nullable=False),
    )


def downgrade():
    op.drop_table("research_drafts")
