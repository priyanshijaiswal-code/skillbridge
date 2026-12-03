"""Allow owners to claim pre-auth analysis histories during account registration.

Revision ID: 002_legacy_claimable_accounts
Revises: 001_initial_schema
"""
from alembic import op

revision = "002_legacy_claimable_accounts"
down_revision = "001_initial_schema"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        ALTER TABLE users
        ADD COLUMN IF NOT EXISTS legacy_claimable BOOLEAN NOT NULL DEFAULT FALSE;
    """)
    op.execute("""
        UPDATE users
        SET legacy_claimable = TRUE
        WHERE password_hash = 'legacy_unmigrated_account';
    """)


def downgrade() -> None:
    op.execute("ALTER TABLE users DROP COLUMN IF EXISTS legacy_claimable;")
