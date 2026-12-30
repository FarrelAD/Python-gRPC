"""Configuration settings for the gRPC Telemetry Collector service."""

from __future__ import annotations

import os

from dotenv import load_dotenv

load_dotenv()


def _env_flag(name: str) -> bool:
    return os.getenv(name, "").lower() in {"1", "true", "yes"}


COLLECTOR_HOST: str = os.getenv("COLLECTOR_HOST", "0.0.0.0")
COLLECTOR_PORT: int = int(os.getenv("COLLECTOR_PORT", "50051"))

MQTT_BROKER_HOST: str | None = os.getenv("MQTT_BROKER_HOST")
MQTT_BROKER_PORT: int = int(os.getenv("MQTT_BROKER_PORT", "1883"))
MQTT_TOPIC: str = os.getenv("MQTT_TOPIC", "devices/+/telemetry")
MQTT_USERNAME: str | None = os.getenv("MQTT_USERNAME")
MQTT_PASSWORD: str | None = os.getenv("MQTT_PASSWORD")
MQTT_TLS_ENABLED: bool = _env_flag("MQTT_TLS_ENABLED")
MQTT_CA_CERT_PATH: str | None = os.getenv("MQTT_CA_CERT_PATH")
MQTT_TLS_INSECURE: bool = _env_flag("MQTT_TLS_INSECURE")

DATABASE_URL: str | None = os.getenv("DATABASE_URL")
LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO")
