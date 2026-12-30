"""Telemetry REST endpoints forwarding payloads to internal gRPC collector."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator, AsyncIterable
from typing import Annotated

import grpc
from fastapi import APIRouter, HTTPException, Query
from fastapi.sse import EventSourceResponse

from python_grpc.apps.rest_gateway.dependencies import TelemetryStubDep
from python_grpc.apps.rest_gateway.schemas import (
    AckResponse,
    BatchSummaryResponse,
    ReadingPayload,
)
from python_grpc.proto import pzem_004t_pb2

router = APIRouter(prefix="/api/telemetry", tags=["Telemetry"])


@router.get("")
async def list_readings(
    stub: TelemetryStubDep,
    device_id: Annotated[str | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 50,
) -> list[ReadingPayload]:
    """Query persisted telemetry readings from the gRPC collector."""
    request = pzem_004t_pb2.GetReadingsRequest(
        device_id=device_id or "",
        limit=limit,
    )
    try:
        response = await stub.GetReadings(request, timeout=5.0)
        return [
            ReadingPayload(
                device_id=r.device_id,
                device_type=r.device_type,
                timestamp_unix_ms=r.timestamp_unix_ms,
                voltage=r.voltage,
                current=r.current,
                active_power=r.active_power,
                energy=r.energy,
                frequency=r.frequency,
                power_factor=r.power_factor,
            )
            for r in response.readings
        ]
    except grpc.RpcError as exc:
        raise HTTPException(
            status_code=502, detail=f"gRPC call failed: {exc.details()}"
        ) from exc


@router.post("")
async def report_reading(
    payload: ReadingPayload,
    stub: TelemetryStubDep,
) -> AckResponse:
    """Proxy HTTP POST to gRPC ReportReading (unary)."""
    request = pzem_004t_pb2.ReadingReport(
        device_id=payload.device_id,
        device_type=payload.device_type,
        timestamp_unix_ms=payload.timestamp_unix_ms or 0,
        voltage=payload.voltage,
        current=payload.current,
        active_power=payload.active_power,
        energy=payload.energy,
        frequency=payload.frequency,
        power_factor=payload.power_factor,
    )
    try:
        ack = await stub.ReportReading(request, timeout=5.0)
        return AckResponse(
            success=ack.success,
            message=ack.message,
            received_at_unix_ms=ack.received_at_unix_ms,
        )
    except grpc.RpcError as exc:
        raise HTTPException(
            status_code=502, detail=f"gRPC call failed: {exc.details()}"
        ) from exc


@router.post("/batch")
async def report_batch(
    readings: list[ReadingPayload],
    stub: TelemetryStubDep,
) -> BatchSummaryResponse:
    """Proxy HTTP POST list to gRPC ReportReadings (client-streaming)."""

    async def _generator() -> AsyncGenerator[pzem_004t_pb2.ReadingReport]:
        for r in readings:
            yield pzem_004t_pb2.ReadingReport(
                device_id=r.device_id,
                device_type=r.device_type,
                timestamp_unix_ms=r.timestamp_unix_ms or 0,
                voltage=r.voltage,
                current=r.current,
                active_power=r.active_power,
                energy=r.energy,
                frequency=r.frequency,
                power_factor=r.power_factor,
            )

    try:
        summary = await stub.ReportReadings(_generator(), timeout=10.0)
        return BatchSummaryResponse(
            received=summary.received,
            rejected=summary.rejected,
            avg_active_power=summary.avg_active_power,
        )
    except grpc.RpcError as exc:
        raise HTTPException(
            status_code=502, detail=f"gRPC call failed: {exc.details()}"
        ) from exc


@router.get("/live", response_class=EventSourceResponse)
async def stream_live_telemetry(
    stub: TelemetryStubDep,
    device_id: Annotated[str, Query()] = "*",
) -> AsyncIterable[ReadingPayload]:
    """Stream live telemetry from gRPC Collector to HTTP clients via Server-Sent Events (SSE)."""
    request = pzem_004t_pb2.SubscribeRequest(device_id=device_id)
    call = stub.Subscribe(request)
    try:
        async for reading in call:
            yield ReadingPayload(
                device_id=reading.device_id,
                device_type=reading.device_type,
                timestamp_unix_ms=reading.timestamp_unix_ms,
                voltage=reading.voltage,
                current=reading.current,
                active_power=reading.active_power,
                energy=reading.energy,
                frequency=reading.frequency,
                power_factor=reading.power_factor,
            )
    except grpc.RpcError, asyncio.CancelledError:
        return
    finally:
        call.cancel()
