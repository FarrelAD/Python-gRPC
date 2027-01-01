"""End-to-end integration tests for the full 2-site compose.yaml multi-container stack."""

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
    """Poll /health/ready until the containerized service reports ready."""
    deadline = time.monotonic() + timeout_s
    last_error: Exception | None = None
    while time.monotonic() < deadline:
        try:
            resp = httpx.get(f"{base_url}/health/ready", timeout=2.0)
            if resp.status_code == 200 and resp.json().get("status") == "ready":
                return resp
        except httpx.HTTPError as exc:
            last_error = exc
        time.sleep(1.0)
    raise TimeoutError(
        f"Service at {base_url}/health/ready did not become ready within {timeout_s}s"
    ) from last_error


def test_compose_stack_end_to_end(monkeypatch: pytest.MonkeyPatch) -> None:
    """Boot compose.yaml (dev profile) and verify Site MQTT -> site-service -> gRPC -> central-service."""
    monkeypatch.setenv("COMPOSE_PROFILES", "dev")
    with DockerCompose(
        ".",
        compose_file_name="compose.yaml",
        build=True,
        wait=False,
    ) as compose:
        site_host = compose.get_service_host("site-service", 8000)
        site_port = compose.get_service_port("site-service", 8000)
        site_url = f"http://{site_host}:{site_port}"

        central_host = compose.get_service_host("central-service", 8080)
        central_port = compose.get_service_port("central-service", 8080)
        ext_url = f"http://{central_host}:{central_port}"

        ext_ready = _wait_for_http_ready(ext_url, timeout_s=60.0)
        assert ext_ready.status_code == 200
        assert ext_ready.json()["status"] == "ready"

        # Verify central-service embedded gRPC health
        grpc_host = compose.get_service_host("central-service", 50051)
        grpc_port = compose.get_service_port("central-service", 50051)
        with grpc.insecure_channel(f"{grpc_host}:{grpc_port}") as ch:
            health_stub = cast(Any, health_pb2_grpc.HealthStub(ch))
            res = health_stub.Check(
                health_pb2.HealthCheckRequest(service=""), timeout=5.0
            )
            assert res.status == health_pb2.HealthCheckResponse.SERVING

        # Post reading to Site (site-service) and verify it persists & pushes to Central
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
        post_resp = httpx.post(f"{site_url}/api/telemetry", json=reading, timeout=5.0)
        assert post_resp.status_code == 200
        assert post_resp.json()["success"] is True

        deadline = time.monotonic() + 20.0
        ext_history: list[dict[str, object]] = []
        while time.monotonic() < deadline:
            r = httpx.get(
                f"{ext_url}/api/telemetry",
                params={"device_id": "TC-REST-01", "limit": 10},
                timeout=5.0,
            )
            if r.status_code == 200 and r.json():
                ext_history = r.json()
                break
            time.sleep(0.5)
        assert len(ext_history) >= 1
        assert ext_history[0]["device_id"] == "TC-REST-01"

        # Verify mqtt-sensor-node -> mosquitto -> site-service -> gRPC -> central-service E2E
        deadline = time.monotonic() + 20.0
        mqtt_history: list[dict[str, object]] = []
        while time.monotonic() < deadline:
            r = httpx.get(
                f"{ext_url}/api/telemetry",
                params={"device_id": "ESP32-PZEM-01", "limit": 10},
                timeout=5.0,
            )
            if r.status_code == 200 and r.json():
                mqtt_history = r.json()
                break
            time.sleep(1.0)
        assert len(mqtt_history) >= 1
        assert mqtt_history[0]["device_id"] == "ESP32-PZEM-01"

        site_ready = _wait_for_http_ready(site_url, timeout_s=60.0)
        assert site_ready.status_code == 200
        assert site_ready.json()["status"] == "ready"

        # Verify live SSE streaming on Place 2 triggered by Place 1 POST
        sse_reading = {**reading, "device_id": "E2E-SSE-01", "voltage": 234.5}

        def _post_sse_event() -> None:
            time.sleep(0.4)
            httpx.post(f"{site_url}/api/telemetry", json=sse_reading, timeout=5.0)

        poster = threading.Thread(target=_post_sse_event, daemon=True)
        poster.start()

        received_sse: dict[str, object] | None = None
        with httpx.stream(
            "GET",
            f"{ext_url}/api/telemetry/live",
            params={"device_id": "E2E-SSE-01"},
            timeout=10.0,
        ) as stream_resp:
            assert stream_resp.status_code == 200
            for line in stream_resp.iter_lines():
                if line.startswith("data: "):
                    received_sse = json.loads(line.removeprefix("data: "))
                    break

        poster.join(timeout=5.0)
        assert received_sse is not None
        assert received_sse["device_id"] == "E2E-SSE-01"
        assert received_sse["voltage"] == 234.5
