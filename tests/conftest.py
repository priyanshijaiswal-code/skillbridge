"""Shared fixtures and environment defaults for SkillBridge tests."""
import os
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://postgres:postgres@localhost:5432/skillbridge_test")
os.environ.setdefault("GROQ_API_KEY", "test-groq-key")
os.environ.setdefault("JWT_SECRET_KEY", "test-secret-key-at-least-32-characters-long")

from app.database import Analysis, User, get_session  # noqa: E402
from app.main import app  # noqa: E402


class _FakeExecuteResult:
    def __init__(self, items=None, rowcount: int = 0):
        self._items = items or []
        self.rowcount = rowcount

    def scalar_one_or_none(self):
        return self._items[0] if self._items else None

    def scalar(self):
        return self._items[0] if self._items else None

    def scalars(self):
        return self

    def all(self):
        return list(self._items)


class InMemoryAsyncSession:
    """Minimal async SQLAlchemy session double for route unit tests."""

    def __init__(self) -> None:
        self.users: dict[str, User] = {}
        self.analyses: list[Analysis] = []

    def add(self, obj) -> None:
        if isinstance(obj, User):
            if not obj.created_at:
                obj.created_at = datetime.now(timezone.utc)
            self.users[obj.user_id] = obj
        elif isinstance(obj, Analysis):
            if not obj.id:
                obj.id = uuid4()
            if not obj.created_at:
                obj.created_at = datetime.now(timezone.utc)
            self.analyses.append(obj)

    async def commit(self) -> None:
        return None

    async def refresh(self, obj) -> None:
        return None

    async def execute(self, stmt, bind_params=None):
        sql = str(stmt)
        params = dict(bind_params or {})
        if not params and hasattr(stmt, "compile"):
            params = stmt.compile().params

        if "FROM users" in sql:
            uid = params.get("user_id_1")
            user = self.users.get(uid)
            return _FakeExecuteResult([user] if user else [])

        if "COUNT(*) FROM analyses" in sql:
            uid = params.get("uid")
            count = sum(1 for item in self.analyses if item.user_id == uid)
            return _FakeExecuteResult([count])

        if "EXTRACT(EPOCH" in sql:
            return _FakeExecuteResult([None])

        if "DELETE FROM analyses" in sql:
            uid = params.get("user_id_1")
            before = len(self.analyses)
            self.analyses = [item for item in self.analyses if item.user_id != uid]
            return _FakeExecuteResult(rowcount=before - len(self.analyses))

        if "FROM analyses" in sql:
            uid = params.get("user_id_1")
            rows = [item for item in self.analyses if item.user_id == uid]
            return _FakeExecuteResult(rows)

        return _FakeExecuteResult([])


@pytest.fixture
def fake_session() -> InMemoryAsyncSession:
    return InMemoryAsyncSession()


@pytest.fixture
def client(fake_session: InMemoryAsyncSession, monkeypatch: pytest.MonkeyPatch):
    async def _override_get_session():
        yield fake_session

    @asynccontextmanager
    async def _fake_lock(_user_id: str):
        yield True

    app.dependency_overrides[get_session] = _override_get_session
    monkeypatch.setattr("app.main.user_analysis_lock", _fake_lock)

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()
