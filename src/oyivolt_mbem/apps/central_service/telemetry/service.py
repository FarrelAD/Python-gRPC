"""Business logic for Central telemetry queries, aggregations, and SSE streaming."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterable

from oyivolt_mbem.apps.central_service.telemetry.schemas import (
    ReadingPayload,
    TelemetrySummaryResponse,
)
from oyivolt_mbem.core.common.servicer import DeviceTelemetryServicer
from oyivolt_mbem.core.storage import TelemetryRepository


async def list_readings(
    repo: TelemetryRepository,
    *,
    building_id: str | None = None,
    device_id: str | None = None,
    start_ms: int | None = None,
    end_ms: int | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[ReadingPayload]:
    """Query telemetry history with optional building, device, time-range, and pagination filters."""
    reports = await repo.list_readings(
        device_id=device_id,
        limit=limit,
        building_id=building_id,
        start_ms=start_ms,
        end_ms=end_ms,
        offset=offset,
    )
    return [ReadingPayload.from_proto(r) for r in reports]


async def get_summary(
    repo: TelemetryRepository,
    *,
    building_id: str | None = None,
    device_id: str | None = None,
    start_ms: int | None = None,
    end_ms: int | None = None,
) -> TelemetrySummaryResponse:
    """Return aggregated electrical stats (avg/max power, voltage, current, energy delta)."""
    return await repo.get_summary(
        device_id=device_id,
        building_id=building_id,
        start_ms=start_ms,
        end_ms=end_ms,
    )


async def stream_live_telemetry(
    servicer: DeviceTelemetryServicer,
    *,
    device_id: str = "*",
    building_id: str | None = None,
) -> AsyncIterable[ReadingPayload]:
    """Stream live telemetry readings from the gRPC servicer."""
    try:
        async for reading in servicer.subscribe(device_id, building_id=building_id):
            yield ReadingPayload.from_proto(reading)
    except asyncio.CancelledError:
        return
