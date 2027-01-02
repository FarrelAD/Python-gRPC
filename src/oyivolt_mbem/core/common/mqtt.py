"""Resilient async MQTT consumer using aiomqtt, tenacity, and a bounded worker pool."""

from __future__ import annotations

import asyncio
import contextlib
import logging
import ssl
from collections.abc import Awaitable, Callable

import aiomqtt
from pydantic import ValidationError
from tenacity import (
    AsyncRetrying,
    RetryCallState,
    retry_if_exception_type,
    wait_random_exponential,
)

from oyivolt_mbem.core.common.schemas import MQTTReadingPayload
from oyivolt_mbem.proto import pzem_004t_pb2

logger = logging.getLogger("mqtt_consumer")

AsyncReadingHandler = Callable[
    [pzem_004t_pb2.ReadingReport], Awaitable[pzem_004t_pb2.Ack]
]
SyncReadingHandler = Callable[[pzem_004t_pb2.ReadingReport], pzem_004t_pb2.Ack]


class AsyncMQTTConsumer:
    """Native-asyncio MQTT subscriber with tenacity reconnects and a bounded worker pool."""

    def __init__(
        self,
        on_reading: AsyncReadingHandler | SyncReadingHandler,
        broker_host: str,
        broker_port: int = 1883,
        topic: str = "devices/+/telemetry",
        on_status_change: Callable[[bool], None] | None = None,
        *,
        qos: int = 1,
        queue_size: int = 1000,
        worker_concurrency: int = 4,
        retry_base_s: float = 1.0,
        retry_max_s: float = 30.0,
        username: str | None = None,
        password: str | None = None,
        tls_enabled: bool = False,
        ca_cert_path: str | None = None,
        tls_insecure: bool = False,
    ) -> None:
        self.on_reading = on_reading
        self.broker_host = broker_host
        self.broker_port = broker_port
        self.topic = topic
        self.on_status_change = on_status_change
        self.qos = qos
        self.worker_concurrency = worker_concurrency
        self.retry_base_s = retry_base_s
        self.retry_max_s = retry_max_s
        self.username = username
        self.password = password
        self.tls_enabled = tls_enabled
        self.ca_cert_path = ca_cert_path
        self.tls_insecure = tls_insecure

        self.is_connected: bool = False
        self._queue: asyncio.Queue[pzem_004t_pb2.ReadingReport] = asyncio.Queue(
            maxsize=queue_size
        )
        self._stop_event = asyncio.Event()
        self._reader_task: asyncio.Task[None] | None = None
        self._worker_tasks: list[asyncio.Task[None]] = []

    def _set_connected(self, connected: bool) -> None:
        if self.is_connected == connected:
            return
        self.is_connected = connected
        if self.on_status_change is not None:
            self.on_status_change(connected)

    def _create_client(self) -> aiomqtt.Client:
        tls_params: aiomqtt.TLSParameters | None = None
        if self.tls_enabled:
            tls_params = aiomqtt.TLSParameters(
                ca_certs=self.ca_cert_path,
                tls_version=ssl.PROTOCOL_TLS_CLIENT,
            )

        return aiomqtt.Client(
            hostname=self.broker_host,
            port=self.broker_port,
            username=self.username or None,
            password=self.password or None,
            keepalive=60,
            tls_params=tls_params,
            tls_insecure=self.tls_insecure if self.tls_enabled else None,
        )

    @staticmethod
    def _parse_payload(
        payload: object,
    ) -> pzem_004t_pb2.ReadingReport | None:
        raw: str | bytes | bytearray
        if isinstance(payload, (bytes, bytearray, str)):
            raw = payload
        else:
            logger.warning(
                "Unsupported MQTT payload type %s; skipping.", type(payload).__name__
            )
            return None

        try:
            return MQTTReadingPayload.model_validate_json(raw).to_proto()
        except (ValidationError, ValueError) as err:
            logger.warning("Failed to parse MQTT message payload: %s", err)
            return None

    def _enqueue_reading(self, reading: pzem_004t_pb2.ReadingReport) -> None:
        """Enqueue a validated reading, dropping the oldest item if full."""
        if self._queue.full():
            with contextlib.suppress(asyncio.QueueEmpty):
                dropped = self._queue.get_nowait()
                self._queue.task_done()
                logger.warning(
                    "MQTT ingestion queue full (maxsize=%d); dropping oldest reading for %s",
                    self._queue.maxsize,
                    dropped.device_id,
                )
        self._queue.put_nowait(reading)

    async def _dispatch_reading(
        self, reading: pzem_004t_pb2.ReadingReport
    ) -> pzem_004t_pb2.Ack:
        result = self.on_reading(reading)
        if asyncio.iscoroutine(result):
            return await result
        return result  # type: ignore[return-value]

    async def _worker_loop(self, worker_id: int) -> None:
        while True:
            reading = await self._queue.get()
            try:
                ack = await self._dispatch_reading(reading)
                logger.debug(
                    "MQTT worker-%d ingested reading: %s", worker_id, ack.message
                )
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception(
                    "MQTT worker-%d failed to ingest reading for %s",
                    worker_id,
                    reading.device_id,
                )
            finally:
                self._queue.task_done()

    def _on_retry(self, retry_state: RetryCallState) -> None:
        exc = (
            retry_state.outcome.exception() if retry_state.outcome is not None else None
        )
        sleep_s = (
            retry_state.next_action.sleep
            if retry_state.next_action is not None
            else self.retry_base_s
        )
        logger.warning(
            "MQTT connection to %s:%d lost/failed (%s). Retrying in %.1fs...",
            self.broker_host,
            self.broker_port,
            exc,
            sleep_s,
        )

    async def _consume_loop(self) -> None:
        retrying = AsyncRetrying(
            wait=wait_random_exponential(
                multiplier=self.retry_base_s, max=self.retry_max_s
            ),
            retry=retry_if_exception_type((aiomqtt.MqttError, OSError)),
            before_sleep=self._on_retry,
            reraise=True,
        )
        try:
            async for attempt in retrying:
                with attempt:
                    if self._stop_event.is_set():
                        return
                    try:
                        async with self._create_client() as client:
                            logger.info(
                                "Connected to MQTT broker %s:%d. Subscribing to %s (qos=%d)...",
                                self.broker_host,
                                self.broker_port,
                                self.topic,
                                self.qos,
                            )
                            await client.subscribe(self.topic, qos=self.qos)
                            self._set_connected(True)
                            async for message in client.messages:
                                if self._stop_event.is_set():
                                    break
                                reading = self._parse_payload(message.payload)
                                if reading is not None:
                                    self._enqueue_reading(reading)
                    finally:
                        self._set_connected(False)
        except asyncio.CancelledError:
            logger.info("MQTT consumer loop cancelled.")
        finally:
            self._set_connected(False)

    async def start(self) -> None:
        """Start the async MQTT reader task and bounded ingestion worker pool."""
        if self._reader_task is not None and not self._reader_task.done():
            return
        logger.info(
            "Starting async MQTT consumer: %s:%d (topic=%r, qos=%d, workers=%d)",
            self.broker_host,
            self.broker_port,
            self.topic,
            self.qos,
            self.worker_concurrency,
        )
        self._stop_event.clear()
        self._worker_tasks = [
            asyncio.create_task(self._worker_loop(idx), name=f"mqtt-worker-{idx}")
            for idx in range(self.worker_concurrency)
        ]
        self._reader_task = asyncio.create_task(
            self._consume_loop(), name="mqtt-reader"
        )

    async def stop(self) -> None:
        """Stop the MQTT reader, drain queued readings, and shut down workers."""
        logger.info("Stopping async MQTT consumer...")
        self._stop_event.set()

        if self._reader_task is not None:
            self._reader_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._reader_task
            self._reader_task = None

        if self._worker_tasks:
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(self._queue.join(), timeout=2.0)
            for task in self._worker_tasks:
                task.cancel()
            await asyncio.gather(*self._worker_tasks, return_exceptions=True)
            self._worker_tasks.clear()

        self._set_connected(False)
        logger.info("Async MQTT consumer stopped.")
