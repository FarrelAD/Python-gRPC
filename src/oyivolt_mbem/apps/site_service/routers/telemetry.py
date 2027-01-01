"""Telemetry ingestion, query, aggregation, and LAN SSE endpoints for Site Service."""

from __future__ import annotations

from collections.abc import AsyncIterable
from typing import Annotated

from fastapi import APIRouter, Query, Request
from fastapi.sse import EventSourceResponse

from oyivolt_mbem.apps.site_service.dependencies import (
    ForwarderDep,
    HubDep,
    RepoDep,
)
from oyivolt_mbem.apps.site_service.hub import ingest_reading
from oyivolt_mbem.core.common.schemas import (
    AckResponse,
    ReadingPayload,
    TelemetrySummaryResponse,
)

router = APIRouter(prefix="/api/telemetry", tags=["Telemetry"])


@router.get("")
async def list_readings(
    repo: RepoDep,
    device_id: Annotated[str | None, Query()] = None,
    start_ms: Annotated[int | None, Query(ge=0)] = None,
    end_ms: Annotated[int | None, Query(ge=0)] = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[ReadingPayload]:
    """Query local telemetry history with optional device, time-range, and pagination filters."""
    reports = await repo.list_readings(
        device_id=device_id,
        limit=limit,
        start_ms=start_ms,
        end_ms=end_ms,
        offset=offset,
    )
    return [ReadingPayload.from_proto(r) for r in reports]


@router.get("/summary")
async def get_summary(
    repo: RepoDep,
    device_id: Annotated[str | None, Query()] = None,
    start_ms: Annotated[int | None, Query(ge=0)] = None,
    end_ms: Annotated[int | None, Query(ge=0)] = None,
) -> TelemetrySummaryResponse:
    """Return aggregated local electrical stats over a time window."""
    return await repo.get_summary(
        device_id=device_id,
        start_ms=start_ms,
        end_ms=end_ms,
    )


@router.get("/live", response_class=EventSourceResponse)
async def stream_live_telemetry(
    hub: HubDep,
    device_id: Annotated[str, Query()] = "*",
) -> AsyncIterable[ReadingPayload]:
    """Stream live local telemetry readings over Server-Sent Events (SSE)."""
    async for reading in hub.subscribe(device_id):
        yield ReadingPayload.from_proto(reading)


@router.post("")
async def report_reading(
    request: Request,
    payload: ReadingPayload,
    repo: RepoDep,
    hub: HubDep,
    forwarder: ForwarderDep,
) -> AckResponse:
    """Ingest a telemetry reading locally and enqueue it for outbound gRPC forwarding."""
    building_id: str | None = getattr(request.app.state, "building_id", None)
    ack = await ingest_reading(
        repo, forwarder, hub, payload.to_proto(), building_id=building_id
    )
    return AckResponse(
        success=ack.success,
        message=ack.message,
        received_at_unix_ms=ack.received_at_unix_ms,
    )
