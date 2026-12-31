"""Ingestion helper for Place 1 On-Site FastAPI using the shared TelemetryPubSubHub."""

from __future__ import annotations

import time

from oyivolt_mbem.apps.onsite_fastapi.grpc_forwarder import GrpcOutboundForwarder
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
