"""Initial schema: create users and analyses tables with migratable foreign key

Revision ID: 001_initial_schema
Revises: 
Create Date: 2026-08-20 20:00:00.000000

"""
from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = '001_initial_schema'
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Create users table if not exists
    op.execute("""
        CREATE TABLE IF NOT EXISTS users (
            user_id VARCHAR(128) PRIMARY KEY,
            password_hash VARCHAR(255) NOT NULL,
            legacy_claimable BOOLEAN NOT NULL DEFAULT FALSE,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );
    """)
    op.execute("""
        ALTER TABLE users
        ADD COLUMN IF NOT EXISTS legacy_claimable BOOLEAN NOT NULL DEFAULT FALSE;
    """)

    # 2. Create analyses table if not exists
    op.execute("""
        CREATE TABLE IF NOT EXISTS analyses (
            id UUID PRIMARY KEY,
            user_id VARCHAR(128) NOT NULL,
            resume_filename VARCHAR(255) NOT NULL,
            resume_content_type VARCHAR(100) NOT NULL,
            resume_size_bytes INTEGER NOT NULL CHECK (resume_size_bytes > 0),
            resume_text TEXT NOT NULL,
            job_description TEXT NOT NULL,
            result_json JSONB NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );
    """)

    # 3. For existing deployments: backfill missing user rows for orphan legacy analyses before adding FK
    op.execute("""
        INSERT INTO users (user_id, password_hash, legacy_claimable, created_at)
        SELECT DISTINCT a.user_id, 'legacy_unmigrated_account', TRUE, NOW()
        FROM analyses a
        WHERE NOT EXISTS (
            SELECT 1 FROM users u WHERE u.user_id = a.user_id
        )
        ON CONFLICT (user_id) DO NOTHING;
    """)

    # 4. Add foreign key if not already present
    op.execute("""
        DO $$
        BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM pg_constraint WHERE conname = 'fk_analyses_user_id'
            ) THEN
                ALTER TABLE analyses
                ADD CONSTRAINT fk_analyses_user_id
                FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE;
            END IF;
        END $$;
    """)

    # 5. Create index
    op.execute("""
        CREATE INDEX IF NOT EXISTS ix_analyses_user_id_created_at
        ON analyses (user_id, created_at DESC);
    """)


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS analyses CASCADE;")
    op.execute("DROP TABLE IF EXISTS users CASCADE;")
