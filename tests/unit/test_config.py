"""Unit tests for pydantic-settings configuration models."""

from __future__ import annotations

import pytest

from oyivolt_mbem.apps.external_service.config import ExternalSettings
from oyivolt_mbem.apps.onsite_fastapi.config import OnsiteSettings


def test_onsite_settings_env_overrides(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PORT", "8005")
    monkeypatch.setenv("MQTT_TLS_ENABLED", "true")
    monkeypatch.setenv("EXTERNAL_GRPC_TARGET", "external.cloud.internal:50051")
    monkeypatch.setenv("UNRELATED_VAR", "ignored")

    cfg = OnsiteSettings(_env_file=None)
    assert cfg.port == 8005
    assert cfg.mqtt_tls_enabled is True
    assert cfg.mqtt_topic == "devices/+/telemetry"
    assert cfg.external_grpc_target == "external.cloud.internal:50051"


def test_external_settings_env_overrides(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GRPC_PORT", "50055")
    monkeypatch.setenv("HTTP_PORT", "9090")

    cfg = ExternalSettings(_env_file=None)
    assert cfg.grpc_port == 50055
    assert cfg.http_port == 9090


@pytest.mark.parametrize(
    ("raw_value", "expected"),
    [
        ("", {}),
        ("BLDG-01=tok1,BLDG-02=tok2", {"BLDG-01": "tok1", "BLDG-02": "tok2"}),
        ('{"BLDG-01": "tok1"}', {"BLDG-01": "tok1"}),
    ],
)
def test_external_settings_grpc_building_tokens_env(
    monkeypatch: pytest.MonkeyPatch,
    raw_value: str,
    expected: dict[str, str],
) -> None:
    monkeypatch.setenv("GRPC_BUILDING_TOKENS", raw_value)
    cfg = ExternalSettings(_env_file=None)
    assert cfg.grpc_building_tokens == expected
