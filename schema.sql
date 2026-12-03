-- Run this once against PostgreSQL before starting the API.

CREATE TABLE IF NOT EXISTS users (
    user_id VARCHAR(128) PRIMARY KEY,
    password_hash VARCHAR(255) NOT NULL,
    legacy_claimable BOOLEAN NOT NULL DEFAULT FALSE,
    google_subject VARCHAR(255) UNIQUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS analyses (
    id UUID PRIMARY KEY,
    user_id VARCHAR(128) NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    resume_filename VARCHAR(255) NOT NULL,
    resume_content_type VARCHAR(100) NOT NULL,
    resume_size_bytes INTEGER NOT NULL CHECK (resume_size_bytes > 0),
    resume_text TEXT NOT NULL,
    job_description TEXT NOT NULL,
    result_json JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS ix_analyses_user_id_created_at
    ON analyses (user_id, created_at DESC);
