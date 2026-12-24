"""Add research paper inline commenting and review threads."""
import sqlalchemy as sa
from alembic import op

revision = "0030_research_paper_comments"
down_revision = "0029_rakshika_research_platform"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "research_paper_comments",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(36), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("paper_id", sa.String(36), sa.ForeignKey("research_papers.id", ondelete="CASCADE"), nullable=False),
        sa.Column("parent_comment_id", sa.String(36), sa.ForeignKey("research_paper_comments.id", ondelete="CASCADE"), nullable=True),
        sa.Column("section", sa.String(32), nullable=False, server_default="general"),
        sa.Column("anchor_text", sa.String(500), nullable=False, server_default=""),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="open"),
        sa.Column("author_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("resolved_by", sa.String(36), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("status IN ('open','resolved')", name="ck_paper_comment_status"),
        sa.CheckConstraint(
            "section IN ('general','abstract','introduction','related_work','methodology','results','discussion','limitations','conclusion')",
            name="ck_paper_comment_section",
        ),
    )
    op.create_index("ix_research_paper_comments_tenant_id", "research_paper_comments", ["tenant_id"])
    op.create_index("ix_research_paper_comments_paper_id", "research_paper_comments", ["paper_id"])


def downgrade() -> None:
    op.drop_table("research_paper_comments")
