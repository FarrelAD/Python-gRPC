"""Integration test for Embedded MQTT Ingestion in Collector & gRPC Streaming.

Tests the simulated ESP32 MQTT Sensor Node publishing over MQTT,
the Telemetry Collector ingesting readings via its embedded MQTT consumer,
and a gRPC client (such as the REST Gateway or monitoring station)
receiving live telemetry streamed via gRPC Subscribe().
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator, Callable
from typing import Any
from unittest.mock import patch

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
    """Verifies that MQTT messages are ingested directly into the Collector and streamed out via gRPC Subscribe."""
    servicer, stub, _target = collector_with_mqtt

    subscribers: list[tuple[str, Any]] = []

    class MockPahoClient:
        on_connect: Callable[..., None] | None
        on_message: Callable[..., None] | None

        def __init__(self, callback_api_version: mqtt.CallbackAPIVersion) -> None:
            self.callback_api_version = callback_api_version
            self.on_connect = None
            self.on_message = None
            self._is_connected = False

        def reconnect_delay_set(self, min_delay: int = 1, max_delay: int = 120) -> None:
            return None

        def connect(self, host: str, port: int, keepalive: int = 60) -> int:
            self._is_connected = True
            if self.on_connect:
                flags = mqtt.ConnectFlags(session_present=False)
                rc = mqtt.ReasonCode(mqtt.PacketTypes.CONNACK, "Success")
                self.on_connect(self, None, flags, rc, None)
            return 0

        def loop_start(self) -> int:
            return 0

        def loop_stop(self) -> int:
            return 0

        def disconnect(self) -> int:
            self._is_connected = False
            return 0

        def subscribe(self, topic: str) -> tuple[int, int]:
            subscribers.append((topic, self))
            return 0, 1

        def publish(
            self, topic: str, payload: str, qos: int = 1
        ) -> mqtt.MQTTMessageInfo:
            msg = mqtt.MQTTMessage(topic=topic.encode("utf-8"))
            msg.payload = payload.encode("utf-8")
            msg.qos = qos
            for _sub_topic, client in subscribers:
                if client.on_message:
                    client.on_message(client, None, msg)
            return mqtt.MQTTMessageInfo(0)

    with patch("paho.mqtt.client.Client", side_effect=MockPahoClient):
        # 1. Start embedded MQTT consumer in the collector
        mqtt_consumer = AsyncMQTTConsumer(
            on_reading=servicer.ingest_reading_async,
            broker_host="mock-broker",
            broker_port=1883,
        )
        mqtt_consumer.start()
        for _ in range(50):
            if mqtt_consumer.is_connected:
                break
            await asyncio.sleep(0.01)
        assert mqtt_consumer.is_connected is True

        # 2. Open gRPC live subscriber stream (simulating REST Gateway / dashboard)
        received_over_grpc: list[pzem_004t_pb2.ReadingReport] = []

        async def _grpc_subscriber() -> None:
            call = stub.Subscribe(pzem_004t_pb2.SubscribeRequest(device_id="*"))
            async for reading in call:
                received_over_grpc.append(reading)
                if len(received_over_grpc) == 2:
                    call.cancel()
                    break

        subscriber_task = asyncio.create_task(_grpc_subscriber())
        await asyncio.sleep(0.05)

        # 3. Run simulated ESP32 sensor node publishing over MQTT
        loop = asyncio.get_running_loop()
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
        mqtt_consumer.stop()

    # 4. Assert both readings were ingested by the servicer
    assert len(servicer.readings) == 2
    assert servicer.readings[0].device_id == "ESP32-EMBEDDED-01"

    # 5. Assert readings were streamed over gRPC in real time to the subscriber
    assert len(received_over_grpc) == 2
    assert received_over_grpc[0].device_id == "ESP32-EMBEDDED-01"
    assert received_over_grpc[0].voltage > 0.0
    assert received_over_grpc[1].voltage > 0.0


async def test_mqtt_consumer_retries_until_connected() -> None:
    """Verify CollectorMQTTConsumer retries background connection on transient failure."""
    servicer = DeviceTelemetryServicer()
    attempts = 0

    class FlakyMockClient:
        on_connect: Callable[..., None] | None = None
        on_disconnect: Callable[..., None] | None = None
        on_message: Callable[..., None] | None = None

        def __init__(self, callback_api_version: mqtt.CallbackAPIVersion) -> None:
            self.callback_api_version = callback_api_version

        def reconnect_delay_set(self, min_delay: int = 1, max_delay: int = 120) -> None:
            return None

        def connect(self, host: str, port: int, keepalive: int = 60) -> int:
            nonlocal attempts
            attempts += 1
            if attempts == 1:
                raise ConnectionRefusedError("broker starting")
            if self.on_connect:
                flags = mqtt.ConnectFlags(session_present=False)
                rc = mqtt.ReasonCode(mqtt.PacketTypes.CONNACK, "Success")
                self.on_connect(self, None, flags, rc, None)
            return 0

        def loop_start(self) -> int:
            return 0

        def loop_stop(self) -> int:
            return 0

        def disconnect(self) -> int:
            return 0

        def subscribe(self, topic: str) -> tuple[int, int]:
            return 0, 1

    with patch("paho.mqtt.client.Client", side_effect=FlakyMockClient):
        consumer = AsyncMQTTConsumer(
            on_reading=servicer.ingest_reading_async,
            broker_host="flaky-broker",
            retry_interval_s=0.05,
        )
        consumer.start()
        for _ in range(50):
            if consumer.is_connected:
                break
            await asyncio.sleep(0.02)
        assert attempts >= 2
        assert consumer.is_connected is True
        consumer.stop()


def test_mqtt_consumer_rejects_invalid_payload() -> None:
    """Verify malformed JSON and out-of-range Pydantic payloads are rejected safely."""
    servicer = DeviceTelemetryServicer()
    consumer = AsyncMQTTConsumer(
        on_reading=servicer.ingest_reading_async, broker_host="localhost"
    )
    client = consumer._create_client()
    assert client.on_message is not None

    bad_json = mqtt.MQTTMessage(topic=b"devices/d1/telemetry")
    bad_json.payload = b"{not-json"
    client.on_message(client, None, bad_json)

    out_of_range = mqtt.MQTTMessage(topic=b"devices/d1/telemetry")
    out_of_range.payload = b'{"device_id": "d1", "voltage": 9999.0}'
    client.on_message(client, None, out_of_range)

    blank_device_id = mqtt.MQTTMessage(topic=b"devices/d1/telemetry")
    blank_device_id.payload = b'{"device_id": "   ", "voltage": 230.0}'
    client.on_message(client, None, blank_device_id)

    assert len(servicer.readings) == 0

    padded_device_id = mqtt.MQTTMessage(topic=b"devices/d1/telemetry")
    padded_device_id.payload = b'{"device_id": "  PZEM-TRIM  ", "voltage": 230.0}'
    client.on_message(client, None, padded_device_id)

    assert len(servicer.readings) == 1
    assert servicer.readings[0].device_id == "PZEM-TRIM"
