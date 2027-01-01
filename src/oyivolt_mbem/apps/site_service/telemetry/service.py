"""Business logic for Site telemetry ingestion, queries, aggregations, and LAN SSE."""

from __future__ import annotations

import time
from collections.abc import AsyncIterable

from oyivolt_mbem.apps.site_service.sync.grpc_forwarder import GrpcOutboundForwarder
from oyivolt_mbem.apps.site_service.telemetry.schemas import (
    AckResponse,
    ReadingPayload,
    TelemetrySummaryResponse,
)
from oyivolt_mbem.core.common.pubsub import TelemetryPubSubHub
from oyivolt_mbem.core.common.schemas import DEFAULT_BUILDING_ID
from oyivolt_mbem.core.storage import TelemetryRepository
from oyivolt_mbem.proto import pzem_004t_pb2


async def ingest_reading(
    repo: TelemetryRepository,
    forwarder: GrpcOutboundForwarder | None,
    hub: TelemetryPubSubHub,
    report: pzem_004t_pb2.ReadingReport,
    *,
    building_id: str | None = None,
) -> pzem_004t_pb2.Ack:
    """Persist reading locally, broadcast to LAN SSE clients, and enqueue outbound gRPC push."""
    if building_id and (
        not report.building_id or report.building_id == DEFAULT_BUILDING_ID
    ):
        report.building_id = building_id
    elif not report.building_id:
        report.building_id = DEFAULT_BUILDING_ID

    stored_id = await repo.save_reading(report)
    hub.publish(report)
    if forwarder is not None:
        forwarder.enqueue(report, reading_id=stored_id)
    return pzem_004t_pb2.Ack(
        success=True,
        message=f"stored reading #{stored_id} from {report.device_id}",
        received_at_unix_ms=int(time.time() * 1000),
    )


async def list_readings(
    repo: TelemetryRepository,
    *,
    device_id: str | None = None,
    start_ms: int | None = None,
    end_ms: int | None = None,
    limit: int = 50,
    offset: int = 0,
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


async def get_summary(
    repo: TelemetryRepository,
    *,
    device_id: str | None = None,
    start_ms: int | None = None,
    end_ms: int | None = None,
) -> TelemetrySummaryResponse:
    """Return aggregated local electrical stats over a time window."""
    return await repo.get_summary(
        device_id=device_id,
        start_ms=start_ms,
        end_ms=end_ms,
    )


async def stream_live_telemetry(
    hub: TelemetryPubSubHub,
    *,
    device_id: str = "*",
) -> AsyncIterable[ReadingPayload]:
    """Stream live local telemetry readings from the in-process PubSub hub."""
    async for reading in hub.subscribe(device_id):
        yield ReadingPayload.from_proto(reading)


async def report_reading(
    repo: TelemetryRepository,
    forwarder: GrpcOutboundForwarder | None,
    hub: TelemetryPubSubHub,
    payload: ReadingPayload,
    *,
    building_id: str | None = None,
) -> AckResponse:
    """Ingest a REST reading payload and return an AckResponse DTO."""
    ack = await ingest_reading(
        repo, forwarder, hub, payload.to_proto(), building_id=building_id
    )
    return AckResponse(
        success=ack.success,
        message=ack.message,
        received_at_unix_ms=ack.received_at_unix_ms,
    )
