"""Alembic environment for Place 2 (external-postgres)."""

from __future__ import annotations

from oyivolt_mbem.apps.external_service.config import settings
from oyivolt_mbem.apps.external_service.models import ExternalBase
from oyivolt_mbem.core.storage.migrations_runner import run_alembic_migrations

run_alembic_migrations(ExternalBase.metadata, default_url=settings.database_url)
