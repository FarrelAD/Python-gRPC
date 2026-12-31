"""Place 2 PostgreSQL repository."""

from __future__ import annotations

from oyivolt_mbem.apps.external_service.models import ExternalTelemetryReadingModel
from oyivolt_mbem.core.storage.repository import BasePostgresTelemetryRepository


class ExternalPostgresRepository(BasePostgresTelemetryRepository):
    """Place 2 PostgreSQL telemetry repository."""

    def __init__(self, database_url: str) -> None:
        super().__init__(database_url, model_cls=ExternalTelemetryReadingModel)
