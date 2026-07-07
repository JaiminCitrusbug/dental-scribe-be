"""Alembic environment (async engine).

The DB URL is taken from config.env_config (not alembic.ini). All feature models
are imported via src.domain.registry so autogenerate sees the full metadata.
"""

import asyncio
from logging.config import fileConfig

from sqlalchemy.ext.asyncio import async_engine_from_config
from sqlalchemy import pool

from alembic import context

from config.db_connection import Base, to_async_url
from config.env_config import settings
import src.domain.registry  # noqa: F401  (registers all ORM models)

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Inject the real (async) database URL from settings.
_async_url = to_async_url(settings.database_url) if settings.database_url else None
if _async_url:
    config.set_main_option("sqlalchemy.url", _async_url)

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    context.configure(
        url=_async_url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection) -> None:
    context.configure(connection=connection, target_metadata=target_metadata, compare_type=True)
    with context.begin_transaction():
        context.run_migrations()


async def run_migrations_online() -> None:
    connectable = async_engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)
    await connectable.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    asyncio.run(run_migrations_online())
