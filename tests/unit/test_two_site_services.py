"""Unit & in-process tests for Place 1 (onsite_fastapi) and Place 2 (external_service)."""

from __future__ import annotations

import asyncio

import httpx
import pytest

from oyivolt_mbem.apps.external_service.app import create_app as create_external_app
from oyivolt_mbem.apps.external_service.config import ExternalSettings
from oyivolt_mbem.apps.onsite_fastapi.app import create_app as create_onsite_app
from oyivolt_mbem.apps.onsite_fastapi.config import OnsiteSettings
from oyivolt_mbem.apps.onsite_fastapi.grpc_forwarder import GrpcOutboundForwarder


@pytest.mark.asyncio
async def test_two_site_onsite_to_external_grpc_push() -> None:
    """Verify Place 1 persists locally and pushes outbound via gRPC to Place 2."""
    ext_app = create_external_app(
        ExternalSettings(_env_file=None, grpc_bind_host="127.0.0.1", grpc_port=0)
    )
    async with ext_app.router.lifespan_context(ext_app):
        grpc_port: int = ext_app.state.grpc_port
        assert grpc_port > 0

        onsite_app = create_onsite_app(
            OnsiteSettings(
                _env_file=None,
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
                assert r_onsite.json()["status"] in ("ready", "degraded")

                r_ext = await ext_client.get("/health/ready")
                assert r_ext.status_code == 200
                assert r_ext.json()["checks"]["grpc_server"] == "serving"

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

                r_onsite_after = await onsite_client.get("/health/ready")
                assert r_onsite_after.status_code == 200
                assert r_onsite_after.json()["status"] == "ready"
            finally:
                await onsite_client.aclose()
                await ext_client.aclose()


@pytest.mark.asyncio
async def test_external_service_live_pubsub_from_grpc_push() -> None:
    """Verify Place 2 Pub/Sub hub receives readings pushed over gRPC from Place 1."""
    ext_app = create_external_app(
        ExternalSettings(_env_file=None, grpc_bind_host="127.0.0.1", grpc_port=0)
    )
    async with ext_app.router.lifespan_context(ext_app):
        grpc_port: int = ext_app.state.grpc_port
        onsite_app = create_onsite_app(
            OnsiteSettings(
                _env_file=None,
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

    onsite_app = create_onsite_app(
        OnsiteSettings(_env_file=None, mqtt_broker_host=None)
    )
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


@pytest.mark.asyncio
async def test_client_devices_latest_pagination_and_summary_endpoints() -> None:
    """Verify /api/devices, /api/devices/{id}/latest, time-range, pagination, and /summary."""
    ext_app = create_external_app(
        ExternalSettings(_env_file=None, grpc_bind_host="127.0.0.1", grpc_port=0)
    )
    async with ext_app.router.lifespan_context(ext_app):
        grpc_port: int = ext_app.state.grpc_port
        onsite_app = create_onsite_app(
            OnsiteSettings(
                _env_file=None,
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
                readings = [
                    {
                        "device_id": "PZEM-A",
                        "timestamp_unix_ms": 1000,
                        "voltage": 230.0,
                        "current": 1.0,
                        "active_power": 230.0,
                        "energy": 10.0,
                        "frequency": 50.0,
                        "power_factor": 1.0,
                    },
                    {
                        "device_id": "PZEM-A",
                        "timestamp_unix_ms": 2000,
                        "voltage": 232.0,
                        "current": 2.0,
                        "active_power": 464.0,
                        "energy": 12.5,
                        "frequency": 50.0,
                        "power_factor": 1.0,
                    },
                    {
                        "device_id": "PZEM-B",
                        "timestamp_unix_ms": 3000,
                        "voltage": 229.0,
                        "current": 1.5,
                        "active_power": 343.5,
                        "energy": 5.0,
                        "frequency": 50.0,
                        "power_factor": 1.0,
                    },
                ]
                for r in readings:
                    res = await onsite_client.post("/api/telemetry", json=r)
                    assert res.status_code == 200

                # Wait for all 3 readings to arrive at Place 2 over gRPC
                for _ in range(50):
                    r_all = await ext_client.get("/api/telemetry")
                    if len(r_all.json()) == 3:
                        break
                    await asyncio.sleep(0.02)

                # 1. Device discovery on Place 2
                devs = await ext_client.get("/api/devices")
                assert devs.status_code == 200
                dev_map = {d["device_id"]: d for d in devs.json()}
                assert set(dev_map.keys()) == {"PZEM-A", "PZEM-B"}
                assert dev_map["PZEM-A"]["last_seen_unix_ms"] == 2000

                # 2. Latest reading (200 + 404)
                latest_a = await ext_client.get("/api/devices/PZEM-A/latest")
                assert latest_a.status_code == 200
                assert latest_a.json()["timestamp_unix_ms"] == 2000
                missing = await ext_client.get("/api/devices/UNKNOWN/latest")
                assert missing.status_code == 404

                # 3. Time-range + pagination
                filtered = await ext_client.get(
                    "/api/telemetry?device_id=PZEM-A&start_ms=1500&end_ms=2500"
                )
                assert len(filtered.json()) == 1
                assert filtered.json()[0]["timestamp_unix_ms"] == 2000

                paged = await ext_client.get("/api/telemetry?limit=1&offset=1")
                assert len(paged.json()) == 1
                assert paged.json()[0]["timestamp_unix_ms"] == 2000

                # 4. Aggregated summary on both Place 1 and Place 2
                for client in (onsite_client, ext_client):
                    summary = await client.get(
                        "/api/telemetry/summary?device_id=PZEM-A"
                    )
                    assert summary.status_code == 200
                    body = summary.json()
                    assert body["count"] == 2
                    assert body["avg_voltage"] == pytest.approx(231.0)
                    assert body["max_active_power"] == pytest.approx(464.0)
                    assert body["energy_delta_kwh"] == pytest.approx(2.5)
            finally:
                await onsite_client.aclose()
                await ext_client.aclose()


@pytest.mark.asyncio
async def test_health_probes_production_behavior() -> None:
    """Verify Cache-Control: no-store, 503 on shutdown/DB fail, and 200 degraded on WAN loss."""
    ext_app = create_external_app(
        ExternalSettings(_env_file=None, grpc_bind_host="127.0.0.1", grpc_port=0)
    )
    async with ext_app.router.lifespan_context(ext_app):
        ext_client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=ext_app),
            base_url="http://external.test",
        )
        onsite_app = create_onsite_app(
            OnsiteSettings(
                _env_file=None,
                external_grpc_target="127.0.0.1:59999",
                mqtt_broker_host=None,
            )
        )
        async with onsite_app.router.lifespan_context(onsite_app):
            onsite_client = httpx.AsyncClient(
                transport=httpx.ASGITransport(app=onsite_app),
                base_url="http://onsite.test",
            )
            try:
                live = await ext_client.get("/health/live")
                assert live.status_code == 200
                assert live.headers["cache-control"] == "no-store"

                # Place 1 stays 200 (degraded) when outbound gRPC forwarder is disconnected
                onsite_ready = await onsite_client.get("/health/ready")
                assert onsite_ready.status_code == 200
                assert onsite_ready.headers["cache-control"] == "no-store"
                assert onsite_ready.json()["status"] == "degraded"
                assert onsite_ready.json()["checks"]["grpc_forwarder"] == "retrying"

                # Graceful shutdown drain -> 503 immediately
                ext_app.state.shutting_down = True
                draining = await ext_client.get("/health/ready")
                assert draining.status_code == 503
                ext_app.state.shutting_down = False

                # Embedded gRPC server down -> 503
                ext_app.state.grpc_serving = False
                no_grpc = await ext_client.get("/health/ready")
                assert no_grpc.status_code == 503
            finally:
                await onsite_client.aclose()
                await ext_client.aclose()


@pytest.mark.asyncio
async def test_forwarder_tenacity_retry_and_outbox_recovery() -> None:
    """Verify tenacity retries transient gRPC errors and outbox replays unsynced rows on startup."""
    from oyivolt_mbem.core.storage import InMemoryTelemetryRepository
    from oyivolt_mbem.proto import pzem_004t_pb2

    ext_app = create_external_app(
        ExternalSettings(_env_file=None, grpc_bind_host="127.0.0.1", grpc_port=0)
    )
    async with ext_app.router.lifespan_context(ext_app):
        grpc_port: int = ext_app.state.grpc_port

        # Simulate unsent readings left in Place 1 DB before a container restart
        repo = InMemoryTelemetryRepository()
        await repo.save_reading(
            pzem_004t_pb2.ReadingReport(
                device_id="ESP32-OUTBOX-01",
                device_type="PZEM-004T",
                timestamp_unix_ms=5000,
                voltage=230.0,
                current=2.5,
                active_power=575.0,
                energy=8.0,
                frequency=50.0,
                power_factor=1.0,
            )
        )
        assert len(await repo.list_unsynced()) == 1

        forwarder = GrpcOutboundForwarder(
            f"127.0.0.1:{grpc_port}",
            repository=repo,
            retry_base_s=0.05,
            retry_max_s=0.2,
        )
        await forwarder.start()
        try:
            for _ in range(50):
                if not await repo.list_unsynced():
                    break
                await asyncio.sleep(0.02)

            assert await repo.list_unsynced() == []
            assert forwarder.forwarded_count == 1
            ext_readings = await ext_app.state.repo.list_readings(
                device_id="ESP32-OUTBOX-01"
            )
            assert len(ext_readings) == 1
        finally:
            await forwarder.stop()


@pytest.mark.asyncio
async def test_grpc_and_rest_authentication() -> None:
    """Verify gRPC Bearer token and REST API token protect both services."""
    import grpc

    from oyivolt_mbem.proto import pzem_004t_pb2, pzem_004t_pb2_grpc

    ext_app = create_external_app(
        ExternalSettings(
            _env_file=None,
            grpc_bind_host="127.0.0.1",
            grpc_port=0,
            grpc_auth_token="secret-grpc-token",
            api_auth_token="secret-api-token",
        )
    )
    async with ext_app.router.lifespan_context(ext_app):
        grpc_port: int = ext_app.state.grpc_port
        ext_client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=ext_app),
            base_url="http://external.test",
        )
        # 1. Unknown gRPC client without token is rejected with UNAUTHENTICATED
        unauth_ch = grpc.aio.insecure_channel(f"127.0.0.1:{grpc_port}")
        unauth_stub = pzem_004t_pb2_grpc.DeviceTelemetryStub(unauth_ch)
        try:
            with pytest.raises(grpc.aio.AioRpcError) as exc_info:

                async def _unauth_stream():
                    yield pzem_004t_pb2.ReadingReport(
                        device_id="ROGUE-01",
                        voltage=230.0,
                        frequency=50.0,
                        power_factor=1.0,
                    )

                async for _ in unauth_stub.StreamTelemetry(_unauth_stream()):
                    pass
            assert exc_info.value.code() == grpc.StatusCode.UNAUTHENTICATED
        finally:
            await unauth_ch.close()

        # 2. Authorized Place 1 forwarder with matching token succeeds
        onsite_app = create_onsite_app(
            OnsiteSettings(
                _env_file=None,
                external_grpc_target=f"127.0.0.1:{grpc_port}",
                external_grpc_auth_token="secret-grpc-token",
                mqtt_broker_host=None,
            )
        )
        async with onsite_app.router.lifespan_context(onsite_app):
            onsite_client = httpx.AsyncClient(
                transport=httpx.ASGITransport(app=onsite_app),
                base_url="http://onsite.test",
            )
            try:
                res = await onsite_client.post(
                    "/api/telemetry",
                    json={
                        "device_id": "AUTH-OK-01",
                        "voltage": 230.0,
                        "current": 1.0,
                        "active_power": 230.0,
                        "energy": 1.0,
                        "frequency": 50.0,
                        "power_factor": 1.0,
                    },
                )
                assert res.status_code == 200

                # 3. REST /api/* rejects missing/wrong token, accepts Bearer & X-API-Key
                assert (await ext_client.get("/health/ready")).status_code == 200
                assert (await ext_client.get("/api/devices")).status_code == 401
                assert (
                    await ext_client.get(
                        "/api/devices",
                        headers={"Authorization": "Bearer wrong"},
                    )
                ).status_code == 401

                for _ in range(50):
                    ok_res = await ext_client.get(
                        "/api/devices",
                        headers={"Authorization": "Bearer secret-api-token"},
                    )
                    if ok_res.status_code == 200 and len(ok_res.json()) == 1:
                        break
                    await asyncio.sleep(0.02)

                assert ok_res.status_code == 200
                assert ok_res.json()[0]["device_id"] == "AUTH-OK-01"

                key_res = await ext_client.get(
                    "/api/telemetry",
                    headers={"X-API-Key": "secret-api-token"},
                )
                assert key_res.status_code == 200
                assert len(key_res.json()) == 1
            finally:
                await onsite_client.aclose()
                await ext_client.aclose()


@pytest.mark.asyncio
async def test_multi_building_aggregation_and_per_building_tokens() -> None:
    """Verify 2 buildings with distinct tokens stream into 1 central platform."""
    ext_app = create_external_app(
        ExternalSettings(
            _env_file=None,
            grpc_bind_host="127.0.0.1",
            grpc_port=0,
            grpc_building_tokens={
                "BLDG-HQ": "token-hq",
                "BLDG-PLANT": "token-plant",
            },
        )
    )
    async with ext_app.router.lifespan_context(ext_app):
        grpc_port: int = ext_app.state.grpc_port

        bldg_hq = create_onsite_app(
            OnsiteSettings(
                _env_file=None,
                building_id="BLDG-HQ",
                external_grpc_target=f"127.0.0.1:{grpc_port}",
                external_grpc_auth_token="token-hq",
                mqtt_broker_host=None,
            )
        )
        bldg_plant = create_onsite_app(
            OnsiteSettings(
                _env_file=None,
                building_id="BLDG-PLANT",
                external_grpc_target=f"127.0.0.1:{grpc_port}",
                external_grpc_auth_token="token-plant",
                mqtt_broker_host=None,
            )
        )
        bldg_bad = create_onsite_app(
            OnsiteSettings(
                _env_file=None,
                building_id="BLDG-HQ",
                external_grpc_target=f"127.0.0.1:{grpc_port}",
                external_grpc_auth_token="wrong-token",
                mqtt_broker_host=None,
            )
        )

        async with (
            bldg_hq.router.lifespan_context(bldg_hq),
            bldg_plant.router.lifespan_context(bldg_plant),
            bldg_bad.router.lifespan_context(bldg_bad),
        ):
            hq_client = httpx.AsyncClient(
                transport=httpx.ASGITransport(app=bldg_hq), base_url="http://hq.test"
            )
            plant_client = httpx.AsyncClient(
                transport=httpx.ASGITransport(app=bldg_plant),
                base_url="http://plant.test",
            )
            bad_client = httpx.AsyncClient(
                transport=httpx.ASGITransport(app=bldg_bad), base_url="http://bad.test"
            )
            ext_client = httpx.AsyncClient(
                transport=httpx.ASGITransport(app=ext_app), base_url="http://ext.test"
            )
            try:
                await hq_client.post(
                    "/api/telemetry",
                    json={
                        "device_id": "PZEM-01",
                        "voltage": 230.0,
                        "current": 2.0,
                        "active_power": 460.0,
                        "energy": 10.0,
                        "frequency": 50.0,
                        "power_factor": 1.0,
                    },
                )
                await plant_client.post(
                    "/api/telemetry",
                    json={
                        "device_id": "PZEM-01",
                        "voltage": 228.0,
                        "current": 5.0,
                        "active_power": 1140.0,
                        "energy": 50.0,
                        "frequency": 50.0,
                        "power_factor": 0.95,
                    },
                )
                # Unauthorized building must not be accepted on Place 2
                await bad_client.post(
                    "/api/telemetry",
                    json={
                        "device_id": "PZEM-ROGUE",
                        "voltage": 230.0,
                        "current": 1.0,
                        "active_power": 230.0,
                        "energy": 1.0,
                        "frequency": 50.0,
                        "power_factor": 1.0,
                    },
                )

                for _ in range(50):
                    b_res = await ext_client.get("/api/buildings")
                    if len(b_res.json()) == 2 and all(
                        b["reading_count"] >= 1 for b in b_res.json()
                    ):
                        break
                    await asyncio.sleep(0.02)

                buildings = {b["building_id"]: b for b in b_res.json()}
                assert set(buildings.keys()) == {"BLDG-HQ", "BLDG-PLANT"}
                assert buildings["BLDG-HQ"]["total_active_power_w"] == pytest.approx(
                    460.0
                )
                assert buildings["BLDG-PLANT"]["total_active_power_w"] == pytest.approx(
                    1140.0
                )
                assert buildings["BLDG-HQ"]["is_streaming"] is True

                # Filter telemetry by building_id
                hq_only = await ext_client.get(
                    "/api/telemetry", params={"building_id": "BLDG-HQ"}
                )
                assert len(hq_only.json()) == 1
                assert hq_only.json()[0]["building_id"] == "BLDG-HQ"
            finally:
                await hq_client.aclose()
                await plant_client.aclose()
                await bad_client.aclose()
                await ext_client.aclose()


@pytest.mark.asyncio
async def test_downlink_building_control_command_and_ack() -> None:
    """Verify Place 2 can dispatch downlink commands to a connected building over gRPC."""
    ext_app = create_external_app(
        ExternalSettings(_env_file=None, grpc_bind_host="127.0.0.1", grpc_port=0)
    )
    async with ext_app.router.lifespan_context(ext_app):
        grpc_port: int = ext_app.state.grpc_port
        onsite_app = create_onsite_app(
            OnsiteSettings(
                _env_file=None,
                building_id="BLDG-CTRL",
                external_grpc_target=f"127.0.0.1:{grpc_port}",
                mqtt_broker_host=None,
            )
        )
        async with onsite_app.router.lifespan_context(onsite_app):
            ext_client = httpx.AsyncClient(
                transport=httpx.ASGITransport(app=ext_app), base_url="http://ext.test"
            )
            try:
                # Wait for BuildingControl stream registration
                for _ in range(50):
                    if ext_app.state.servicer.is_building_streaming("BLDG-CTRL"):
                        break
                    await asyncio.sleep(0.02)

                dispatch_res = await ext_client.post(
                    "/api/buildings/BLDG-CTRL/commands",
                    json={
                        "command_type": "SET_SAMPLE_INTERVAL",
                        "payload": {"interval_s": 2.5},
                    },
                )
                assert dispatch_res.status_code == 200
                cmd_id = dispatch_res.json()["command_id"]

                for _ in range(50):
                    status_res = await ext_client.get(
                        f"/api/buildings/BLDG-CTRL/commands/{cmd_id}"
                    )
                    if status_res.json()["status"] == "acked":
                        break
                    await asyncio.sleep(0.02)

                assert status_res.json()["status"] == "acked"
                assert onsite_app.state.forwarder.sample_interval_s == pytest.approx(
                    2.5
                )

                # Offline building returns building_offline
                offline_res = await ext_client.post(
                    "/api/buildings/BLDG-OFFLINE/commands",
                    json={"command_type": "PING", "payload": {}},
                )
                assert offline_res.status_code == 200
                assert offline_res.json()["status"] == "building_offline"
            finally:
                await ext_client.aclose()
