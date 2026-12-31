"""Shared in-process async Pub/Sub fan-out hub for live telemetry streams."""

from __future__ import annotations

import asyncio
import logging
from collections import defaultdict
from collections.abc import AsyncIterator

from oyivolt_mbem.proto import pzem_004t_pb2

logger = logging.getLogger(__name__)


class TelemetryPubSubHub:
    """Bounded in-process Pub/Sub hub routing live ReadingReports by device_id."""

    def __init__(self, *, max_queue_size: int = 100) -> None:
        self._max_queue_size = max_queue_size
        self.subscribers: dict[str, set[asyncio.Queue[pzem_004t_pb2.ReadingReport]]] = (
            defaultdict(set)
        )

    def publish(self, report: pzem_004t_pb2.ReadingReport) -> None:
        """Broadcast a live reading to device-specific and wildcard ('*') subscribers."""
        targets = self.subscribers.get(report.device_id, set()) | self.subscribers.get(
            "*", set()
        )
        for q in targets:
            try:
                q.put_nowait(report)
            except asyncio.QueueFull:
                logger.warning(
                    "Subscriber queue full, dropping reading for %s", report.device_id
                )

    async def subscribe(
        self, device_id: str = "*"
    ) -> AsyncIterator[pzem_004t_pb2.ReadingReport]:
        """Yield live readings for `device_id` (or '*' for all) until cancelled."""
        target = device_id or "*"
        q: asyncio.Queue[pzem_004t_pb2.ReadingReport] = asyncio.Queue(
            maxsize=self._max_queue_size
        )
        self.subscribers[target].add(q)
        logger.info("Subscribe: client registered for device=%s", target)
        try:
            while True:
                yield await q.get()
        except asyncio.CancelledError:
            logger.info("Subscribe: client disconnected for device=%s", target)
        finally:
            self.subscribers[target].discard(q)
            if not self.subscribers[target]:
                self.subscribers.pop(target, None)
