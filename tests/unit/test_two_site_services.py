"""Unit & in-process tests for Place 1 (onsite_fastapi) and Place 2 (external_service)."""

from __future__ import annotations

import asyncio

import httpx
import pytest

from python_grpc.apps.external_service.app import create_app as create_external_app
from python_grpc.apps.external_service.config import ExternalSettings
from python_grpc.apps.onsite_fastapi.app import create_app as create_onsite_app
from python_grpc.apps.onsite_fastapi.config import OnsiteSettings
from python_grpc.apps.onsite_fastapi.grpc_forwarder import GrpcOutboundForwarder


@pytest.mark.asyncio
async def test_two_site_onsite_to_external_grpc_push() -> None:
    """Verify Place 1 persists locally and pushes outbound via gRPC to Place 2."""
    ext_app = create_external_app(
        ExternalSettings(grpc_bind_host="127.0.0.1", grpc_port=0)
    )
    async with ext_app.router.lifespan_context(ext_app):
        grpc_port: int = ext_app.state.grpc_port
        assert grpc_port > 0

        onsite_app = create_onsite_app(
            OnsiteSettings(
                external_grpc_target=f"127.0.0.1:{grpc_port}",
                mqtt_broker_host=None,
            )
        )
        async with onsite_app.router.lifespan_context(onsite_app):
            onsite_client = httpx.AsyncClient(
                transport=httpx.ASGITransport(app=onsite_app),
                base_url="http://onsite.test",
            )
            ext_client = httpx.AsyncClient(
                transport=httpx.ASGITransport(app=ext_app),
                base_url="http://external.test",
            )
            try:
                # 1. Health checks on both Place 1 and Place 2
                r_onsite = await onsite_client.get("/health/ready")
                assert r_onsite.status_code == 200
                assert r_onsite.json()["status"] == "ready"

                r_ext = await ext_client.get("/health/ready")
                assert r_ext.status_code == 200
                assert r_ext.json()["grpc_port"] == grpc_port

                # 2. Ingest a reading on Place 1
                payload = {
                    "device_id": "ESP32-BUILDING-01",
                    "voltage": 230.5,
                    "current": 3.2,
                    "active_power": 737.6,
                    "energy": 14.5,
                    "frequency": 50.0,
                    "power_factor": 0.98,
                }
                post_res = await onsite_client.post("/api/telemetry", json=payload)
                assert post_res.status_code == 200
                assert post_res.json()["success"] is True

                # 3. Verify Place 1 local storage immediately has the reading
                local_list = await onsite_client.get("/api/telemetry")
                assert local_list.status_code == 200
                assert len(local_list.json()) == 1
                assert local_list.json()[0]["device_id"] == "ESP32-BUILDING-01"

                # 4. Wait briefly for background gRPC Outbound Forwarder to reach Place 2
                for _ in range(50):
                    ext_list = await ext_client.get("/api/telemetry")
                    if ext_list.json():
                        break
                    await asyncio.sleep(0.02)

                assert ext_list.status_code == 200
                items = ext_list.json()
                assert len(items) == 1
                assert items[0]["device_id"] == "ESP32-BUILDING-01"
                assert items[0]["voltage"] == pytest.approx(230.5)
            finally:
                await onsite_client.aclose()
                await ext_client.aclose()


@pytest.mark.asyncio
async def test_external_service_live_pubsub_from_grpc_push() -> None:
    """Verify Place 2 Pub/Sub hub receives readings pushed over gRPC from Place 1."""
    ext_app = create_external_app(
        ExternalSettings(grpc_bind_host="127.0.0.1", grpc_port=0)
    )
    async with ext_app.router.lifespan_context(ext_app):
        grpc_port: int = ext_app.state.grpc_port
        onsite_app = create_onsite_app(
            OnsiteSettings(
                external_grpc_target=f"127.0.0.1:{grpc_port}",
                mqtt_broker_host=None,
            )
        )
        async with onsite_app.router.lifespan_context(onsite_app):
            onsite_client = httpx.AsyncClient(
                transport=httpx.ASGITransport(app=onsite_app),
                base_url="http://onsite.test",
            )
            received: list[str] = []

            async def _consume_live() -> None:
                async for reading in ext_app.state.servicer.subscribe("ESP32-SSE-01"):
                    received.append(reading.device_id)
                    return

            sub_task = asyncio.create_task(_consume_live())
            await asyncio.sleep(0.05)
            await onsite_client.post(
                "/api/telemetry",
                json={
                    "device_id": "ESP32-SSE-01",
                    "voltage": 228.0,
                    "current": 1.5,
                    "active_power": 342.0,
                    "energy": 2.0,
                    "frequency": 50.0,
                    "power_factor": 0.99,
                },
            )
            await asyncio.wait_for(sub_task, timeout=3.0)
            assert received == ["ESP32-SSE-01"]
            await onsite_client.aclose()


@pytest.mark.asyncio
async def test_onsite_local_pubsub_and_tls_forwarder_config() -> None:
    """Verify Place 1 local Pub/Sub hub broadcasts readings and TLS forwarder builds secure channel."""
    forwarder = GrpcOutboundForwarder("grpc.example.com:443", tls_enabled=True)
    channel = forwarder._create_channel()
    await channel.close()

    onsite_app = create_onsite_app(OnsiteSettings(mqtt_broker_host=None))
    async with onsite_app.router.lifespan_context(onsite_app):
        onsite_client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=onsite_app),
            base_url="http://onsite.test",
        )
        received: list[str] = []

        async def _consume_local() -> None:
            async for reading in onsite_app.state.hub.subscribe("ESP32-LAN-01"):
                received.append(reading.device_id)
                return

        sub_task = asyncio.create_task(_consume_local())
        await asyncio.sleep(0.05)
        await onsite_client.post(
            "/api/telemetry",
            json={
                "device_id": "ESP32-LAN-01",
                "voltage": 231.0,
                "current": 1.2,
                "active_power": 277.2,
                "energy": 0.5,
                "frequency": 50.0,
                "power_factor": 1.0,
            },
        )
        await asyncio.wait_for(sub_task, timeout=2.0)
        assert received == ["ESP32-LAN-01"]
        await onsite_client.aclose()
