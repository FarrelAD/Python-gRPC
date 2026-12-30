"""End-to-end integration tests for the full compose.yaml multi-container stack."""

from __future__ import annotations

import json
import threading
import time
from typing import Any, cast

import grpc
import httpx
import pytest
from grpc_health.v1 import health_pb2, health_pb2_grpc
from testcontainers.compose import DockerCompose

pytestmark = pytest.mark.integration


def _wait_for_http_ready(base_url: str, timeout_s: float = 60.0) -> httpx.Response:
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


def test_compose_stack_end_to_end(monkeypatch: pytest.MonkeyPatch) -> None:
    """Boot compose.yaml (dev profile) and verify health, REST-to-gRPC, Postgres 18, MQTT, and SSE."""
    monkeypatch.setenv("COMPOSE_PROFILES", "dev")
    with DockerCompose(
        ".",
        compose_file_name="compose.yaml",
        build=True,
        wait=False,
    ) as compose:
        gw_host = compose.get_service_host("rest-gateway", 8000)
        gw_port = compose.get_service_port("rest-gateway", 8000)
        base_url = f"http://{gw_host}:{gw_port}"

        ready_resp = _wait_for_http_ready(base_url, timeout_s=60.0)
        assert ready_resp.status_code == 200
        assert ready_resp.json()["status"] == "ready"
        assert ready_resp.json()["grpc_status"] == "SERVING"

        live_resp = httpx.get(f"{base_url}/health/live", timeout=5.0)
        assert live_resp.status_code == 200
        assert live_resp.json()["status"] == "ok"

        # Verify containerized collector-service gRPC health for core, postgres, and mqtt
        col_host = compose.get_service_host("collector-service", 50051)
        col_port = compose.get_service_port("collector-service", 50051)
        with grpc.insecure_channel(f"{col_host}:{col_port}") as ch:
            health_stub = cast(Any, health_pb2_grpc.HealthStub(ch))
            for svc in ("", "postgres", "mqtt"):
                res = health_stub.Check(
                    health_pb2.HealthCheckRequest(service=svc), timeout=5.0
                )
                assert res.status == health_pb2.HealthCheckResponse.SERVING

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

        # Verify live SSE streaming over real HTTP -> gRPC Subscribe -> REST POST
        sse_reading = {**reading, "device_id": "E2E-SSE-01", "voltage": 234.5}

        def _post_sse_event() -> None:
            time.sleep(0.4)
            httpx.post(f"{base_url}/api/telemetry", json=sse_reading, timeout=5.0)

        poster = threading.Thread(target=_post_sse_event, daemon=True)
        poster.start()

        received_sse: dict[str, object] | None = None
        with httpx.stream(
            "GET",
            f"{base_url}/api/telemetry/live",
            params={"device_id": "E2E-SSE-01"},
            timeout=10.0,
        ) as stream_resp:
            assert stream_resp.status_code == 200
            for line in stream_resp.iter_lines():
                if line.startswith("data: "):
                    received_sse = json.loads(line.removeprefix("data: "))
                    break

        poster.join(timeout=2.0)
        assert received_sse is not None
        assert received_sse["device_id"] == "E2E-SSE-01"
        assert received_sse["voltage"] == 234.5
