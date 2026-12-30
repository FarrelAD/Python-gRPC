"""Integration test for FastAPI REST-to-gRPC Gateway."""

from __future__ import annotations

from collections.abc import AsyncGenerator

import grpc
import httpx
import pytest
from grpc_health.v1 import health, health_pb2, health_pb2_grpc

from python_grpc.apps.collector.servicer import DeviceTelemetryServicer
from python_grpc.apps.rest_gateway.app import app
from python_grpc.apps.rest_gateway.dependencies import (
    get_health_stub,
    get_telemetry_stub,
)
from python_grpc.proto import pzem_004t_pb2_grpc


@pytest.fixture
async def gateway_client() -> AsyncGenerator[
    tuple[httpx.AsyncClient, DeviceTelemetryServicer, health.HealthServicer, int]
]:
    server = grpc.aio.server()
    servicer = DeviceTelemetryServicer()
    health_servicer = health.HealthServicer()
    pzem_004t_pb2_grpc.add_DeviceTelemetryServicer_to_server(servicer, server)
    health_pb2_grpc.add_HealthServicer_to_server(health_servicer, server)
    health_servicer.set("", health_pb2.HealthCheckResponse.SERVING)
    port = server.add_insecure_port("127.0.0.1:0")
    await server.start()

    channel = grpc.aio.insecure_channel(f"localhost:{port}")
    stub = pzem_004t_pb2_grpc.DeviceTelemetryStub(channel)
    health_stub = health_pb2_grpc.HealthStub(channel)
    app.dependency_overrides[get_telemetry_stub] = lambda: stub
    app.dependency_overrides[get_health_stub] = lambda: health_stub

    client = httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://testserver",
    )
    try:
        yield client, servicer, health_servicer, port
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_telemetry_stub, None)
        app.dependency_overrides.pop(get_health_stub, None)
        await channel.close()
        await server.stop(grace=0)


async def test_gateway_health(
    gateway_client: tuple[
        httpx.AsyncClient, DeviceTelemetryServicer, health.HealthServicer, int
    ],
) -> None:
    client, _, _, _ = gateway_client
    response = await client.get("/health/live")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert "grpc_target" in data


async def test_gateway_readiness_serving(
    gateway_client: tuple[
        httpx.AsyncClient, DeviceTelemetryServicer, health.HealthServicer, int
    ],
) -> None:
    client, _, _, _ = gateway_client
    response = await client.get("/health/ready")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ready"
    assert data["grpc_status"] == "SERVING"


async def test_gateway_readiness_not_serving_returns_503(
    gateway_client: tuple[
        httpx.AsyncClient, DeviceTelemetryServicer, health.HealthServicer, int
    ],
) -> None:
    client, _, health_servicer, _ = gateway_client
    health_servicer.set("", health_pb2.HealthCheckResponse.NOT_SERVING)
    response = await client.get("/health/ready")
    assert response.status_code == 503
    assert "NOT_SERVING" in response.json()["detail"]


async def test_gateway_readiness_unreachable_returns_503(
    gateway_client: tuple[
        httpx.AsyncClient, DeviceTelemetryServicer, health.HealthServicer, int
    ],
) -> None:
    client, _, _, _ = gateway_client
    dead_channel = grpc.aio.insecure_channel("127.0.0.1:1")
    dead_stub = health_pb2_grpc.HealthStub(dead_channel)
    app.dependency_overrides[get_health_stub] = lambda: dead_stub
    try:
        response = await client.get("/health/ready")
        assert response.status_code == 503
    finally:
        await dead_channel.close()


async def test_gateway_unary_post(
    gateway_client: tuple[
        httpx.AsyncClient, DeviceTelemetryServicer, health.HealthServicer, int
    ],
) -> None:
    client, servicer, _, _ = gateway_client
    payload = {
        "device_id": "REST-DEVICE-01",
        "device_type": "PZEM-004T",
        "voltage": 230.5,
        "current": 2.1,
        "active_power": 484.05,
        "energy": 1.25,
        "frequency": 50.0,
        "power_factor": 0.99,
    }
    response = await client.post("/api/telemetry", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    assert "REST-DEVICE-01" in data["message"]
    assert len(servicer.readings) == 1


async def test_gateway_batch_post(
    gateway_client: tuple[
        httpx.AsyncClient, DeviceTelemetryServicer, health.HealthServicer, int
    ],
) -> None:
    client, servicer, _, _ = gateway_client
    readings = [
        {
            "device_id": f"REST-DEVICE-{i}",
            "device_type": "PZEM-004T",
            "voltage": 230.0,
            "current": 1.5,
            "active_power": 345.0,
            "energy": 0.5,
            "frequency": 50.0,
            "power_factor": 1.0,
        }
        for i in range(3)
    ]
    response = await client.post("/api/telemetry/batch", json=readings)
    assert response.status_code == 200
    data = response.json()
    assert data["received"] == 3
    assert data["rejected"] == 0
    assert len(servicer.readings) == 3

    history_resp = await client.get("/api/telemetry", params={"limit": 10})
    assert history_resp.status_code == 200
    history = history_resp.json()
    assert len(history) == 3
    assert history[0]["device_id"] == "REST-DEVICE-2"
