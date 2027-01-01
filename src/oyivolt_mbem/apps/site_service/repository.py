"""Site PostgreSQL repository with transactional outbox support."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import override

from sqlalchemy import select, update

from oyivolt_mbem.apps.site_service.models import SiteTelemetryReadingModel
from oyivolt_mbem.core.storage.repository import BasePostgresTelemetryRepository
from oyivolt_mbem.proto import pzem_004t_pb2


class SitePostgresRepository(BasePostgresTelemetryRepository):
    """Site PostgreSQL telemetry repository with outbox sync tracking."""

    def __init__(self, database_url: str) -> None:
        super().__init__(database_url, model_cls=SiteTelemetryReadingModel)

    @override
    async def list_unsynced(
        self, limit: int = 100
    ) -> list[tuple[int, pzem_004t_pb2.ReadingReport]]:
        async with self._session_factory() as session:
            stmt = (
                select(SiteTelemetryReadingModel)
                .where(SiteTelemetryReadingModel.synced_at.is_(None))
                .order_by(SiteTelemetryReadingModel.id.asc())
                .limit(limit)
            )
            result = await session.scalars(stmt)
            return [(row.id, row.to_proto()) for row in result.all()]

    @override
    async def mark_synced(self, reading_id: int) -> None:
        async with self._session_factory() as session:
            stmt = (
                update(SiteTelemetryReadingModel)
                .where(SiteTelemetryReadingModel.id == reading_id)
                .values(synced_at=datetime.now(UTC))
            )
            await session.execute(stmt)
            await session.commit()
