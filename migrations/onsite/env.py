"""Alembic environment for Place 1 (onsite-postgres)."""

from __future__ import annotations

from python_grpc.apps.onsite_fastapi.config import settings
from python_grpc.apps.onsite_fastapi.models import OnsiteBase
from python_grpc.core.storage.migrations_runner import run_alembic_migrations

run_alembic_migrations(OnsiteBase.metadata, default_url=settings.database_url)
