"""Configuration settings for the gRPC Telemetry Collector service."""

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class CollectorSettings(BaseSettings):
    """Environment-backed settings for the gRPC Collector service."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    collector_host: str = "0.0.0.0"
    collector_port: int = Field(default=50051, ge=1, le=65535)

    mqtt_broker_host: str | None = None
    mqtt_broker_port: int = Field(default=1883, ge=1, le=65535)
    mqtt_topic: str = "devices/+/telemetry"
    mqtt_username: str | None = None
    mqtt_password: str | None = None
    mqtt_tls_enabled: bool = False
    mqtt_ca_cert_path: str | None = None
    mqtt_tls_insecure: bool = False

    database_url: str | None = None
    log_level: str = "INFO"


settings = CollectorSettings()
