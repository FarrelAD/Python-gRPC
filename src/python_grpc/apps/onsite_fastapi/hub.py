"""Local Pub/Sub hub and ingestion helper for Place 1 On-Site FastAPI."""

from __future__ import annotations

import asyncio
import logging
import time
from collections import defaultdict
from collections.abc import AsyncGenerator

from python_grpc.apps.onsite_fastapi.grpc_forwarder import GrpcOutboundForwarder
from python_grpc.core.storage import TelemetryRepository
from python_grpc.proto import pzem_004t_pb2

logger = logging.getLogger("onsite_fastapi")


class LocalPubSubHub:
    """Lightweight in-memory Pub/Sub hub for Place 1 local LAN SSE monitoring."""

    def __init__(self) -> None:
        self._subscribers: dict[
            str, set[asyncio.Queue[pzem_004t_pb2.ReadingReport]]
        ] = defaultdict(set)

    def broadcast(self, report: pzem_004t_pb2.ReadingReport) -> None:
        targets = self._subscribers.get(
            report.device_id, set()
        ) | self._subscribers.get("*", set())
        for q in targets:
            try:
                q.put_nowait(report)
            except asyncio.QueueFull:
                logger.warning(
                    "Local SSE subscriber queue full for %s", report.device_id
                )

    async def subscribe(
        self, device_id: str = "*"
    ) -> AsyncGenerator[pzem_004t_pb2.ReadingReport]:
        target = device_id or "*"
        q: asyncio.Queue[pzem_004t_pb2.ReadingReport] = asyncio.Queue(maxsize=100)
        self._subscribers[target].add(q)
        try:
            while True:
                yield await q.get()
        except asyncio.CancelledError:
            return
        finally:
            self._subscribers[target].discard(q)
            if not self._subscribers[target]:
                self._subscribers.pop(target, None)


async def ingest_reading(
    repo: TelemetryRepository,
    forwarder: GrpcOutboundForwarder | None,
    hub: LocalPubSubHub,
    report: pzem_004t_pb2.ReadingReport,
) -> pzem_004t_pb2.Ack:
    """Persist reading locally, broadcast to LAN SSE clients, and enqueue outbound gRPC push."""
    stored_id = await repo.save_reading(report)
    hub.broadcast(report)
    if forwarder is not None:
        forwarder.enqueue(report, reading_id=stored_id)
    return pzem_004t_pb2.Ack(
        success=True,
        message=f"stored reading #{stored_id} from {report.device_id}",
        received_at_unix_ms=int(time.time() * 1000),
    )
