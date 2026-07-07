"""Async SQLAlchemy engine, Base, and session dependency.

The engine is created lazily on first use so the app can boot without a
DATABASE_URL (mock-first). Configure DATABASE_URL in .env before hitting any
DB-backed endpoint.
"""

import re
from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from config.env_config import settings


class Base(DeclarativeBase):
    """Declarative base for all ORM models."""


def to_async_url(url: str) -> str:
    """Normalize any Postgres URL to the async asyncpg driver form.

    Accepts postgresql://, postgres://, postgresql+psycopg2://, etc. and rewrites
    the driver to asyncpg so the async engine works regardless of what was provided.
    """
    url = re.sub(r"^postgres(?:ql)?\+[a-z0-9]+://", "postgresql+asyncpg://", url)
    url = re.sub(r"^postgres(?:ql)?://", "postgresql+asyncpg://", url)
    return url


_engine: AsyncEngine | None = None
_sessionmaker: async_sessionmaker[AsyncSession] | None = None


def _init_engine() -> None:
    global _engine, _sessionmaker
    if not settings.database_url:
        raise RuntimeError(
            "DATABASE_URL is not configured. Set it in .env "
            "(postgresql+asyncpg://user:pass@host:5432/db) before using the database."
        )
    _engine = create_async_engine(
        to_async_url(settings.database_url),
        echo=settings.db_echo,
        pool_pre_ping=True,
    )
    _sessionmaker = async_sessionmaker(_engine, class_=AsyncSession, expire_on_commit=False)


def get_engine() -> AsyncEngine:
    if _engine is None:
        _init_engine()
    assert _engine is not None
    return _engine


def get_sessionmaker() -> async_sessionmaker[AsyncSession]:
    if _sessionmaker is None:
        _init_engine()
    assert _sessionmaker is not None
    return _sessionmaker


async def get_db_session() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI dependency yielding a transactional async session."""
    session_factory = get_sessionmaker()
    async with session_factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
