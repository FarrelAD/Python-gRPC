"""Configuration settings for the Site FastAPI service."""

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class SiteSettings(BaseSettings):
    """Environment-backed settings for the Site FastAPI server."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    host: str = "0.0.0.0"
    port: int = Field(default=8000, ge=1, le=65535)
    log_level: str = "INFO"
    building_id: str = "BLDG-01"

    database_url: str | None = None

    mqtt_broker_host: str | None = None
    mqtt_broker_port: int = Field(default=1883, ge=1, le=65535)
    mqtt_topic: str = "devices/+/telemetry"
    mqtt_qos: int = Field(default=1, ge=0, le=2)
    mqtt_queue_size: int = Field(default=1000, ge=1, le=100_000)
    mqtt_worker_concurrency: int = Field(default=4, ge=1, le=64)
    mqtt_username: str | None = None
    mqtt_password: str | None = None
    mqtt_tls_enabled: bool = False
    mqtt_ca_cert_path: str | None = None
    mqtt_tls_insecure: bool = False

    central_grpc_target: str | None = None
    central_http_url: str | None = None
    central_grpc_tls: bool = False
    central_grpc_ca_cert: str | None = None
    central_grpc_auth_token: str | None = None
    grpc_forward_queue_size: int = Field(default=1000, ge=1, le=100_000)
    grpc_outbox_batch_size: int = Field(default=100, ge=1, le=5000)
    grpc_outbox_catchup_interval_s: float = Field(default=60.0, ge=5.0, le=3600.0)
    api_auth_token: str | None = None
    auth_jwt_secret: str | None = None
    auth_token_ttl_s: int = Field(default=3600, ge=60, le=86400)
    auth_admin_username: str = "admin"
    auth_admin_password: str | None = None
    user_sync_interval_s: float = Field(default=60.0, ge=5.0, le=3600.0)
    cors_origins: list[str] = ["*"]


settings = SiteSettings()
