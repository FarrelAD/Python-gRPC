"""Telemetry persistence repositories (in-memory and async SQLAlchemy + PostgreSQL)."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Protocol

from sqlalchemy import func, select, text, update
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from python_grpc.core.common.schemas import TelemetrySummaryResponse
from python_grpc.core.storage.models import (
    OnsiteTelemetryReadingModel,
    TelemetryReadingModel,
)
from python_grpc.proto import pzem_004t_pb2


def normalize_postgres_url(url: str) -> str:
    """Normalize PostgreSQL connection URLs to use the async psycopg driver."""
    for prefix in ("postgresql+psycopg2://", "postgresql://", "postgres://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url.removeprefix(prefix)
    return url


def _compute_summary(
    reports: Sequence[pzem_004t_pb2.ReadingReport],
    device_id: str | None,
) -> TelemetrySummaryResponse:
    if not reports:
        return TelemetrySummaryResponse(
            device_id=device_id,
            count=0,
            avg_voltage=0.0,
            avg_current=0.0,
            avg_active_power=0.0,
            max_active_power=0.0,
            energy_delta_kwh=0.0,
        )
    n = len(reports)
    energies = [r.energy for r in reports]
    return TelemetrySummaryResponse(
        device_id=device_id,
        count=n,
        avg_voltage=round(sum(r.voltage for r in reports) / n, 3),
        avg_current=round(sum(r.current for r in reports) / n, 3),
        avg_active_power=round(sum(r.active_power for r in reports) / n, 3),
        max_active_power=round(max(r.active_power for r in reports), 3),
        energy_delta_kwh=round(max(energies) - min(energies), 4),
    )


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
        start_ms: int | None = None,
        end_ms: int | None = None,
        offset: int = 0,
    ) -> list[pzem_004t_pb2.ReadingReport]: ...

    async def list_devices(self) -> list[pzem_004t_pb2.ReadingReport]: ...

    async def get_latest_reading(
        self, device_id: str
    ) -> pzem_004t_pb2.ReadingReport | None: ...

    async def get_summary(
        self,
        device_id: str | None = None,
        *,
        start_ms: int | None = None,
        end_ms: int | None = None,
    ) -> TelemetrySummaryResponse: ...

    async def list_unsynced(
        self, limit: int = 100
    ) -> list[tuple[int, pzem_004t_pb2.ReadingReport]]: ...

    async def mark_synced(self, reading_id: int) -> None: ...

    async def ping(self) -> bool: ...

    async def close(self) -> None: ...


class InMemoryTelemetryRepository:
    """In-memory telemetry store used for unit tests and ephemeral runs."""

    def __init__(self) -> None:
        self._readings: list[pzem_004t_pb2.ReadingReport] = []
        self._synced_ids: set[int] = set()

    @property
    def readings(self) -> list[pzem_004t_pb2.ReadingReport]:
        return self._readings

    async def save_reading(self, report: pzem_004t_pb2.ReadingReport) -> int:
        self._readings.append(report)
        return len(self._readings)

    async def save_readings(
        self, reports: Sequence[pzem_004t_pb2.ReadingReport]
    ) -> int:
        self._readings.extend(reports)
        return len(reports)

    def _filter(
        self,
        device_id: str | None = None,
        start_ms: int | None = None,
        end_ms: int | None = None,
    ) -> list[pzem_004t_pb2.ReadingReport]:
        items = self._readings
        if device_id:
            items = [r for r in items if r.device_id == device_id]
        if start_ms is not None:
            items = [r for r in items if r.timestamp_unix_ms >= start_ms]
        if end_ms is not None:
            items = [r for r in items if r.timestamp_unix_ms <= end_ms]
        return items

    async def list_readings(
        self,
        device_id: str | None = None,
        limit: int = 50,
        *,
        start_ms: int | None = None,
        end_ms: int | None = None,
        offset: int = 0,
    ) -> list[pzem_004t_pb2.ReadingReport]:
        items = list(reversed(self._filter(device_id, start_ms, end_ms)))
        return items[offset : offset + limit]

    async def list_devices(self) -> list[pzem_004t_pb2.ReadingReport]:
        latest_by_device: dict[str, pzem_004t_pb2.ReadingReport] = {}
        for r in self._readings:
            latest_by_device[r.device_id] = r
        return list(latest_by_device.values())

    async def get_latest_reading(
        self, device_id: str
    ) -> pzem_004t_pb2.ReadingReport | None:
        for r in reversed(self._readings):
            if r.device_id == device_id:
                return r
        return None

    async def get_summary(
        self,
        device_id: str | None = None,
        *,
        start_ms: int | None = None,
        end_ms: int | None = None,
    ) -> TelemetrySummaryResponse:
        return _compute_summary(self._filter(device_id, start_ms, end_ms), device_id)

    async def list_unsynced(
        self, limit: int = 100
    ) -> list[tuple[int, pzem_004t_pb2.ReadingReport]]:
        unsynced: list[tuple[int, pzem_004t_pb2.ReadingReport]] = []
        for idx, r in enumerate(self._readings, start=1):
            if idx not in self._synced_ids:
                unsynced.append((idx, r))
                if len(unsynced) >= limit:
                    break
        return unsynced

    async def mark_synced(self, reading_id: int) -> None:
        self._synced_ids.add(reading_id)

    async def ping(self) -> bool:
        return True

    async def close(self) -> None:
        return None


class PostgresTelemetryRepository:
    """Async SQLAlchemy + psycopg PostgreSQL telemetry repository."""

    def __init__(
        self,
        database_url: str,
        *,
        model_cls: type[TelemetryReadingModel]
        | type[OnsiteTelemetryReadingModel] = TelemetryReadingModel,
    ) -> None:
        self._database_url: str = normalize_postgres_url(database_url)
        self._model_cls = model_cls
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
            return row.id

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
        start_ms: int | None = None,
        end_ms: int | None = None,
        offset: int = 0,
    ) -> list[pzem_004t_pb2.ReadingReport]:
        async with self._session_factory() as session:
            stmt = select(TelemetryReadingModel).order_by(
                TelemetryReadingModel.id.desc()
            )
            if device_id:
                stmt = stmt.where(TelemetryReadingModel.device_id == device_id)
            if start_ms is not None:
                stmt = stmt.where(TelemetryReadingModel.timestamp_unix_ms >= start_ms)
            if end_ms is not None:
                stmt = stmt.where(TelemetryReadingModel.timestamp_unix_ms <= end_ms)
            stmt = stmt.offset(offset).limit(limit)
            result = await session.scalars(stmt)
            return [row.to_proto() for row in result.all()]

    async def list_devices(self) -> list[pzem_004t_pb2.ReadingReport]:
        async with self._session_factory() as session:
            latest_ids = (
                select(func.max(TelemetryReadingModel.id).label("max_id"))
                .group_by(TelemetryReadingModel.device_id)
                .subquery()
            )
            stmt = (
                select(TelemetryReadingModel)
                .join(latest_ids, TelemetryReadingModel.id == latest_ids.c.max_id)
                .order_by(TelemetryReadingModel.device_id.asc())
            )
            result = await session.scalars(stmt)
            return [row.to_proto() for row in result.all()]

    async def get_latest_reading(
        self, device_id: str
    ) -> pzem_004t_pb2.ReadingReport | None:
        async with self._session_factory() as session:
            stmt = (
                select(TelemetryReadingModel)
                .where(TelemetryReadingModel.device_id == device_id)
                .order_by(TelemetryReadingModel.id.desc())
                .limit(1)
            )
            row = await session.scalar(stmt)
            return row.to_proto() if row is not None else None

    async def get_summary(
        self,
        device_id: str | None = None,
        *,
        start_ms: int | None = None,
        end_ms: int | None = None,
    ) -> TelemetrySummaryResponse:
        async with self._session_factory() as session:
            stmt = select(
                func.count(TelemetryReadingModel.id),
                func.avg(TelemetryReadingModel.voltage),
                func.avg(TelemetryReadingModel.current),
                func.avg(TelemetryReadingModel.active_power),
                func.max(TelemetryReadingModel.active_power),
                func.min(TelemetryReadingModel.energy),
                func.max(TelemetryReadingModel.energy),
            )
            if device_id:
                stmt = stmt.where(TelemetryReadingModel.device_id == device_id)
            if start_ms is not None:
                stmt = stmt.where(TelemetryReadingModel.timestamp_unix_ms >= start_ms)
            if end_ms is not None:
                stmt = stmt.where(TelemetryReadingModel.timestamp_unix_ms <= end_ms)
            row = (await session.execute(stmt)).one()
            count = int(row[0] or 0)
            if count == 0:
                return _compute_summary([], device_id)
            return TelemetrySummaryResponse(
                device_id=device_id,
                count=count,
                avg_voltage=round(float(row[1] or 0.0), 3),
                avg_current=round(float(row[2] or 0.0), 3),
                avg_active_power=round(float(row[3] or 0.0), 3),
                max_active_power=round(float(row[4] or 0.0), 3),
                energy_delta_kwh=round(float(row[6] or 0.0) - float(row[5] or 0.0), 4),
            )

    async def list_unsynced(
        self, limit: int = 100
    ) -> list[tuple[int, pzem_004t_pb2.ReadingReport]]:
        if not hasattr(self._model_cls, "synced_at"):
            return []
        async with self._session_factory() as session:
            stmt = (
                select(OnsiteTelemetryReadingModel)
                .where(OnsiteTelemetryReadingModel.synced_at.is_(None))
                .order_by(OnsiteTelemetryReadingModel.id.asc())
                .limit(limit)
            )
            result = await session.scalars(stmt)
            return [(row.id, row.to_proto()) for row in result.all()]

    async def mark_synced(self, reading_id: int) -> None:
        if not hasattr(self._model_cls, "synced_at"):
            return
        async with self._session_factory() as session:
            stmt = (
                update(OnsiteTelemetryReadingModel)
                .where(OnsiteTelemetryReadingModel.id == reading_id)
                .values(synced_at=datetime.now(UTC))
            )
            await session.execute(stmt)
            await session.commit()

    async def ping(self) -> bool:
        try:
            async with self._engine.connect() as conn:
                await conn.execute(text("SELECT 1"))
            return True
        except Exception:
            return False

    async def close(self) -> None:
        await self._engine.dispose()
