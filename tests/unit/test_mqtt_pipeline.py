"""Unit & pipeline tests for AsyncMQTTConsumer + gRPC streaming."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator, AsyncIterator, Callable
from typing import Any
from unittest.mock import patch

import aiomqtt
import grpc
import paho.mqtt.client as mqtt
import pytest

from oyivolt_mbem.apps.mqtt_sensor_node.app import run_sensor_node
from oyivolt_mbem.core.common.mqtt import AsyncMQTTConsumer
from oyivolt_mbem.core.common.servicer import DeviceTelemetryServicer
from oyivolt_mbem.proto import pzem_004t_pb2, pzem_004t_pb2_grpc


@pytest.fixture
async def collector_with_mqtt() -> AsyncGenerator[
    tuple[DeviceTelemetryServicer, pzem_004t_pb2_grpc.DeviceTelemetryStub, str]
]:
    server = grpc.aio.server()
    servicer = DeviceTelemetryServicer()
    pzem_004t_pb2_grpc.add_DeviceTelemetryServicer_to_server(servicer, server)
    port = server.add_insecure_port("127.0.0.1:0")
    await server.start()

    channel = grpc.aio.insecure_channel(f"127.0.0.1:{port}")
    stub = pzem_004t_pb2_grpc.DeviceTelemetryStub(channel)
    try:
        yield servicer, stub, f"127.0.0.1:{port}"
    finally:
        await channel.close()
        await server.stop(grace=0)


async def test_embedded_mqtt_collector_to_grpc_streaming(
    collector_with_mqtt: tuple[
        DeviceTelemetryServicer, pzem_004t_pb2_grpc.DeviceTelemetryStub, str
    ],
) -> None:
    """Verifies MQTT messages are ingested by AsyncMQTTConsumer and streamed via gRPC."""
    servicer, _stub, _target = collector_with_mqtt

    active_async_queues: list[asyncio.Queue[aiomqtt.Message]] = []
    loop = asyncio.get_running_loop()

    class MockAiomqttClient:
        def __init__(self, **kwargs: Any) -> None:
            self._queue: asyncio.Queue[aiomqtt.Message] = asyncio.Queue()

        async def __aenter__(self) -> MockAiomqttClient:
            return self

        async def __aexit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
            if self._queue in active_async_queues:
                active_async_queues.remove(self._queue)

        async def subscribe(self, topic: str, qos: int = 0) -> None:
            active_async_queues.append(self._queue)

        @property
        def messages(self) -> AsyncIterator[aiomqtt.Message]:
            async def _gen() -> AsyncIterator[aiomqtt.Message]:
                while True:
                    yield await self._queue.get()

            return _gen()

    class MockPahoPublisher:
        on_connect: Callable[..., None] | None = None
        on_message: Callable[..., None] | None = None

        def __init__(self, callback_api_version: mqtt.CallbackAPIVersion) -> None:
            self.callback_api_version = callback_api_version

        def reconnect_delay_set(self, min_delay: int = 1, max_delay: int = 120) -> None:
            return None

        def connect(self, host: str, port: int, keepalive: int = 60) -> int:
            return 0

        def loop_start(self) -> int:
            return 0

        def loop_stop(self) -> int:
            return 0

        def disconnect(self) -> int:
            return 0

        def publish(
            self, topic: str, payload: str, qos: int = 1
        ) -> mqtt.MQTTMessageInfo:
            msg = aiomqtt.Message(
                topic=topic,
                payload=payload.encode("utf-8"),
                qos=qos,
                retain=False,
                mid=1,
                properties=None,
            )
            for q in active_async_queues:
                loop.call_soon_threadsafe(q.put_nowait, msg)
            return mqtt.MQTTMessageInfo(0)

    with (
        patch("aiomqtt.Client", side_effect=MockAiomqttClient),
        patch("paho.mqtt.client.Client", side_effect=MockPahoPublisher),
    ):
        mqtt_consumer = AsyncMQTTConsumer(
            on_reading=servicer.ingest_reading_async,
            broker_host="mock-broker",
            broker_port=1883,
        )
        await mqtt_consumer.start()
        for _ in range(50):
            if mqtt_consumer.is_connected:
                break
            await asyncio.sleep(0.01)
        assert mqtt_consumer.is_connected is True

        received_over_pubsub: list[pzem_004t_pb2.ReadingReport] = []

        async def _pubsub_subscriber() -> None:
            async for reading in servicer.subscribe("*"):
                received_over_pubsub.append(reading)
                if len(received_over_pubsub) == 2:
                    break

        subscriber_task = asyncio.create_task(_pubsub_subscriber())
        await asyncio.sleep(0.05)

        sensor_task = loop.run_in_executor(
            None,
            run_sensor_node,
            "mock-broker",
            1883,
            "ESP32-EMBEDDED-01",
            "devices",
            0.01,
            2,
        )

        await asyncio.gather(subscriber_task, sensor_task)
        await mqtt_consumer.stop()
        assert mqtt_consumer.is_connected is False

    assert len(servicer.readings) == 2
    assert servicer.readings[0].device_id == "ESP32-EMBEDDED-01"
    assert len(received_over_pubsub) == 2
    assert received_over_pubsub[0].device_id == "ESP32-EMBEDDED-01"
    assert received_over_pubsub[0].voltage > 0.0
    assert received_over_pubsub[1].voltage > 0.0


async def test_mqtt_consumer_retries_until_connected() -> None:
    """Verify AsyncMQTTConsumer retries with tenacity on transient MqttError."""
    servicer = DeviceTelemetryServicer()
    attempts = 0

    class FlakyAiomqttClient:
        def __init__(self, **kwargs: Any) -> None:
            self._queue: asyncio.Queue[aiomqtt.Message] = asyncio.Queue()

        async def __aenter__(self) -> FlakyAiomqttClient:
            nonlocal attempts
            attempts += 1
            if attempts == 1:
                raise aiomqtt.MqttError("broker starting")
            return self

        async def __aexit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
            return None

        async def subscribe(self, topic: str, qos: int = 0) -> None:
            return None

        @property
        def messages(self) -> AsyncIterator[aiomqtt.Message]:
            async def _gen() -> AsyncIterator[aiomqtt.Message]:
                while True:
                    yield await self._queue.get()

            return _gen()

    with patch("aiomqtt.Client", side_effect=FlakyAiomqttClient):
        consumer = AsyncMQTTConsumer(
            on_reading=servicer.ingest_reading_async,
            broker_host="flaky-broker",
            retry_base_s=0.02,
            retry_max_s=0.05,
        )
        await consumer.start()
        for _ in range(50):
            if consumer.is_connected:
                break
            await asyncio.sleep(0.02)
        assert attempts >= 2
        assert consumer.is_connected is True
        await consumer.stop()
        assert consumer.is_connected is False


async def test_mqtt_consumer_rejects_invalid_payload() -> None:
    """Verify malformed JSON and out-of-range Pydantic payloads are rejected safely."""
    servicer = DeviceTelemetryServicer()
    consumer = AsyncMQTTConsumer(
        on_reading=servicer.ingest_reading_async,
        broker_host="localhost",
    )

    assert consumer._parse_payload(b"{not-json") is None
    assert consumer._parse_payload(b'{"device_id": "d1", "voltage": 9999.0}') is None
    assert consumer._parse_payload(b'{"device_id": "   ", "voltage": 230.0}') is None

    parsed = consumer._parse_payload(
        b'{"device_id": "  PZEM-TRIM  ", "voltage": 230.0}'
    )
    assert parsed is not None
    assert parsed.device_id == "PZEM-TRIM"


def test_mqtt_consumer_drops_oldest_when_queue_full() -> None:
    """Verify bounded queue drops the oldest reading when full."""
    servicer = DeviceTelemetryServicer()
    consumer = AsyncMQTTConsumer(
        on_reading=servicer.ingest_reading_async,
        broker_host="localhost",
        queue_size=2,
    )

    consumer._enqueue_reading(pzem_004t_pb2.ReadingReport(device_id="D1"))
    consumer._enqueue_reading(pzem_004t_pb2.ReadingReport(device_id="D2"))
    consumer._enqueue_reading(pzem_004t_pb2.ReadingReport(device_id="D3"))

    remaining = [
        consumer._queue.get_nowait().device_id,
        consumer._queue.get_nowait().device_id,
    ]
    assert remaining == ["D2", "D3"]


async def test_mqtt_consumer_worker_isolates_handler_errors() -> None:
    """Verify an exception in on_reading does not kill the worker pool."""
    ingested: list[str] = []

    async def flaky_handler(
        reading: pzem_004t_pb2.ReadingReport,
    ) -> pzem_004t_pb2.Ack:
        if reading.device_id == "BAD":
            raise RuntimeError("transient db error")
        ingested.append(reading.device_id)
        return pzem_004t_pb2.Ack(success=True, message="ok", received_at_unix_ms=0)

    consumer = AsyncMQTTConsumer(
        on_reading=flaky_handler,
        broker_host="localhost",
        worker_concurrency=1,
    )
    consumer._enqueue_reading(pzem_004t_pb2.ReadingReport(device_id="BAD"))
    consumer._enqueue_reading(pzem_004t_pb2.ReadingReport(device_id="GOOD"))

    worker = asyncio.create_task(consumer._worker_loop(0))
    await asyncio.wait_for(consumer._queue.join(), timeout=2.0)
    worker.cancel()
    with pytest.raises(asyncio.CancelledError):
        await worker

    assert ingested == ["GOOD"]
