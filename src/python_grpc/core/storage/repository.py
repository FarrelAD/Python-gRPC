"""Telemetry persistence repositories (in-memory and async SQLAlchemy + PostgreSQL)."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from python_grpc.core.storage.models import TelemetryReadingModel
from python_grpc.proto import pzem_004t_pb2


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
        self, device_id: str | None = None, limit: int = 50
    ) -> list[pzem_004t_pb2.ReadingReport]: ...

    async def ping(self) -> bool: ...

    async def close(self) -> None: ...


class InMemoryTelemetryRepository:
    """In-memory telemetry store used for unit tests and ephemeral runs."""

    def __init__(self) -> None:
        self._readings: list[pzem_004t_pb2.ReadingReport] = []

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

    async def list_readings(
        self, device_id: str | None = None, limit: int = 50
    ) -> list[pzem_004t_pb2.ReadingReport]:
        items = self._readings
        if device_id:
            items = [r for r in items if r.device_id == device_id]
        return list(reversed(items))[:limit]

    async def ping(self) -> bool:
        return True

    async def close(self) -> None:
        return None


class PostgresTelemetryRepository:
    """Async SQLAlchemy + psycopg PostgreSQL telemetry repository."""

    def __init__(self, database_url: str) -> None:
        self._database_url: str = normalize_postgres_url(database_url)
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
            row = TelemetryReadingModel.from_proto(report)
            session.add(row)
            await session.commit()
            return row.id

    async def save_readings(
        self, reports: Sequence[pzem_004t_pb2.ReadingReport]
    ) -> int:
        if not reports:
            return 0
        async with self._session_factory() as session:
            rows = [TelemetryReadingModel.from_proto(r) for r in reports]
            session.add_all(rows)
            await session.commit()
            return len(rows)

    async def list_readings(
        self, device_id: str | None = None, limit: int = 50
    ) -> list[pzem_004t_pb2.ReadingReport]:
        async with self._session_factory() as session:
            stmt = select(TelemetryReadingModel).order_by(
                TelemetryReadingModel.id.desc()
            )
            if device_id:
                stmt = stmt.where(TelemetryReadingModel.device_id == device_id)
            stmt = stmt.limit(limit)
            result = await session.scalars(stmt)
            return [row.to_proto() for row in result.all()]

    async def ping(self) -> bool:
        try:
            async with self._engine.connect() as conn:
                await conn.execute(text("SELECT 1"))
            return True
        except Exception:
            return False

    async def close(self) -> None:
        await self._engine.dispose()
