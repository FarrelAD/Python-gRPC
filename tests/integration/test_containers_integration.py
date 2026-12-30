"""Docker container integration tests using Testcontainers."""

from __future__ import annotations

import asyncio
import sys
import time

import grpc
import httpx
import pytest
from testcontainers.community.postgres import PostgresContainer
from testcontainers.compose import DockerCompose
from testcontainers.core.container import DockerContainer
from testcontainers.core.wait_strategies import LogMessageWaitStrategy

from python_grpc.apps.collector.mqtt_consumer import CollectorMQTTConsumer
from python_grpc.apps.collector.servicer import DeviceTelemetryServicer
from python_grpc.apps.mqtt_sensor_node.app import run_sensor_node
from python_grpc.core.storage import PostgresTelemetryRepository
from python_grpc.proto import pzem_004t_pb2, pzem_004t_pb2_grpc

pytestmark = pytest.mark.integration


def _wait_for_http_ready(base_url: str, timeout_s: float = 45.0) -> httpx.Response:
    """Poll /health/ready until the containerized gateway reports 200 OK."""
    deadline = time.monotonic() + timeout_s
    last_error: Exception | None = None
    while time.monotonic() < deadline:
        try:
            resp = httpx.get(f"{base_url}/health/ready", timeout=2.0)
            if resp.status_code == 200:
                return resp
        except httpx.HTTPError as exc:
            last_error = exc
        time.sleep(1.0)
    raise TimeoutError(
        f"Gateway at {base_url}/health/ready did not become ready within {timeout_s}s"
    ) from last_error


async def test_real_mosquitto_broker_to_grpc_streaming() -> None:
    """Verify MQTT ingestion and gRPC streaming against a real Mosquitto container."""
    with (
        DockerContainer("eclipse-mosquitto:2.0")
        .with_command("mosquitto -c /mosquitto-no-auth.conf")
        .with_exposed_ports(1883)
        .waiting_for(LogMessageWaitStrategy("mosquitto version"))
    ) as mosquitto:
        broker_host = mosquitto.get_container_host_ip()
        broker_port = int(mosquitto.get_exposed_port(1883))

        server = grpc.aio.server()
        servicer = DeviceTelemetryServicer()
        pzem_004t_pb2_grpc.add_DeviceTelemetryServicer_to_server(servicer, server)
        grpc_port = server.add_insecure_port("127.0.0.1:0")
        await server.start()

        channel = grpc.aio.insecure_channel(f"127.0.0.1:{grpc_port}")
        stub = pzem_004t_pb2_grpc.DeviceTelemetryStub(channel)

        status_events: list[bool] = []
        mqtt_consumer = CollectorMQTTConsumer(
            servicer=servicer,
            broker_host=broker_host,
            broker_port=broker_port,
            on_status_change=status_events.append,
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
            await channel.close()
            await server.stop(grace=0)


def test_compose_stack_end_to_end() -> None:
    """Boot the full compose.yaml stack and verify health and REST-to-gRPC endpoints."""
    with DockerCompose(
        ".",
        compose_file_name="compose.yaml",
        build=True,
        wait=False,
    ) as compose:
        host = compose.get_service_host("rest-gateway", 8000)
        port = compose.get_service_port("rest-gateway", 8000)
        base_url = f"http://{host}:{port}"

        ready_resp = _wait_for_http_ready(base_url, timeout_s=60.0)
        assert ready_resp.status_code == 200
        assert ready_resp.json()["status"] == "ready"
        assert ready_resp.json()["grpc_status"] == "SERVING"

        live_resp = httpx.get(f"{base_url}/health/live", timeout=5.0)
        assert live_resp.status_code == 200
        assert live_resp.json()["status"] == "ok"

        reading = {
            "device_id": "TC-REST-01",
            "device_type": "PZEM-004T",
            "voltage": 230.5,
            "current": 2.0,
            "active_power": 461.0,
            "energy": 1.0,
            "frequency": 50.0,
            "power_factor": 1.0,
        }
        post_resp = httpx.post(f"{base_url}/api/telemetry", json=reading, timeout=5.0)
        assert post_resp.status_code == 200
        assert post_resp.json()["success"] is True

        batch_resp = httpx.post(
            f"{base_url}/api/telemetry/batch",
            json=[reading, reading],
            timeout=5.0,
        )
        assert batch_resp.status_code == 200
        assert batch_resp.json()["received"] == 2
        assert batch_resp.json()["rejected"] == 0

        history_resp = httpx.get(
            f"{base_url}/api/telemetry",
            params={"device_id": "TC-REST-01", "limit": 10},
            timeout=5.0,
        )
        assert history_resp.status_code == 200
        history = history_resp.json()
        assert len(history) >= 3
        assert all(item["device_id"] == "TC-REST-01" for item in history)

        # Verify mqtt-sensor-node -> mosquitto -> collector -> postgres -> rest-gateway E2E
        deadline = time.monotonic() + 20.0
        mqtt_history: list[dict[str, object]] = []
        while time.monotonic() < deadline:
            r = httpx.get(
                f"{base_url}/api/telemetry",
                params={"device_id": "ESP32-PZEM-01", "limit": 10},
                timeout=5.0,
            )
            if r.status_code == 200 and r.json():
                mqtt_history = r.json()
                break
            time.sleep(1.0)
        assert len(mqtt_history) >= 1
        assert mqtt_history[0]["device_id"] == "ESP32-PZEM-01"


def test_postgres_18_repository_persistence() -> None:
    """Verify SQLAlchemy + psycopg persistence against a real PostgreSQL 18 container."""

    async def _run(connection_url: str) -> None:
        repo = PostgresTelemetryRepository(connection_url)
        await repo.ensure_schema()
        try:
            assert await repo.ping() is True

            r1 = pzem_004t_pb2.ReadingReport(
                device_id="PG-DEV-01",
                device_type="PZEM-004T",
                timestamp_unix_ms=1700000001000,
                voltage=230.1,
                current=1.5,
                active_power=345.15,
                energy=1.0,
                frequency=50.0,
                power_factor=1.0,
            )
            r2 = pzem_004t_pb2.ReadingReport(
                device_id="PG-DEV-02",
                device_type="PZEM-004T",
                timestamp_unix_ms=1700000002000,
                voltage=231.0,
                current=2.0,
                active_power=462.0,
                energy=1.5,
                frequency=50.0,
                power_factor=1.0,
            )
            await repo.save_reading(r1)
            await repo.save_readings([r2])

            all_rows = await repo.list_readings(limit=10)
            assert len(all_rows) == 2
            assert all_rows[0].device_id == "PG-DEV-02"

            filtered = await repo.list_readings(device_id="PG-DEV-01", limit=10)
            assert len(filtered) == 1
            assert filtered[0].voltage == pytest.approx(230.1)
        finally:
            await repo.close()

    with PostgresContainer("postgres:18-alpine") as pg:
        loop_factory = asyncio.SelectorEventLoop if sys.platform == "win32" else None
        asyncio.run(_run(pg.get_connection_url()), loop_factory=loop_factory)
