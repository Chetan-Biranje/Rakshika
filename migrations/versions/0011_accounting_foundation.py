"""Accounting foundations; journal snapshots and non-statutory invoice drafts."""
from alembic import op
import sqlalchemy as sa

revision = "0011_accounting_foundation"
down_revision = "0010_people_procurement"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("ledger_accounts",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(36), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_by", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("code", sa.String(48), nullable=False),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.UniqueConstraint("tenant_id", "code", name="uq_ledger_code"),
        sa.CheckConstraint("kind IN ('asset','liability','equity','income','expense')", name="ck_ledger_kind"),
    )
    op.create_index("ix_ledger_accounts_tenant_id", "ledger_accounts", ["tenant_id"])
    op.create_table("journal_entries",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(36), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_by", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reference", sa.String(48), nullable=False),
        sa.Column("entry_date", sa.Date(), nullable=False),
        sa.Column("memo", sa.String(240), nullable=False),
        sa.Column("lines", sa.JSON(), nullable=False),
        sa.Column("total_minor", sa.BigInteger(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("posted_by", sa.String(36), sa.ForeignKey("users.id"), nullable=True),
        sa.UniqueConstraint("tenant_id", "reference", name="uq_journal_ref"),
        sa.CheckConstraint("total_minor > 0", name="ck_journal_total"),
        sa.CheckConstraint("status IN ('draft','posted')", name="ck_journal_status"),
    )
    op.create_index("ix_journal_entries_tenant_id", "journal_entries", ["tenant_id"])
    op.create_table("invoice_drafts",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(36), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_by", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reference", sa.String(48), nullable=False),
        sa.Column("customer_id", sa.String(36), sa.ForeignKey("customers.id"), nullable=False),
        sa.Column("invoice_date", sa.Date(), nullable=False),
        sa.Column("lines", sa.JSON(), nullable=False),
        sa.Column("subtotal_minor", sa.BigInteger(), nullable=False),
        sa.Column("tax_minor", sa.BigInteger(), nullable=False),
        sa.Column("total_minor", sa.BigInteger(), nullable=False),
        sa.UniqueConstraint("tenant_id", "reference", name="uq_invoice_draft_ref"),
        sa.CheckConstraint("subtotal_minor > 0 AND tax_minor >= 0 AND total_minor = subtotal_minor + tax_minor", name="ck_invoice_draft_total"),
    )
    op.create_index("ix_invoice_drafts_tenant_id", "invoice_drafts", ["tenant_id"])


def downgrade():
    op.drop_table("invoice_drafts")
    op.drop_table("journal_entries")
    op.drop_table("ledger_accounts")
