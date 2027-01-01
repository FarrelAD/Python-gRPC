"""Alembic environment for Central Service (central-postgres)."""

from __future__ import annotations

from oyivolt_mbem.apps.central_service.config import settings
from oyivolt_mbem.apps.central_service.models import CentralBase
from oyivolt_mbem.core.storage.migrations_runner import run_alembic_migrations

run_alembic_migrations(CentralBase.metadata, default_url=settings.database_url)
