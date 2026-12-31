"""Integration tests against a real Eclipse Mosquitto MQTT broker container."""

from __future__ import annotations

import asyncio
import time

import grpc
import pytest
from testcontainers.core.container import DockerContainer
from testcontainers.core.wait_strategies import LogMessageWaitStrategy

from oyivolt_mbem.apps.mqtt_sensor_node.app import run_sensor_node
from oyivolt_mbem.core.common.mqtt import AsyncMQTTConsumer
from oyivolt_mbem.core.common.servicer import DeviceTelemetryServicer
from oyivolt_mbem.proto import pzem_004t_pb2, pzem_004t_pb2_grpc

pytestmark = pytest.mark.integration


async def test_real_mosquitto_broker_to_grpc_streaming() -> None:
    """Verify MQTT ingestion and gRPC streaming against a real Mosquitto container."""
    with (
        DockerContainer("eclipse-mosquitto:2.0")
        .with_command("mosquitto -c /mosquitto-no-auth.conf")
        .with_exposed_ports(1883)
        .waiting_for(LogMessageWaitStrategy("mosquitto version"))
    ) as mosquitto:
        broker_host = mosquitto.get_container_host_ip()
        broker_port = mosquitto.get_exposed_port(1883)

        server = grpc.aio.server()
        servicer = DeviceTelemetryServicer()
        pzem_004t_pb2_grpc.add_DeviceTelemetryServicer_to_server(servicer, server)
        grpc_port = server.add_insecure_port("127.0.0.1:0")
        await server.start()

        channel = grpc.aio.insecure_channel(f"127.0.0.1:{grpc_port}")
        stub = pzem_004t_pb2_grpc.DeviceTelemetryStub(channel)

        status_events: list[bool] = []
        mqtt_consumer = AsyncMQTTConsumer(
            on_reading=servicer.ingest_reading_async,
            broker_host=broker_host,
            broker_port=broker_port,
            on_status_change=status_events.append,
            loop=asyncio.get_running_loop(),
        )

        try:
            mqtt_consumer.start()
            deadline = time.monotonic() + 10.0
            while not mqtt_consumer.is_connected and time.monotonic() < deadline:
                await asyncio.sleep(0.1)
            assert mqtt_consumer.is_connected is True
            assert True in status_events

            received: list[pzem_004t_pb2.ReadingReport] = []

            async def _subscribe() -> None:
                call = stub.Subscribe(pzem_004t_pb2.SubscribeRequest(device_id="*"))
                async for reading in call:
                    received.append(reading)
                    if len(received) == 2:
                        call.cancel()
                        break

            sub_task = asyncio.create_task(_subscribe())
            await asyncio.sleep(0.2)

            await asyncio.to_thread(
                run_sensor_node,
                broker_host=broker_host,
                broker_port=broker_port,
                device_id="TC-PZEM-01",
                interval_s=0.1,
                count=2,
            )

            await asyncio.wait_for(sub_task, timeout=10.0)
            assert len(received) == 2
            assert all(r.device_id == "TC-PZEM-01" for r in received)
        finally:
            mqtt_consumer.stop()
            assert mqtt_consumer.is_connected is False
            await channel.close()
            await server.stop(grace=0)
