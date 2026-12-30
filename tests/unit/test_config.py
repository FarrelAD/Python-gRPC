"""Unit tests for pydantic-settings configuration models."""

from __future__ import annotations

import pytest

from python_grpc.apps.collector.config import CollectorSettings
from python_grpc.apps.rest_gateway.config import GatewaySettings


def test_collector_settings_env_overrides(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("COLLECTOR_PORT", "50055")
    monkeypatch.setenv("MQTT_TLS_ENABLED", "true")
    monkeypatch.setenv("UNRELATED_VAR", "ignored")

    cfg = CollectorSettings(_env_file=None)
    assert cfg.collector_port == 50055
    assert cfg.mqtt_tls_enabled is True
    assert cfg.mqtt_topic == "devices/+/telemetry"


def test_gateway_settings_env_overrides(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GRPC_TARGET", "collector.internal:50051")
    monkeypatch.setenv("GATEWAY_PORT", "9000")

    cfg = GatewaySettings(_env_file=None)
    assert cfg.grpc_target == "collector.internal:50051"
    assert cfg.gateway_port == 9000
