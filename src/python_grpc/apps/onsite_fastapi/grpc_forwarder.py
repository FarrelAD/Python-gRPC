"""Outbound gRPC forwarder using tenacity retries and PostgreSQL outbox recovery."""

from __future__ import annotations

import asyncio
import contextlib
import logging
from pathlib import Path

import grpc
from tenacity import (
    AsyncRetrying,
    RetryCallState,
    retry_if_exception_type,
    wait_random_exponential,
)

from python_grpc.core.common.config import DEFAULT_GRPC_CHANNEL_OPTIONS
from python_grpc.core.common.interceptors import (
    AuthClientInterceptor,
    RequestIdClientInterceptor,
)
from python_grpc.core.storage import TelemetryRepository
from python_grpc.proto import pzem_004t_pb2, pzem_004t_pb2_grpc

logger = logging.getLogger("onsite_grpc_forwarder")


class GrpcOutboundForwarder:
    """Non-blocking background worker pushing Place 1 readings outbound over gRPC.

    Uses `tenacity.AsyncRetrying` (exponential backoff + jitter) for transient WAN
    failures and a `TelemetryRepository` outbox (`list_unsynced` / `mark_synced`)
    so unsent readings survive container restarts.
    """

    def __init__(
        self,
        target: str,
        *,
        repository: TelemetryRepository | None = None,
        tls_enabled: bool = False,
        ca_cert_path: str | None = None,
        auth_token: str | None = None,
        queue_size: int = 1000,
        retry_base_s: float = 1.0,
        retry_max_s: float = 30.0,
    ) -> None:
        self.target = target
        self._repository = repository
        self.tls_enabled = tls_enabled
        self.ca_cert_path = ca_cert_path
        self.auth_token = auth_token
        self._queue: asyncio.Queue[tuple[int | None, pzem_004t_pb2.ReadingReport]] = (
            asyncio.Queue(maxsize=queue_size)
        )
        self._retry_base_s = retry_base_s
        self._retry_max_s = retry_max_s
        self._channel: grpc.aio.Channel | None = None
        self._stub: pzem_004t_pb2_grpc.DeviceTelemetryStub | None = None
        self._worker_task: asyncio.Task[None] | None = None
        self.is_connected: bool = False
        self.forwarded_count: int = 0

    def enqueue(
        self,
        report: pzem_004t_pb2.ReadingReport,
        reading_id: int | None = None,
    ) -> None:
        """Enqueue a reading without blocking local MQTT/PostgreSQL ingestion."""
        if self._queue.full():
            with contextlib.suppress(asyncio.QueueEmpty):
                self._queue.get_nowait()
                logger.warning(
                    "Outbound gRPC queue full (%d); dropped oldest reading (still in DB outbox).",
                    self._queue.maxsize,
                )
        self._queue.put_nowait((reading_id, report))

    def _create_channel(self) -> grpc.aio.Channel:
        interceptors: list[grpc.aio.ClientInterceptor] = [
            RequestIdClientInterceptor(client_version="onsite-1.0")
        ]
        if self.auth_token:
            interceptors.append(AuthClientInterceptor(self.auth_token))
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
        """Open the gRPC channel, replay any unsynced outbox rows, and start worker."""
        self._channel = self._create_channel()
        self._stub = pzem_004t_pb2_grpc.DeviceTelemetryStub(self._channel)
        if self._repository is not None:
            pending = await self._repository.list_unsynced(limit=self._queue.maxsize)
            for row_id, report in pending:
                self.enqueue(report, reading_id=row_id)
            if pending:
                logger.info(
                    "Re-queued %d unsynced outbox reading(s) on startup.", len(pending)
                )
        self._worker_task = asyncio.create_task(
            self._run_worker(), name="grpc-outbound-forwarder"
        )
        logger.info(
            "Started gRPC outbound forwarder -> %s (tls=%s)",
            self.target,
            self.tls_enabled,
        )

    async def stop(self) -> None:
        """Cancel the background worker and close the gRPC channel."""
        if self._worker_task is not None:
            self._worker_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._worker_task
            self._worker_task = None
        if self._channel is not None:
            await self._channel.close()
            self._channel = None
        self._stub = None
        self.is_connected = False
        logger.info("Stopped gRPC outbound forwarder.")

    def _before_retry_sleep(self, retry_state: RetryCallState) -> None:
        self.is_connected = False
        exc = retry_state.outcome.exception() if retry_state.outcome else None
        sleep_s = retry_state.next_action.sleep if retry_state.next_action else 0.0
        logger.warning(
            "Outbound gRPC push to %s failed (attempt %d, err=%s). Retrying in %.2fs...",
            self.target,
            retry_state.attempt_number,
            exc,
            sleep_s,
        )

    async def _send_with_retry(
        self,
        reading_id: int | None,
        report: pzem_004t_pb2.ReadingReport,
    ) -> None:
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
                ack = await self._stub.ReportReading(report, timeout=5.0)
                self.is_connected = True
                if ack.success:
                    self.forwarded_count += 1
                    if self._repository is not None and reading_id is not None:
                        await self._repository.mark_synced(reading_id)
                else:
                    logger.warning(
                        "Place 2 rejected reading from %s: %s",
                        report.device_id,
                        ack.message,
                    )

    async def _run_worker(self) -> None:
        while True:
            reading_id, report = await self._queue.get()
            try:
                await self._send_with_retry(reading_id, report)
            finally:
                self._queue.task_done()
