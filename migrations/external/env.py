"""Alembic environment for Place 2 (external-postgres)."""

from __future__ import annotations

from python_grpc.apps.external_service.config import settings
from python_grpc.core.storage.migrations_runner import run_alembic_migrations
from python_grpc.core.storage.models import ExternalBase

run_alembic_migrations(ExternalBase.metadata, default_url=settings.database_url)
