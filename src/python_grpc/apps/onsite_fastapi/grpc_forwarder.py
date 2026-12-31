"""Outbound gRPC forwarder pushing Place 1 telemetry to Place 2."""

from __future__ import annotations

import asyncio
import contextlib
import logging
from pathlib import Path

import grpc

from python_grpc.core.common.config import DEFAULT_GRPC_CHANNEL_OPTIONS
from python_grpc.core.common.interceptors import RequestIdClientInterceptor
from python_grpc.proto import pzem_004t_pb2, pzem_004t_pb2_grpc

logger = logging.getLogger("onsite_grpc_forwarder")


class GrpcOutboundForwarder:
    """Non-blocking background worker that pushes readings outbound over gRPC."""

    def __init__(
        self,
        target: str,
        *,
        tls_enabled: bool = False,
        ca_cert_path: str | None = None,
        queue_size: int = 1000,
        retry_base_s: float = 1.0,
        retry_max_s: float = 30.0,
    ) -> None:
        self.target = target
        self.tls_enabled = tls_enabled
        self.ca_cert_path = ca_cert_path
        self._queue: asyncio.Queue[pzem_004t_pb2.ReadingReport] = asyncio.Queue(
            maxsize=queue_size
        )
        self._retry_base_s = retry_base_s
        self._retry_max_s = retry_max_s
        self._channel: grpc.aio.Channel | None = None
        self._stub: pzem_004t_pb2_grpc.DeviceTelemetryStub | None = None
        self._worker_task: asyncio.Task[None] | None = None
        self.is_connected: bool = False
        self.forwarded_count: int = 0

    def enqueue(self, report: pzem_004t_pb2.ReadingReport) -> None:
        """Enqueue a reading without blocking local MQTT/PostgreSQL ingestion."""
        if self._queue.full():
            with contextlib.suppress(asyncio.QueueEmpty):
                self._queue.get_nowait()
                logger.warning(
                    "Outbound gRPC queue full (%d); dropped oldest reading.",
                    self._queue.maxsize,
                )
        self._queue.put_nowait(report)

    def _create_channel(self) -> grpc.aio.Channel:
        interceptors = [RequestIdClientInterceptor(client_version="onsite-1.0")]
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
        """Open the gRPC channel and start the background forwarding worker."""
        self._channel = self._create_channel()
        self._stub = pzem_004t_pb2_grpc.DeviceTelemetryStub(self._channel)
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

    async def _send_with_retry(self, report: pzem_004t_pb2.ReadingReport) -> None:
        delay = self._retry_base_s
        while True:
            if self._stub is None:
                return
            try:
                ack = await self._stub.ReportReading(report, timeout=5.0)
                self.is_connected = True
                if ack.success:
                    self.forwarded_count += 1
                else:
                    logger.warning(
                        "Place 2 rejected reading from %s: %s",
                        report.device_id,
                        ack.message,
                    )
                return
            except grpc.RpcError as exc:
                self.is_connected = False
                logger.warning(
                    "Outbound gRPC push to %s failed (%s). Retrying in %.1fs...",
                    self.target,
                    exc.code(),
                    delay,
                )
                await asyncio.sleep(delay)
                delay = min(delay * 2.0, self._retry_max_s)

    async def _run_worker(self) -> None:
        while True:
            report = await self._queue.get()
            try:
                await self._send_with_retry(report)
            finally:
                self._queue.task_done()
