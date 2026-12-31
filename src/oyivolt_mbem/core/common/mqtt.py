"""Resilient embedded MQTT consumer for PZEM-004T JSON telemetry."""

from __future__ import annotations

import asyncio
import logging
import ssl
import threading
from collections.abc import Awaitable, Callable

import paho.mqtt.client as mqtt
from pydantic import ValidationError

from oyivolt_mbem.core.common.schemas import MQTTReadingPayload
from oyivolt_mbem.proto import pzem_004t_pb2

logger = logging.getLogger("mqtt_consumer")

AsyncReadingHandler = Callable[
    [pzem_004t_pb2.ReadingReport], Awaitable[pzem_004t_pb2.Ack]
]
SyncReadingHandler = Callable[[pzem_004t_pb2.ReadingReport], pzem_004t_pb2.Ack]


class AsyncMQTTConsumer:
    """Manages an embedded MQTT subscriber client forwarding readings to a handler."""

    def __init__(
        self,
        on_reading: AsyncReadingHandler | SyncReadingHandler,
        broker_host: str,
        broker_port: int = 1883,
        topic: str = "devices/+/telemetry",
        on_status_change: Callable[[bool], None] | None = None,
        loop: asyncio.AbstractEventLoop | None = None,
        *,
        retry_interval_s: float = 3.0,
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
        self._loop = loop
        self.retry_interval_s = retry_interval_s
        self.username = username
        self.password = password
        self.tls_enabled = tls_enabled
        self.ca_cert_path = ca_cert_path
        self.tls_insecure = tls_insecure
        self.is_connected: bool = False
        self._client: mqtt.Client | None = None
        self._stop_event = threading.Event()
        self._connect_thread: threading.Thread | None = None

    def _set_connected(self, connected: bool) -> None:
        self.is_connected = connected
        if self.on_status_change is not None:
            self.on_status_change(connected)

    def _dispatch_reading(
        self, reading: pzem_004t_pb2.ReadingReport
    ) -> pzem_004t_pb2.Ack:
        if self._loop is not None and self._loop.is_running():
            coro_or_ack = self.on_reading(reading)
            if asyncio.iscoroutine(coro_or_ack):
                future = asyncio.run_coroutine_threadsafe(coro_or_ack, self._loop)
                return future.result(timeout=5.0)
            return coro_or_ack  # type: ignore[return-value]
        result = self.on_reading(reading)
        if asyncio.iscoroutine(result):
            return asyncio.run(result)
        return result  # type: ignore[return-value]

    def _create_client(self) -> mqtt.Client:
        client = mqtt.Client(callback_api_version=mqtt.CallbackAPIVersion.VERSION2)
        if self.username and self.password:
            client.username_pw_set(self.username, self.password)
        if self.tls_enabled:
            if self.ca_cert_path:
                client.tls_set(
                    ca_certs=self.ca_cert_path,
                    tls_version=ssl.PROTOCOL_TLS_CLIENT,
                )
            else:
                client.tls_set(tls_version=ssl.PROTOCOL_TLS_CLIENT)
            if self.tls_insecure:
                client.tls_insecure_set(True)
        client.reconnect_delay_set(min_delay=1, max_delay=30)

        def on_connect(
            client: mqtt.Client,
            userdata: object,
            flags: mqtt.ConnectFlags,
            rc: mqtt.ReasonCode,
            properties: mqtt.Properties | None = None,
        ) -> None:
            if rc.is_failure:
                logger.error("Failed to connect to MQTT broker: %s", rc)
                self._set_connected(False)
                return
            logger.info("Connected to MQTT broker. Subscribing to %s...", self.topic)
            self._set_connected(True)
            client.subscribe(self.topic)

        def on_disconnect(
            client: mqtt.Client,
            userdata: object,
            flags: mqtt.DisconnectFlags,
            rc: mqtt.ReasonCode,
            properties: mqtt.Properties | None = None,
        ) -> None:
            logger.warning("Disconnected from MQTT broker (rc=%s).", rc)
            self._set_connected(False)

        def on_message(
            client: mqtt.Client,
            userdata: object,
            message: mqtt.MQTTMessage,
        ) -> None:
            try:
                reading = MQTTReadingPayload.model_validate_json(
                    message.payload
                ).to_proto()
                ack = self._dispatch_reading(reading)
                logger.debug("MQTT reading ingested: %s", ack.message)
            except (ValidationError, ValueError) as err:
                logger.warning("Failed to parse MQTT message payload: %s", err)

        client.on_connect = on_connect
        client.on_disconnect = on_disconnect
        client.on_message = on_message
        return client

    def _connect_in_background(self) -> None:
        while not self._stop_event.is_set() and self._client is not None:
            try:
                self._client.connect(self.broker_host, self.broker_port, keepalive=60)
                self._client.loop_start()
                logger.info("Embedded MQTT consumer loop started.")
                return
            except Exception as exc:
                logger.warning(
                    "Could not connect to MQTT broker at %s:%d (%s). Retrying in %.1fs...",
                    self.broker_host,
                    self.broker_port,
                    exc,
                    self.retry_interval_s,
                )
                if self._stop_event.wait(self.retry_interval_s):
                    logger.info("MQTT retry loop interrupted by stop event.")
                    return

    def start(self) -> None:
        """Connect to the MQTT broker in a background thread with cooperative retry."""
        logger.info(
            "Starting embedded MQTT consumer: %s:%d (topic=%r)",
            self.broker_host,
            self.broker_port,
            self.topic,
        )
        self._stop_event.clear()
        self._client = self._create_client()
        self._connect_thread = threading.Thread(
            target=self._connect_in_background,
            name="mqtt-connect-loop",
            daemon=True,
        )
        self._connect_thread.start()

    def stop(self) -> None:
        """Signal retry loop to stop and cleanly disconnect MQTT client."""
        self._stop_event.set()
        if self._connect_thread is not None and self._connect_thread.is_alive():
            self._connect_thread.join(timeout=1.0)
        self._connect_thread = None

        if self._client is not None:
            logger.info("Stopping embedded MQTT consumer...")
            self._client.loop_stop()
            self._client.disconnect()
            self._client = None
            self._set_connected(False)
            logger.info("Embedded MQTT consumer stopped.")
