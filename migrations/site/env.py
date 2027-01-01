"""Alembic environment for Site Service (site-postgres)."""

from __future__ import annotations

from oyivolt_mbem.apps.site_service.config import settings
from oyivolt_mbem.apps.site_service.models import SiteBase
from oyivolt_mbem.core.storage.migrations_runner import run_alembic_migrations

run_alembic_migrations(SiteBase.metadata, default_url=settings.database_url)
