"""Async database engine and session helpers."""

from __future__ import annotations

from collections.abc import AsyncIterator
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine

from config.settings import settings
from database.models import Base


def _ensure_sqlite_parent_dir(database_url: str) -> None:
    """Create the parent directory for a local SQLite database URL when needed."""
    prefix = "sqlite+aiosqlite:///"
    if not database_url.startswith(prefix):
        return

    raw_path = database_url.removeprefix(prefix)
    if raw_path in (":memory:", ""):
        return

    db_path = Path(raw_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)


def create_engine(database_url: str | None = None) -> AsyncEngine:
    """Create an async SQLAlchemy engine for the configured database."""
    url = database_url or settings.database_url
    _ensure_sqlite_parent_dir(url)
    return create_async_engine(url, echo=False, future=True)


engine = create_engine()
SessionLocal = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)


async def init_db(db_engine: AsyncEngine | None = None) -> None:
    """Create all database tables if they do not already exist."""
    selected_engine = db_engine or engine
    async with selected_engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)


async def drop_db(db_engine: AsyncEngine | None = None) -> None:
    """Drop all database tables for tests or local resets."""
    selected_engine = db_engine or engine
    async with selected_engine.begin() as connection:
        await connection.run_sync(Base.metadata.drop_all)


async def get_session() -> AsyncIterator[AsyncSession]:
    """Yield an async session and close it after use."""
    async with SessionLocal() as session:
        yield session
