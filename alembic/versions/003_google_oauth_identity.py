"""Store the stable Google OpenID Connect subject for Google-authenticated users.

Revision ID: 003_google_oauth_identity
Revises: 002_legacy_claimable_accounts
"""
from alembic import op

revision = "003_google_oauth_identity"
down_revision = "002_legacy_claimable_accounts"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS google_subject VARCHAR(255);")
    op.execute("CREATE UNIQUE INDEX IF NOT EXISTS uq_users_google_subject ON users (google_subject) WHERE google_subject IS NOT NULL;")


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS uq_users_google_subject;")
    op.execute("ALTER TABLE users DROP COLUMN IF EXISTS google_subject;")
