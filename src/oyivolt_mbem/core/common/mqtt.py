"""Resilient async MQTT consumer using aiomqtt, tenacity, and TaskGroup concurrency."""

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
    """Native-asyncio MQTT subscriber with tenacity reconnects and bounded concurrency."""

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
        self.queue_size = queue_size
        self.worker_concurrency = worker_concurrency
        self.retry_base_s = retry_base_s
        self.retry_max_s = retry_max_s
        self.username = username
        self.password = password
        self.tls_enabled = tls_enabled
        self.ca_cert_path = ca_cert_path
        self.tls_insecure = tls_insecure

        self.is_connected: bool = False
        self._stop_event = asyncio.Event()
        self._reader_task: asyncio.Task[None] | None = None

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
            max_queued_incoming_messages=self.queue_size,
            tls_params=tls_params,
            tls_insecure=self.tls_insecure if self.tls_enabled else None,
        )

    @staticmethod
    def _parse_payload(payload: object) -> pzem_004t_pb2.ReadingReport | None:
        if not isinstance(payload, (bytes, bytearray, str)):
            logger.warning(
                "Unsupported MQTT payload type %s; skipping.", type(payload).__name__
            )
            return None

        try:
            return MQTTReadingPayload.model_validate_json(payload).to_proto()
        except (ValidationError, ValueError) as err:
            logger.warning("Failed to parse MQTT message payload: %s", err)
            return None

    async def _dispatch_reading(
        self, reading: pzem_004t_pb2.ReadingReport
    ) -> pzem_004t_pb2.Ack:
        result = self.on_reading(reading)
        if asyncio.iscoroutine(result):
            return await result
        return result  # type: ignore[return-value]

    async def _handle_message(
        self, message: aiomqtt.Message, sem: asyncio.Semaphore
    ) -> None:
        try:
            reading = self._parse_payload(message.payload)
            if reading is None:
                return
            ack = await self._dispatch_reading(reading)
            logger.debug("MQTT reading ingested: %s", ack.message)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Failed to ingest MQTT message on %s", message.topic)
        finally:
            sem.release()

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
                            sem = asyncio.Semaphore(self.worker_concurrency)
                            async with asyncio.TaskGroup() as tg:
                                async for message in client.messages:
                                    if self._stop_event.is_set():
                                        break
                                    await sem.acquire()
                                    tg.create_task(self._handle_message(message, sem))
                    finally:
                        self._set_connected(False)
        except asyncio.CancelledError:
            logger.info("MQTT consumer loop cancelled.")
        finally:
            self._set_connected(False)

    async def start(self) -> None:
        """Start the async MQTT reader task."""
        if self._reader_task is not None and not self._reader_task.done():
            return
        logger.info(
            "Starting async MQTT consumer: %s:%d (topic=%r, qos=%d, concurrency=%d)",
            self.broker_host,
            self.broker_port,
            self.topic,
            self.qos,
            self.worker_concurrency,
        )
        self._stop_event.clear()
        self._reader_task = asyncio.create_task(
            self._consume_loop(), name="mqtt-reader"
        )

    async def stop(self) -> None:
        """Stop the MQTT reader and wait for in-flight message tasks to finish."""
        logger.info("Stopping async MQTT consumer...")
        self._stop_event.set()
        if self._reader_task is not None:
            self._reader_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._reader_task
            self._reader_task = None
        self._set_connected(False)
        logger.info("Async MQTT consumer stopped.")
