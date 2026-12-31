"""Shared async Alembic migration runner for Place 1 and Place 2."""

from __future__ import annotations

import asyncio
import os
import sys
from logging.config import fileConfig

from alembic import context
from sqlalchemy import MetaData, pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import async_engine_from_config

from oyivolt_mbem.core.storage.repository import normalize_postgres_url


def run_alembic_migrations(
    target_metadata: MetaData,
    *,
    default_url: str | None = None,
) -> None:
    """Execute Alembic migrations (offline or async online) for the given metadata."""
    config = context.config
    if config.config_file_name is not None:
        fileConfig(config.config_file_name, disable_existing_loggers=False)

    def _get_database_url() -> str:
        raw = (
            config.get_main_option("sqlalchemy.url")
            or os.environ.get("DATABASE_URL")
            or default_url
        )
        if not raw:
            raise RuntimeError("DATABASE_URL is not configured for Alembic migrations.")
        return normalize_postgres_url(raw)

    def _run_offline() -> None:
        context.configure(
            url=_get_database_url(),
            target_metadata=target_metadata,
            literal_binds=True,
            dialect_opts={"paramstyle": "named"},
        )
        with context.begin_transaction():
            context.run_migrations()

    def _do_run(connection: Connection) -> None:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()

    async def _run_async() -> None:
        section = config.get_section(config.config_ini_section, {})
        section["sqlalchemy.url"] = _get_database_url()
        connectable = async_engine_from_config(
            section,
            prefix="sqlalchemy.",
            poolclass=pool.NullPool,
        )
        async with connectable.connect() as connection:
            await connection.run_sync(_do_run)
        await connectable.dispose()

    if context.is_offline_mode():
        _run_offline()
    else:
        loop_factory = asyncio.SelectorEventLoop if sys.platform == "win32" else None
        asyncio.run(_run_async(), loop_factory=loop_factory)
