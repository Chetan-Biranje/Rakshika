"""Add Rakshika dedicated research platform tables."""
import sqlalchemy as sa
from alembic import op

revision = "0029_rakshika_research_platform"
down_revision = "0028_platform_modules"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "research_projects",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(36), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("title", sa.String(240), nullable=False),
        sa.Column("status", sa.String(24), nullable=False, server_default="planning"),
        sa.Column("domain", sa.String(120), nullable=False, server_default=""),
        sa.Column("objectives", sa.Text(), nullable=False, server_default=""),
        sa.Column("research_questions", sa.JSON(), nullable=False),
        sa.Column("hypotheses", sa.JSON(), nullable=False),
        sa.Column("methodology_plan", sa.Text(), nullable=False, server_default=""),
        sa.Column("milestones", sa.JSON(), nullable=False),
        sa.Column("decisions", sa.JSON(), nullable=False),
        sa.Column("created_by", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "status IN ('planning','active','review','completed','archived')",
            name="ck_research_project_status",
        ),
    )
    op.create_index("ix_research_projects_tenant_id", "research_projects", ["tenant_id"])

    op.create_table(
        "research_sources",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(36), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("project_id", sa.String(36), sa.ForeignKey("research_projects.id", ondelete="SET NULL"), nullable=True),
        sa.Column("title", sa.String(400), nullable=False),
        sa.Column("authors", sa.String(600), nullable=False, server_default=""),
        sa.Column("year", sa.Integer(), nullable=True),
        sa.Column("venue", sa.String(240), nullable=False, server_default=""),
        sa.Column("doi", sa.String(160), nullable=False, server_default=""),
        sa.Column("url", sa.String(512), nullable=False, server_default=""),
        sa.Column("topic", sa.String(120), nullable=False, server_default=""),
        sa.Column("source_type", sa.String(24), nullable=False, server_default="paper"),
        sa.Column("provenance", sa.String(240), nullable=False, server_default="user_entered"),
        sa.Column("abstract_notes", sa.Text(), nullable=False, server_default=""),
        sa.Column("status", sa.String(24), nullable=False, server_default="to_read"),
        sa.Column("created_by", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "source_type IN ('paper','preprint','book','dataset','standard','web','report')",
            name="ck_research_source_type",
        ),
        sa.CheckConstraint(
            "status IN ('to_read','reading','reviewed','cited','excluded')",
            name="ck_research_source_status",
        ),
    )
    op.create_index("ix_research_sources_tenant_id", "research_sources", ["tenant_id"])
    op.create_index("ix_research_sources_project_id", "research_sources", ["project_id"])

    op.create_table(
        "research_notes",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(36), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("project_id", sa.String(36), sa.ForeignKey("research_projects.id", ondelete="SET NULL"), nullable=True),
        sa.Column("source_id", sa.String(36), sa.ForeignKey("research_sources.id", ondelete="SET NULL"), nullable=True),
        sa.Column("title", sa.String(240), nullable=False),
        sa.Column("body", sa.Text(), nullable=False, server_default=""),
        sa.Column("category", sa.String(64), nullable=False, server_default="observation"),
        sa.Column("evidence_status", sa.String(24), nullable=False, server_default="unknown"),
        sa.Column("tags", sa.JSON(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_by", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "evidence_status IN ('verified_fact','source_derived','hypothesis','suggestion','unknown')",
            name="ck_research_note_evidence",
        ),
    )
    op.create_index("ix_research_notes_tenant_id", "research_notes", ["tenant_id"])
    op.create_index("ix_research_notes_project_id", "research_notes", ["project_id"])

    op.create_table(
        "research_experiments",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(36), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("project_id", sa.String(36), sa.ForeignKey("research_projects.id", ondelete="SET NULL"), nullable=True),
        sa.Column("title", sa.String(240), nullable=False),
        sa.Column("methodology", sa.Text(), nullable=False, server_default=""),
        sa.Column("environment", sa.String(240), nullable=False, server_default=""),
        sa.Column("authorized_env", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("inputs_json", sa.JSON(), nullable=False),
        sa.Column("outputs_json", sa.JSON(), nullable=False),
        sa.Column("outcome", sa.String(24), nullable=False, server_default="planned"),
        sa.Column("limitations", sa.Text(), nullable=False, server_default=""),
        sa.Column("reproducibility_hash", sa.String(64), nullable=False, server_default=""),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_by", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "outcome IN ('planned','running','pass','fail','inconclusive')",
            name="ck_research_experiment_outcome",
        ),
    )
    op.create_index("ix_research_experiments_tenant_id", "research_experiments", ["tenant_id"])
    op.create_index("ix_research_experiments_project_id", "research_experiments", ["project_id"])

    op.create_table(
        "research_datasets",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(36), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("project_id", sa.String(36), sa.ForeignKey("research_projects.id", ondelete="SET NULL"), nullable=True),
        sa.Column("experiment_id", sa.String(36), sa.ForeignKey("research_experiments.id", ondelete="SET NULL"), nullable=True),
        sa.Column("name", sa.String(240), nullable=False),
        sa.Column("version", sa.String(48), nullable=False, server_default="1.0.0"),
        sa.Column("classification", sa.String(24), nullable=False, server_default="internal"),
        sa.Column("sha256_checksum", sa.String(64), nullable=False, server_default=""),
        sa.Column("schema_summary", sa.Text(), nullable=False, server_default=""),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_by", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "classification IN ('public','internal','confidential')",
            name="ck_research_dataset_class",
        ),
    )
    op.create_index("ix_research_datasets_tenant_id", "research_datasets", ["tenant_id"])
    op.create_index("ix_research_datasets_project_id", "research_datasets", ["project_id"])

    op.create_table(
        "research_papers",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(36), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("project_id", sa.String(36), sa.ForeignKey("research_projects.id", ondelete="SET NULL"), nullable=True),
        sa.Column("title", sa.String(320), nullable=False),
        sa.Column("authors", sa.String(600), nullable=False, server_default=""),
        sa.Column("status", sa.String(24), nullable=False, server_default="draft"),
        sa.Column("abstract", sa.Text(), nullable=False, server_default=""),
        sa.Column("introduction", sa.Text(), nullable=False, server_default=""),
        sa.Column("related_work", sa.Text(), nullable=False, server_default=""),
        sa.Column("methodology", sa.Text(), nullable=False, server_default=""),
        sa.Column("results", sa.Text(), nullable=False, server_default=""),
        sa.Column("discussion", sa.Text(), nullable=False, server_default=""),
        sa.Column("limitations", sa.Text(), nullable=False, server_default=""),
        sa.Column("conclusion", sa.Text(), nullable=False, server_default=""),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_by", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "status IN ('draft','review','ready')",
            name="ck_research_paper_status",
        ),
    )
    op.create_index("ix_research_papers_tenant_id", "research_papers", ["tenant_id"])
    op.create_index("ix_research_papers_project_id", "research_papers", ["project_id"])


def downgrade() -> None:
    op.drop_table("research_papers")
    op.drop_table("research_datasets")
    op.drop_table("research_experiments")
    op.drop_table("research_notes")
    op.drop_table("research_sources")
    op.drop_table("research_projects")
