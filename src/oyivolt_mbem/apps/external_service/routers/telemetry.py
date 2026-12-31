"""Telemetry query, aggregation, and SSE live-stream endpoints for Place 2."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterable
from typing import Annotated

from fastapi import APIRouter, Query
from fastapi.sse import EventSourceResponse

from oyivolt_mbem.apps.external_service.dependencies import RepoDep, ServicerDep
from oyivolt_mbem.core.common.schemas import ReadingPayload, TelemetrySummaryResponse

router = APIRouter(prefix="/api/telemetry", tags=["Telemetry"])


@router.get("")
async def list_readings(
    repo: RepoDep,
    building_id: Annotated[str | None, Query()] = None,
    device_id: Annotated[str | None, Query()] = None,
    start_ms: Annotated[int | None, Query(ge=0)] = None,
    end_ms: Annotated[int | None, Query(ge=0)] = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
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


@router.get("/summary")
async def get_summary(
    repo: RepoDep,
    building_id: Annotated[str | None, Query()] = None,
    device_id: Annotated[str | None, Query()] = None,
    start_ms: Annotated[int | None, Query(ge=0)] = None,
    end_ms: Annotated[int | None, Query(ge=0)] = None,
) -> TelemetrySummaryResponse:
    """Return aggregated electrical stats (avg/max power, voltage, current, energy delta)."""
    return await repo.get_summary(
        device_id=device_id,
        building_id=building_id,
        start_ms=start_ms,
        end_ms=end_ms,
    )


@router.get("/live", response_class=EventSourceResponse)
async def stream_live_telemetry(
    servicer: ServicerDep,
    device_id: Annotated[str, Query()] = "*",
    building_id: Annotated[str | None, Query()] = None,
) -> AsyncIterable[ReadingPayload]:
    """Stream live telemetry readings over Server-Sent Events (SSE)."""
    try:
        async for reading in servicer.subscribe(device_id, building_id=building_id):
            yield ReadingPayload.from_proto(reading)
    except asyncio.CancelledError:
        return
