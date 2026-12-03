"""Database-backed locks for work that must not run concurrently per user."""
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy import text

from .database import engine


@asynccontextmanager
async def user_analysis_lock(user_id: str) -> AsyncIterator[bool]:
    """Hold a PostgreSQL advisory lock for one user's complete analysis."""
    connection = await engine.connect()
    acquired = False
    try:
        acquired = bool((await connection.execute(
            text("SELECT pg_try_advisory_lock(hashtext(:user_id))"),
            {"user_id": user_id},
        )).scalar())
        yield acquired
    finally:
        if acquired:
            await connection.execute(
                text("SELECT pg_advisory_unlock(hashtext(:user_id))"),
                {"user_id": user_id},
            )
        await connection.close()
