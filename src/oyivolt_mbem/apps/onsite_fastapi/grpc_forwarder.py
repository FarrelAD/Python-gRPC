"""Outbound gRPC forwarder with streaming, outbox catch-up, and downlink control."""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import time
from collections import deque
from collections.abc import AsyncIterator, Awaitable, Callable
from pathlib import Path

import grpc
from tenacity import (
    AsyncRetrying,
    RetryCallState,
    retry_if_exception_type,
    wait_random_exponential,
)

from oyivolt_mbem.core.common.config import DEFAULT_GRPC_CHANNEL_OPTIONS
from oyivolt_mbem.core.common.interceptors import (
    AUTH_HEADER,
    BUILDING_ID_HEADER,
    AuthClientInterceptor,
    RequestIdClientInterceptor,
)
from oyivolt_mbem.core.storage import TelemetryRepository
from oyivolt_mbem.proto import pzem_004t_pb2, pzem_004t_pb2_grpc

logger = logging.getLogger("onsite_grpc_forwarder")


class GrpcOutboundForwarder:
    """Non-blocking background worker pushing Place 1 readings outbound over gRPC.

    Uses:
      - `ReportReadings` (client-streaming) to drain the PostgreSQL outbox in batches.
      - `StreamTelemetry` (bidi-streaming) for persistent low-overhead live telemetry.
      - `BuildingControl` (bidi-streaming) to receive and ack downlink commands.
      - `tenacity.AsyncRetrying` (exponential backoff + jitter) for WAN resilience.
    """

    def __init__(
        self,
        target: str,
        *,
        building_id: str = "BLDG-01",
        repository: TelemetryRepository | None = None,
        tls_enabled: bool = False,
        ca_cert_path: str | None = None,
        auth_token: str | None = None,
        queue_size: int = 1000,
        outbox_batch_size: int = 100,
        retry_base_s: float = 1.0,
        retry_max_s: float = 30.0,
        on_command: Callable[
            [pzem_004t_pb2.BuildingCommand], Awaitable[tuple[bool, str]]
        ]
        | None = None,
    ) -> None:
        self.target = target
        self.building_id = building_id
        self._repository = repository
        self.tls_enabled = tls_enabled
        self.ca_cert_path = ca_cert_path
        self.auth_token = auth_token
        self._queue: asyncio.Queue[tuple[int | None, pzem_004t_pb2.ReadingReport]] = (
            asyncio.Queue(maxsize=queue_size)
        )
        self._outbox_batch_size = outbox_batch_size
        self._retry_base_s = retry_base_s
        self._retry_max_s = retry_max_s
        self._on_command = on_command
        self._channel: grpc.aio.Channel | None = None
        self._stub: pzem_004t_pb2_grpc.DeviceTelemetryStub | None = None
        self._worker_task: asyncio.Task[None] | None = None
        self._control_task: asyncio.Task[None] | None = None
        self._stop_event: asyncio.Event = asyncio.Event()
        self._outbox_lock: asyncio.Lock = asyncio.Lock()
        self._active_calls: set[grpc.aio.StreamStreamCall[object, object]] = set()
        self._flushed_ids: dict[int, None] = {}
        self._max_flushed_ids: int = max(queue_size * 2, 2000)
        self.is_connected: bool = False
        self.is_control_connected: bool = False
        self.forwarded_count: int = 0
        self.sample_interval_s: float | None = None
        self.received_commands: list[dict[str, object]] = []
        self._max_received_commands: int = 200

    def enqueue(
        self,
        report: pzem_004t_pb2.ReadingReport,
        reading_id: int | None = None,
    ) -> None:
        """Enqueue a reading without blocking local MQTT/PostgreSQL ingestion."""
        if not report.building_id:
            report.building_id = self.building_id
        if self._queue.full():
            with contextlib.suppress(asyncio.QueueEmpty):
                self._queue.get_nowait()
                logger.warning(
                    "Outbound gRPC queue full (%d); dropped oldest reading (still in DB outbox).",
                    self._queue.maxsize,
                )
        self._queue.put_nowait((reading_id, report))

    def _call_metadata(self) -> tuple[tuple[str, str], ...]:
        items: list[tuple[str, str]] = [(BUILDING_ID_HEADER, self.building_id)]
        if self.auth_token:
            items.append((AUTH_HEADER, f"Bearer {self.auth_token}"))
        return tuple(items)

    def _create_channel(self) -> grpc.aio.Channel:
        interceptors: list[grpc.aio.ClientInterceptor] = [
            RequestIdClientInterceptor(client_version="onsite-2.0")
        ]
        if self.auth_token:
            interceptors.append(
                AuthClientInterceptor(self.auth_token, building_id=self.building_id)
            )
        if self.tls_enabled:
            root_certs = (
                Path(self.ca_cert_path).read_bytes() if self.ca_cert_path else None
            )
            credentials = grpc.ssl_channel_credentials(root_certificates=root_certs)
            return grpc.aio.secure_channel(
                self.target,
                credentials,
                options=DEFAULT_GRPC_CHANNEL_OPTIONS,
                interceptors=interceptors,
            )
        return grpc.aio.insecure_channel(
            self.target,
            options=DEFAULT_GRPC_CHANNEL_OPTIONS,
            interceptors=interceptors,
        )

    async def start(self) -> None:
        """Open the gRPC channel and start telemetry + downlink control workers."""
        self._stop_event.clear()
        self._channel = self._create_channel()
        self._stub = pzem_004t_pb2_grpc.DeviceTelemetryStub(self._channel)
        self._worker_task = asyncio.create_task(
            self._run_worker(), name="grpc-outbound-forwarder"
        )
        self._control_task = asyncio.create_task(
            self._run_control_worker(), name="grpc-building-control"
        )
        logger.info(
            "Started gRPC outbound forwarder building=%s -> %s (tls=%s)",
            self.building_id,
            self.target,
            self.tls_enabled,
        )

    async def stop(self) -> None:
        """Cancel background workers and close the gRPC channel."""
        self._stop_event.set()
        for call in list(self._active_calls):
            call.cancel()
        for task in (self._worker_task, self._control_task):
            if task is not None:
                task.cancel()
        if self._channel is not None:
            await self._channel.close(grace=0.2)
            self._channel = None
        for task in (self._worker_task, self._control_task):
            if task is not None:
                with contextlib.suppress(asyncio.CancelledError, asyncio.TimeoutError):
                    await asyncio.wait_for(task, timeout=2.0)
        self._worker_task = None
        self._control_task = None
        self._stub = None
        self.is_connected = False
        self.is_control_connected = False
        logger.info("Stopped gRPC outbound forwarder.")

    def _before_retry_sleep(self, retry_state: RetryCallState) -> None:
        self.is_connected = False
        exc = retry_state.outcome.exception() if retry_state.outcome else None
        sleep_s = retry_state.next_action.sleep if retry_state.next_action else 0.0
        logger.warning(
            "Outbound gRPC stream to %s failed (attempt %d, err=%s). Retrying in %.2fs...",
            self.target,
            retry_state.attempt_number,
            exc,
            sleep_s,
        )

    def _record_flushed_id(self, row_id: int) -> None:
        self._flushed_ids[row_id] = None
        if len(self._flushed_ids) > self._max_flushed_ids:
            oldest = next(iter(self._flushed_ids))
            self._flushed_ids.pop(oldest, None)

    async def _flush_outbox_batches(self) -> int:
        """Drain unsynced outbox rows in batches via client-streaming ReportReadings."""
        if self._repository is None or self._stub is None:
            return 0
        flushed_total = 0
        async with self._outbox_lock:
            while True:
                pending = await self._repository.list_unsynced(
                    limit=self._outbox_batch_size
                )
                if not pending:
                    return flushed_total

                async def _batch_iter(
                    items: list[tuple[int, pzem_004t_pb2.ReadingReport]],
                ) -> AsyncIterator[pzem_004t_pb2.ReadingReport]:
                    for _, report in items:
                        if not report.building_id:
                            report.building_id = self.building_id
                        yield report

                summary = await self._stub.ReportReadings(
                    _batch_iter(pending),
                    timeout=15.0,
                    metadata=self._call_metadata(),
                )
                self.is_connected = True
                for row_id, _ in pending:
                    await self._repository.mark_synced(row_id)
                    self._record_flushed_id(row_id)
                self.forwarded_count += summary.received
                flushed_total += len(pending)
                logger.info(
                    "Outbox catch-up flushed %d reading(s) via ReportReadings (building=%s).",
                    len(pending),
                    self.building_id,
                )
                if len(pending) < self._outbox_batch_size:
                    return flushed_total

    async def flush_outbox_if_connected(self) -> int:
        """Safety-net catch-up: drain any stranded outbox rows while live-connected."""
        if not self.is_connected or self._stub is None or self._repository is None:
            return 0
        try:
            return await self._flush_outbox_batches()
        except grpc.RpcError as exc:
            logger.warning(
                "Scheduled outbox catch-up to %s failed: %s", self.target, exc
            )
            return 0

    async def _stream_live_telemetry(self) -> None:
        """Maintain a persistent StreamTelemetry bidi stream for live readings."""
        if self._stub is None:
            return

        pending_ids: deque[int | None] = deque()

        async def _request_iter() -> AsyncIterator[pzem_004t_pb2.ReadingReport]:
            while not self._stop_event.is_set():
                reading_id, report = await self._queue.get()
                if reading_id is not None and reading_id in self._flushed_ids:
                    self._flushed_ids.pop(reading_id, None)
                    self._queue.task_done()
                    continue
                pending_ids.append(reading_id)
                self._queue.task_done()
                yield report

        call = self._stub.StreamTelemetry(
            _request_iter(),
            metadata=self._call_metadata(),
        )
        self._active_calls.add(call)  # type: ignore[arg-type]
        try:
            async for ack in call:
                self.is_connected = True
                reading_id = pending_ids.popleft() if pending_ids else None
                if ack.success:
                    self.forwarded_count += 1
                    if self._repository is not None and reading_id is not None:
                        await self._repository.mark_synced(reading_id)
                else:
                    logger.warning(
                        "Place 2 rejected reading from %s: %s",
                        self.building_id,
                        ack.message,
                    )
        finally:
            self._active_calls.discard(call)  # type: ignore[arg-type]

    async def _run_worker(self) -> None:
        while True:
            async for attempt in AsyncRetrying(
                retry=retry_if_exception_type(grpc.RpcError),
                wait=wait_random_exponential(
                    multiplier=self._retry_base_s,
                    max=self._retry_max_s,
                ),
                before_sleep=self._before_retry_sleep,
                reraise=True,
            ):
                with attempt:
                    if self._stub is None:
                        return
                    await self._flush_outbox_batches()
                    await self._stream_live_telemetry()

    async def _handle_command(
        self, cmd: pzem_004t_pb2.BuildingCommand
    ) -> tuple[bool, str]:
        """Process a downlink BuildingCommand from Place 2."""
        payload: dict[str, object] = {}
        if cmd.payload_json:
            with contextlib.suppress(json.JSONDecodeError):
                parsed = json.loads(cmd.payload_json)
                if isinstance(parsed, dict):
                    payload = parsed

        self.received_commands.append(
            {
                "command_id": cmd.command_id,
                "command_type": cmd.command_type,
                "payload": payload,
                "issued_at_unix_ms": cmd.issued_at_unix_ms,
            }
        )
        if len(self.received_commands) > self._max_received_commands:
            del self.received_commands[: -self._max_received_commands]
        if self._on_command is not None:
            return await self._on_command(cmd)

        if cmd.command_type == "PING":
            return True, "PONG"
        if cmd.command_type == "SET_SAMPLE_INTERVAL":
            raw_val = payload.get("interval_s")
            if isinstance(raw_val, (int, float)) and raw_val > 0:
                self.sample_interval_s = float(raw_val)
                logger.info(
                    "Building %s updated sample_interval_s=%.2f",
                    self.building_id,
                    self.sample_interval_s,
                )
                return True, f"sample_interval_s set to {self.sample_interval_s}"
            return False, "invalid interval_s in payload"
        if cmd.command_type == "THRESHOLD_ALERT":
            logger.warning(
                "Received THRESHOLD_ALERT from central platform: %s", payload
            )
            return True, "alert acknowledged"

        logger.info(
            "Building %s executed command=%s payload=%s",
            self.building_id,
            cmd.command_type,
            payload,
        )
        return True, f"executed {cmd.command_type}"

    async def _run_control_worker(self) -> None:
        while True:
            async for attempt in AsyncRetrying(
                retry=retry_if_exception_type(grpc.RpcError),
                wait=wait_random_exponential(
                    multiplier=self._retry_base_s,
                    max=self._retry_max_s,
                ),
                reraise=True,
            ):
                with attempt:
                    if self._stub is None:
                        return
                    ack_queue: asyncio.Queue[pzem_004t_pb2.CommandAck] = asyncio.Queue()
                    await ack_queue.put(
                        pzem_004t_pb2.CommandAck(
                            command_id="",
                            building_id=self.building_id,
                            accepted=True,
                            message="REGISTER",
                            acked_at_unix_ms=int(time.time() * 1000),
                        )
                    )

                    async def _ack_iter(
                        q: asyncio.Queue[pzem_004t_pb2.CommandAck] = ack_queue,
                    ) -> AsyncIterator[pzem_004t_pb2.CommandAck]:
                        while not self._stop_event.is_set():
                            yield await q.get()

                    call = self._stub.BuildingControl(
                        _ack_iter(),
                        metadata=self._call_metadata(),
                    )
                    self._active_calls.add(call)  # type: ignore[arg-type]
                    self.is_control_connected = True
                    try:
                        async for cmd in call:
                            accepted, msg = await self._handle_command(cmd)
                            await ack_queue.put(
                                pzem_004t_pb2.CommandAck(
                                    command_id=cmd.command_id,
                                    building_id=self.building_id,
                                    accepted=accepted,
                                    message=msg,
                                    acked_at_unix_ms=int(time.time() * 1000),
                                )
                            )
                    finally:
                        self._active_calls.discard(call)  # type: ignore[arg-type]
                        self.is_control_connected = False
