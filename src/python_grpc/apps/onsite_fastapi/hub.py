"""Ingestion helper for Place 1 On-Site FastAPI using the shared TelemetryPubSubHub."""

from __future__ import annotations

import time

from python_grpc.apps.onsite_fastapi.grpc_forwarder import GrpcOutboundForwarder
from python_grpc.core.common.pubsub import TelemetryPubSubHub
from python_grpc.core.storage import TelemetryRepository
from python_grpc.proto import pzem_004t_pb2


async def ingest_reading(
    repo: TelemetryRepository,
    forwarder: GrpcOutboundForwarder | None,
    hub: TelemetryPubSubHub,
    report: pzem_004t_pb2.ReadingReport,
) -> pzem_004t_pb2.Ack:
    """Persist reading locally, broadcast to LAN SSE clients, and enqueue outbound gRPC push."""
    stored_id = await repo.save_reading(report)
    hub.publish(report)
    if forwarder is not None:
        forwarder.enqueue(report, reading_id=stored_id)
    return pzem_004t_pb2.Ack(
        success=True,
        message=f"stored reading #{stored_id} from {report.device_id}",
        received_at_unix_ms=int(time.time() * 1000),
    )
