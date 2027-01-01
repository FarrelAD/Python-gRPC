"""Central PostgreSQL repository."""

from __future__ import annotations

from oyivolt_mbem.apps.central_service.models import CentralTelemetryReadingModel
from oyivolt_mbem.core.storage.repository import BasePostgresTelemetryRepository


class CentralPostgresRepository(BasePostgresTelemetryRepository):
    """Central PostgreSQL telemetry repository."""

    def __init__(self, database_url: str) -> None:
        super().__init__(database_url, model_cls=CentralTelemetryReadingModel)
