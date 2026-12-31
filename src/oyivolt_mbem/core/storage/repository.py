"""Shared telemetry repository protocol and async PostgreSQL base repository."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any, Protocol

from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from oyivolt_mbem.core.common.schemas import (
    BuildingSummaryResponse,
    TelemetrySummaryResponse,
)
from oyivolt_mbem.core.storage.in_memory import compute_summary
from oyivolt_mbem.core.storage.models import TelemetryReadingModel
from oyivolt_mbem.proto import pzem_004t_pb2


def normalize_postgres_url(url: str) -> str:
    """Normalize PostgreSQL connection URLs to use the async psycopg driver."""
    for prefix in ("postgresql+psycopg2://", "postgresql://", "postgres://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url.removeprefix(prefix)
    return url


class TelemetryRepository(Protocol):
    """Abstract persistence interface for telemetry readings."""

    async def save_reading(self, report: pzem_004t_pb2.ReadingReport) -> int: ...

    async def save_readings(
        self, reports: Sequence[pzem_004t_pb2.ReadingReport]
    ) -> int: ...

    async def list_readings(
        self,
        device_id: str | None = None,
        limit: int = 50,
        *,
        building_id: str | None = None,
        start_ms: int | None = None,
        end_ms: int | None = None,
        offset: int = 0,
    ) -> list[pzem_004t_pb2.ReadingReport]: ...

    async def list_devices(
        self, *, building_id: str | None = None
    ) -> list[pzem_004t_pb2.ReadingReport]: ...

    async def get_latest_reading(
        self, device_id: str, *, building_id: str | None = None
    ) -> pzem_004t_pb2.ReadingReport | None: ...

    async def get_summary(
        self,
        device_id: str | None = None,
        *,
        building_id: str | None = None,
        start_ms: int | None = None,
        end_ms: int | None = None,
    ) -> TelemetrySummaryResponse: ...

    async def list_buildings(self) -> list[BuildingSummaryResponse]: ...

    async def list_unsynced(
        self, limit: int = 100
    ) -> list[tuple[int, pzem_004t_pb2.ReadingReport]]: ...

    async def mark_synced(self, reading_id: int) -> None: ...

    async def ping(self) -> bool: ...

    async def close(self) -> None: ...


class BasePostgresTelemetryRepository:
    """Shared async SQLAlchemy + psycopg PostgreSQL telemetry repository."""

    def __init__(
        self,
        database_url: str,
        *,
        model_cls: type[Any] = TelemetryReadingModel,
    ) -> None:
        self._database_url: str = normalize_postgres_url(database_url)
        self._model_cls: type[Any] = model_cls
        self._engine: AsyncEngine = create_async_engine(
            self._database_url,
            pool_pre_ping=True,
        )
        self._session_factory: async_sessionmaker[AsyncSession] = async_sessionmaker(
            self._engine,
            expire_on_commit=False,
        )

    async def save_reading(self, report: pzem_004t_pb2.ReadingReport) -> int:
        async with self._session_factory() as session:
            row = self._model_cls.from_proto(report)
            session.add(row)
            await session.commit()
            return int(row.id)

    async def save_readings(
        self, reports: Sequence[pzem_004t_pb2.ReadingReport]
    ) -> int:
        if not reports:
            return 0
        async with self._session_factory() as session:
            rows = [self._model_cls.from_proto(r) for r in reports]
            session.add_all(rows)
            await session.commit()
            return len(rows)

    async def list_readings(
        self,
        device_id: str | None = None,
        limit: int = 50,
        *,
        building_id: str | None = None,
        start_ms: int | None = None,
        end_ms: int | None = None,
        offset: int = 0,
    ) -> list[pzem_004t_pb2.ReadingReport]:
        m = self._model_cls
        async with self._session_factory() as session:
            stmt = select(m).order_by(m.id.desc())
            if building_id:
                stmt = stmt.where(m.building_id == building_id)
            if device_id:
                stmt = stmt.where(m.device_id == device_id)
            if start_ms is not None:
                stmt = stmt.where(m.timestamp_unix_ms >= start_ms)
            if end_ms is not None:
                stmt = stmt.where(m.timestamp_unix_ms <= end_ms)
            stmt = stmt.offset(offset).limit(limit)
            result = await session.scalars(stmt)
            return [row.to_proto() for row in result.all()]

    async def list_devices(
        self, *, building_id: str | None = None
    ) -> list[pzem_004t_pb2.ReadingReport]:
        m = self._model_cls
        async with self._session_factory() as session:
            latest_q = select(func.max(m.id).label("max_id"))
            if building_id:
                latest_q = latest_q.where(m.building_id == building_id)
            latest_ids = latest_q.group_by(m.building_id, m.device_id).subquery()
            stmt = (
                select(m)
                .join(latest_ids, m.id == latest_ids.c.max_id)
                .order_by(m.building_id.asc(), m.device_id.asc())
            )
            result = await session.scalars(stmt)
            return [row.to_proto() for row in result.all()]

    async def get_latest_reading(
        self, device_id: str, *, building_id: str | None = None
    ) -> pzem_004t_pb2.ReadingReport | None:
        m = self._model_cls
        async with self._session_factory() as session:
            stmt = select(m).where(m.device_id == device_id)
            if building_id:
                stmt = stmt.where(m.building_id == building_id)
            stmt = stmt.order_by(m.id.desc()).limit(1)
            row = await session.scalar(stmt)
            return row.to_proto() if row is not None else None

    async def get_summary(
        self,
        device_id: str | None = None,
        *,
        building_id: str | None = None,
        start_ms: int | None = None,
        end_ms: int | None = None,
    ) -> TelemetrySummaryResponse:
        m = self._model_cls
        async with self._session_factory() as session:
            stmt = select(
                func.count(m.id),
                func.avg(m.voltage),
                func.avg(m.current),
                func.avg(m.active_power),
                func.max(m.active_power),
                func.min(m.energy),
                func.max(m.energy),
            )
            if building_id:
                stmt = stmt.where(m.building_id == building_id)
            if device_id:
                stmt = stmt.where(m.device_id == device_id)
            if start_ms is not None:
                stmt = stmt.where(m.timestamp_unix_ms >= start_ms)
            if end_ms is not None:
                stmt = stmt.where(m.timestamp_unix_ms <= end_ms)
            row = (await session.execute(stmt)).one()
            count = int(row[0] or 0)
            if count == 0:
                return compute_summary([], device_id, building_id)
            return TelemetrySummaryResponse(
                building_id=building_id,
                device_id=device_id,
                count=count,
                avg_voltage=round(float(row[1] or 0.0), 3),
                avg_current=round(float(row[2] or 0.0), 3),
                avg_active_power=round(float(row[3] or 0.0), 3),
                max_active_power=round(float(row[4] or 0.0), 3),
                energy_delta_kwh=round(float(row[6] or 0.0) - float(row[5] or 0.0), 4),
            )

    async def list_buildings(self) -> list[BuildingSummaryResponse]:
        m = self._model_cls
        async with self._session_factory() as session:
            agg_stmt = (
                select(
                    m.building_id,
                    func.count(func.distinct(m.device_id)),
                    func.count(m.id),
                    func.max(m.timestamp_unix_ms),
                    func.avg(m.power_factor),
                )
                .group_by(m.building_id)
                .order_by(m.building_id.asc())
            )
            agg_rows = (await session.execute(agg_stmt)).all()
            if not agg_rows:
                return []

            latest_ids = (
                select(func.max(m.id).label("max_id"))
                .group_by(m.building_id, m.device_id)
                .subquery()
            )
            latest_stmt = (
                select(
                    m.building_id,
                    func.sum(m.active_power),
                    func.sum(m.energy),
                )
                .join(latest_ids, m.id == latest_ids.c.max_id)
                .group_by(m.building_id)
            )
            latest_map = {
                row[0]: (float(row[1] or 0.0), float(row[2] or 0.0))
                for row in (await session.execute(latest_stmt)).all()
            }

            return [
                BuildingSummaryResponse(
                    building_id=row[0],
                    device_count=int(row[1] or 0),
                    reading_count=int(row[2] or 0),
                    latest_timestamp_ms=int(row[3] or 0),
                    total_active_power_w=round(
                        latest_map.get(row[0], (0.0, 0.0))[0], 3
                    ),
                    total_energy_kwh=round(latest_map.get(row[0], (0.0, 0.0))[1], 4),
                    avg_power_factor=round(float(row[4] or 0.0), 3),
                )
                for row in agg_rows
            ]

    async def list_unsynced(
        self, limit: int = 100
    ) -> list[tuple[int, pzem_004t_pb2.ReadingReport]]:
        return []

    async def mark_synced(self, reading_id: int) -> None:
        return None

    async def ping(self) -> bool:
        try:
            async with self._engine.connect() as conn:
                await conn.execute(text("SELECT 1"))
            return True
        except Exception:
            return False

    async def close(self) -> None:
        await self._engine.dispose()


PostgresTelemetryRepository = BasePostgresTelemetryRepository
