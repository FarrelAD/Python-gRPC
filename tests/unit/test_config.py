"""Unit tests for pydantic-settings configuration models."""

from __future__ import annotations

import pytest

from oyivolt_mbem.apps.central_service.config import CentralSettings
from oyivolt_mbem.apps.site_service.config import SiteSettings


def test_site_settings_env_overrides(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PORT", "8005")
    monkeypatch.setenv("MQTT_TLS_ENABLED", "true")
    monkeypatch.setenv("CENTRAL_GRPC_TARGET", "central.internal:50051")
    monkeypatch.setenv("UNRELATED_VAR", "ignored")

    cfg = SiteSettings(_env_file=None)
    assert cfg.port == 8005
    assert cfg.mqtt_tls_enabled is True
    assert cfg.mqtt_topic == "devices/+/telemetry"
    assert cfg.central_grpc_target == "central.internal:50051"


def test_central_settings_env_overrides(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GRPC_PORT", "50055")
    monkeypatch.setenv("HTTP_PORT", "9090")

    cfg = CentralSettings(_env_file=None)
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
def test_central_settings_grpc_building_tokens_env(
    monkeypatch: pytest.MonkeyPatch,
    raw_value: str,
    expected: dict[str, str],
) -> None:
    monkeypatch.setenv("GRPC_BUILDING_TOKENS", raw_value)
    cfg = CentralSettings(_env_file=None)
    assert cfg.grpc_building_tokens == expected
