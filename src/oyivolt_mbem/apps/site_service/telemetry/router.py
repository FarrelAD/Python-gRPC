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
from oyivolt_mbem.apps.site_service.telemetry import service
from oyivolt_mbem.apps.site_service.telemetry.schemas import (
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
    return await service.list_readings(
        repo,
        device_id=device_id,
        start_ms=start_ms,
        end_ms=end_ms,
        limit=limit,
        offset=offset,
    )


@router.get("/summary")
async def get_summary(
    repo: RepoDep,
    device_id: Annotated[str | None, Query()] = None,
    start_ms: Annotated[int | None, Query(ge=0)] = None,
    end_ms: Annotated[int | None, Query(ge=0)] = None,
) -> TelemetrySummaryResponse:
    """Return aggregated local electrical stats over a time window."""
    return await service.get_summary(
        repo,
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
    async for payload in service.stream_live_telemetry(hub, device_id=device_id):
        yield payload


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
    return await service.report_reading(
        repo, forwarder, hub, payload, building_id=building_id
    )
