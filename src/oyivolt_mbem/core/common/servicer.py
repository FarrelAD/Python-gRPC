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
import contextlib
import json
import logging
import time
import uuid
from collections import defaultdict
from collections.abc import AsyncIterator
from typing import override

import grpc

from oyivolt_mbem.core.common.pubsub import TelemetryPubSubHub
from oyivolt_mbem.core.common.schemas import (
    DEFAULT_BUILDING_ID,
    BuildingCommandResponse,
)
from oyivolt_mbem.core.storage import (
    InMemoryTelemetryRepository,
    TelemetryRepository,
)
from oyivolt_mbem.proto import pzem_004t_pb2, pzem_004t_pb2_grpc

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
        self._active_building_streams: dict[str, int] = defaultdict(int)
        self._command_queues: dict[
            str, asyncio.Queue[pzem_004t_pb2.BuildingCommand]
        ] = {}
        self._command_history: dict[str, BuildingCommandResponse] = {}

    def is_building_streaming(self, building_id: str) -> bool:
        """Return True if the building currently has an active gRPC stream."""
        return (
            self._active_building_streams.get(building_id, 0) > 0
            or building_id in self._command_queues
        )

    def active_building_ids(self) -> set[str]:
        """Return the set of building IDs with active gRPC streams."""
        active = {b for b, cnt in self._active_building_streams.items() if cnt > 0}
        active.update(self._command_queues.keys())
        return active

    async def dispatch_command(
        self,
        building_id: str,
        command_type: str,
        payload: dict[str, object] | None = None,
    ) -> BuildingCommandResponse:
        """Dispatch a downlink command to a connected building over BuildingControl."""
        cmd_id = str(uuid.uuid4())
        issued_ms = int(time.time() * 1000)
        payload_dict = payload or {}
        queue = self._command_queues.get(building_id)
        if queue is None:
            resp = BuildingCommandResponse(
                command_id=cmd_id,
                building_id=building_id,
                command_type=command_type,
                payload=payload_dict,
                issued_at_unix_ms=issued_ms,
                status="building_offline",
            )
            self._command_history[cmd_id] = resp
            return resp

        cmd = pzem_004t_pb2.BuildingCommand(
            command_id=cmd_id,
            building_id=building_id,
            command_type=command_type,
            payload_json=json.dumps(payload_dict),
            issued_at_unix_ms=issued_ms,
        )
        await queue.put(cmd)
        resp = BuildingCommandResponse(
            command_id=cmd_id,
            building_id=building_id,
            command_type=command_type,
            payload=payload_dict,
            issued_at_unix_ms=issued_ms,
            status="dispatched",
        )
        self._command_history[cmd_id] = resp
        return resp

    def get_command_status(self, command_id: str) -> BuildingCommandResponse | None:
        return self._command_history.get(command_id)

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
        self, device_id: str = "*", *, building_id: str | None = None
    ) -> AsyncIterator[pzem_004t_pb2.ReadingReport]:
        """Yield live readings for a device_id (or '*' for all) from the Pub/Sub hub."""
        async for report in self._hub.subscribe(device_id):
            if (
                building_id
                and (report.building_id or DEFAULT_BUILDING_ID) != building_id
            ):
                continue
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
        building_id = request.building_id or None
        async for report in self.subscribe(request.device_id, building_id=building_id):
            yield report

    @override
    async def StreamTelemetry(
        self,
        request_iterator: grpc.aio.AsyncIterable[pzem_004t_pb2.ReadingReport],
        context: grpc.aio.ServicerContext[
            pzem_004t_pb2.ReadingReport, pzem_004t_pb2.Ack
        ],
    ) -> AsyncIterator[pzem_004t_pb2.Ack]:
        seen_buildings: set[str] = set()
        try:
            async for report in request_iterator:
                b_id = report.building_id or DEFAULT_BUILDING_ID
                if b_id not in seen_buildings:
                    seen_buildings.add(b_id)
                    self._active_building_streams[b_id] += 1
                yield await self.ingest_reading_async(report)
        finally:
            for b_id in seen_buildings:
                self._active_building_streams[b_id] = max(
                    0, self._active_building_streams[b_id] - 1
                )
                if self._active_building_streams[b_id] == 0:
                    self._active_building_streams.pop(b_id, None)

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
        building_id = request.building_id or None
        readings = await self._repository.list_readings(
            device_id=device_id,
            limit=limit,
            building_id=building_id,
        )
        return pzem_004t_pb2.GetReadingsResponse(readings=readings)

    @override
    async def BuildingControl(
        self,
        request_iterator: grpc.aio.AsyncIterable[pzem_004t_pb2.CommandAck],
        context: grpc.aio.ServicerContext[
            pzem_004t_pb2.CommandAck, pzem_004t_pb2.BuildingCommand
        ],
    ) -> AsyncIterator[pzem_004t_pb2.BuildingCommand]:
        """Bidirectional downlink control stream: building registers and acks commands."""
        iterator = aiter(request_iterator)
        try:
            first_msg = await anext(iterator)
        except StopAsyncIteration:
            return

        building_id = first_msg.building_id or DEFAULT_BUILDING_ID
        cmd_queue: asyncio.Queue[pzem_004t_pb2.BuildingCommand] = asyncio.Queue(
            maxsize=100
        )
        self._command_queues[building_id] = cmd_queue
        logger.info("BuildingControl registered building=%s", building_id)

        async def _consume_acks() -> None:
            async for ack in iterator:
                if ack.command_id and ack.command_id in self._command_history:
                    existing = self._command_history[ack.command_id]
                    self._command_history[ack.command_id] = existing.model_copy(
                        update={
                            "status": "acked" if ack.accepted else "rejected",
                            "ack_message": ack.message,
                            "acked_at_unix_ms": ack.acked_at_unix_ms,
                        }
                    )

        ack_task = asyncio.create_task(_consume_acks())
        try:
            while not ack_task.done():
                get_task = asyncio.create_task(cmd_queue.get())
                done, _ = await asyncio.wait(
                    {ack_task, get_task},
                    return_when=asyncio.FIRST_COMPLETED,
                )
                if get_task in done:
                    yield get_task.result()
                else:
                    get_task.cancel()
                    with contextlib.suppress(asyncio.CancelledError):
                        await get_task
                    break
        finally:
            ack_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await ack_task
            if self._command_queues.get(building_id) is cmd_queue:
                self._command_queues.pop(building_id, None)
            logger.info("BuildingControl disconnected building=%s", building_id)
