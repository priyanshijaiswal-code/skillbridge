"""Tests for password hashing, JWT tokens, and settings validation."""
from datetime import datetime, timedelta, timezone

import pytest
from jose import jwt
from pydantic import ValidationError

from app.auth import create_access_token, decode_access_token, hash_password, verify_password
from app.config import Settings, settings


def test_password_roundtrip_and_long_password_handling():
    long_a = "x" * 80 + "-alpha"
    long_b = "x" * 80 + "-beta"

    hashed = hash_password(long_a)
    assert hashed != long_a
    assert verify_password(long_a, hashed) is True
    assert verify_password(long_b, hashed) is False


def test_verify_password_handles_sentinel_and_corrupt_hashes():
    assert verify_password("any-password", "oauth_only") is False
    assert verify_password("any-password", "legacy_unmigrated_account") is False
    assert verify_password("any-password", "") is False


def test_jwt_create_and_decode_roundtrip():
    token = create_access_token("candidate_01")
    assert decode_access_token(token) == "candidate_01"


def test_jwt_rejects_expired_wrong_type_and_non_string_sub():
    expired = jwt.encode(
        {"sub": "candidate_01", "type": "access", "exp": datetime.now(timezone.utc) - timedelta(minutes=5)},
        settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
    )
    assert decode_access_token(expired) is None

    wrong_type = jwt.encode(
        {"sub": "candidate_01", "type": "refresh", "exp": datetime.now(timezone.utc) + timedelta(minutes=5)},
        settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
    )
    assert decode_access_token(wrong_type) is None

    non_str_sub = jwt.encode(
        {"sub": 12345, "type": "access", "exp": datetime.now(timezone.utc) + timedelta(minutes=5)},
        settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
    )
    assert decode_access_token(non_str_sub) is None


def test_settings_normalizes_postgres_urls_and_validates_secret_length():
    cfg = Settings(
        database_url="postgres://user:pass@host:5432/db",
        groq_api_key="key",
        jwt_secret_key="a" * 32,
        cors_origins="https://app.example.com, http://localhost:5173",
    )
    assert cfg.database_url == "postgresql+asyncpg://user:pass@host:5432/db"
    assert cfg.cors_origins_list == ["https://app.example.com", "http://localhost:5173"]

    with pytest.raises(ValidationError):
        Settings(
            database_url="postgresql://user:pass@host:5432/db",
            groq_api_key="key",
            jwt_secret_key="too-short",
        )
