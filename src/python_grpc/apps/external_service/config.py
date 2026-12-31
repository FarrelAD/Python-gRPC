"""Configuration settings for the Place 2 External FastAPI + gRPC Server."""

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class ExternalSettings(BaseSettings):
    """Environment-backed settings for the Place 2 External Service."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    grpc_bind_host: str = "0.0.0.0"
    grpc_port: int = Field(default=50051, ge=0, le=65535)
    http_host: str = "0.0.0.0"
    http_port: int = Field(default=8080, ge=1, le=65535)
    log_level: str = "INFO"

    database_url: str | None = None
    grpc_auth_token: str | None = None
    api_auth_token: str | None = None
    cors_origins: list[str] = ["*"]


settings = ExternalSettings()
