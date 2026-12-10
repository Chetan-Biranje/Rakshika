"""Persist revoked access tokens until their expiration."""
from alembic import op
import sqlalchemy as sa

revision = "0007_token_revocation"
down_revision = "0006_billing_audit"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("revoked_access_tokens",
        sa.Column("jti", sa.String(36), primary_key=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False))
    op.create_index("ix_revoked_access_tokens_expires_at", "revoked_access_tokens", ["expires_at"])


def downgrade():
    op.drop_index("ix_revoked_access_tokens_expires_at", table_name="revoked_access_tokens")
    op.drop_table("revoked_access_tokens")
