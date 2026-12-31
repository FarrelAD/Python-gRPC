"""Shared gRPC servicer implementing the DeviceTelemetry service.

Implements all five gRPC RPCs:
  - ReportReading     : unary-unary           (single reading -> ack)
  - ReportReadings    : client-streaming      (batch upload -> summary)
  - Subscribe         : server-streaming      (live readings pushed out via async Pub/Sub)
  - StreamTelemetry   : bidi-streaming        (continuous two-way exchange)
  - GetReadings       : unary-unary           (query persisted history)
"""

# pyrefly: ignore-errors[bad-override]

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import AsyncIterator
from typing import override

import grpc

from python_grpc.core.common.pubsub import TelemetryPubSubHub
from python_grpc.core.storage import (
    InMemoryTelemetryRepository,
    TelemetryRepository,
)
from python_grpc.proto import pzem_004t_pb2, pzem_004t_pb2_grpc

logger = logging.getLogger(__name__)


def _is_valid(report: pzem_004t_pb2.ReadingReport) -> bool:
    if not report.device_id:
        return False
    if not 0.0 < report.voltage < 1000.0:
        return False
    if not 0.0 <= report.current <= 1000.0:
        return False
    if report.active_power < 0.0:
        return False
    if not 45.0 <= report.frequency <= 65.0:
        return False
    if not 0.0 <= report.power_factor <= 1.0:
        return False
    return True


def _ack(success: bool, message: str) -> pzem_004t_pb2.Ack:
    return pzem_004t_pb2.Ack(
        success=success,
        message=message,
        received_at_unix_ms=int(time.time() * 1000),
    )


class DeviceTelemetryServicer(pzem_004t_pb2_grpc.DeviceTelemetryServicer):
    """gRPC DeviceTelemetry servicer with Pub/Sub hub and repository persistence."""

    def __init__(self, repository: TelemetryRepository | None = None) -> None:
        self._repository: TelemetryRepository = (
            repository if repository is not None else InMemoryTelemetryRepository()
        )
        self._hub = TelemetryPubSubHub()

    @property
    def _subscribers(
        self,
    ) -> dict[str, set[asyncio.Queue[pzem_004t_pb2.ReadingReport]]]:
        return self._hub.subscribers

    @property
    def readings(self) -> list[pzem_004t_pb2.ReadingReport]:
        if isinstance(self._repository, InMemoryTelemetryRepository):
            return self._repository.readings
        return []

    def _broadcast(self, report: pzem_004t_pb2.ReadingReport) -> None:
        """Distribute a live reading to all active subscribers for the device or wildcard."""
        self._hub.publish(report)

    def ingest_reading(self, report: pzem_004t_pb2.ReadingReport) -> pzem_004t_pb2.Ack:
        """Ingest a reading synchronously (for in-memory/unit test callers) and broadcast."""
        if not _is_valid(report):
            logger.warning(
                "Rejected invalid internal reading from %s", report.device_id
            )
            return _ack(False, f"rejected invalid reading from {report.device_id}")
        if isinstance(self._repository, InMemoryTelemetryRepository):
            self._repository.readings.append(report)
            count = len(self._repository.readings)
        else:
            count = 0
        self._broadcast(report)
        logger.info(
            "Ingested reading device=%s v=%.1fV i=%.2fA p=%.1fW",
            report.device_id,
            report.voltage,
            report.current,
            report.active_power,
        )
        return _ack(True, f"stored reading #{count} from {report.device_id}")

    async def ingest_reading_async(
        self, report: pzem_004t_pb2.ReadingReport
    ) -> pzem_004t_pb2.Ack:
        """Ingest a reading asynchronously (persisting to repository) and broadcast."""
        if not _is_valid(report):
            logger.warning(
                "Rejected invalid internal reading from %s", report.device_id
            )
            return _ack(False, f"rejected invalid reading from {report.device_id}")
        stored_id = await self._repository.save_reading(report)
        self._broadcast(report)
        logger.info(
            "Ingested reading device=%s v=%.1fV i=%.2fA p=%.1fW",
            report.device_id,
            report.voltage,
            report.current,
            report.active_power,
        )
        return _ack(True, f"stored reading #{stored_id} from {report.device_id}")

    async def subscribe(
        self, device_id: str = "*"
    ) -> AsyncIterator[pzem_004t_pb2.ReadingReport]:
        """Yield live readings for a device_id (or '*' for all) from the Pub/Sub hub."""
        async for report in self._hub.subscribe(device_id):
            yield report

    @override
    async def ReportReading(
        self,
        request: pzem_004t_pb2.ReadingReport,
        context: grpc.aio.ServicerContext[
            pzem_004t_pb2.ReadingReport, pzem_004t_pb2.Ack
        ],
    ) -> pzem_004t_pb2.Ack:
        return await self.ingest_reading_async(request)

    @override
    async def ReportReadings(
        self,
        request_iterator: grpc.aio.AsyncIterable[pzem_004t_pb2.ReadingReport],
        context: grpc.aio.ServicerContext[
            pzem_004t_pb2.ReadingReport, pzem_004t_pb2.BatchSummary
        ],
    ) -> pzem_004t_pb2.BatchSummary:
        valid_reports: list[pzem_004t_pb2.ReadingReport] = []
        rejected = 0
        total_power = 0.0
        async for report in request_iterator:
            if _is_valid(report):
                valid_reports.append(report)
                total_power += report.active_power
            else:
                rejected += 1

        if valid_reports:
            await self._repository.save_readings(valid_reports)
            for report in valid_reports:
                self._broadcast(report)

        received = len(valid_reports)
        summary = pzem_004t_pb2.BatchSummary(
            received=received,
            rejected=rejected,
            avg_active_power=round(total_power / received, 3) if received else 0.0,
        )
        logger.info(
            "ReportReadings received=%d rejected=%d avg_power=%.1fW",
            received,
            rejected,
            summary.avg_active_power,
        )
        return summary

    @override
    async def Subscribe(
        self,
        request: pzem_004t_pb2.SubscribeRequest,
        context: grpc.aio.ServicerContext[
            pzem_004t_pb2.SubscribeRequest, pzem_004t_pb2.ReadingReport
        ],
    ) -> AsyncIterator[pzem_004t_pb2.ReadingReport]:
        async for report in self.subscribe(request.device_id):
            yield report

    @override
    async def StreamTelemetry(
        self,
        request_iterator: grpc.aio.AsyncIterable[pzem_004t_pb2.ReadingReport],
        context: grpc.aio.ServicerContext[
            pzem_004t_pb2.ReadingReport, pzem_004t_pb2.Ack
        ],
    ) -> AsyncIterator[pzem_004t_pb2.Ack]:
        async for report in request_iterator:
            yield await self.ingest_reading_async(report)

    @override
    async def GetReadings(
        self,
        request: pzem_004t_pb2.GetReadingsRequest,
        context: grpc.aio.ServicerContext[
            pzem_004t_pb2.GetReadingsRequest, pzem_004t_pb2.GetReadingsResponse
        ],
    ) -> pzem_004t_pb2.GetReadingsResponse:
        limit = request.limit if request.limit > 0 else 50
        device_id = request.device_id or None
        readings = await self._repository.list_readings(
            device_id=device_id, limit=limit
        )
        return pzem_004t_pb2.GetReadingsResponse(readings=readings)
