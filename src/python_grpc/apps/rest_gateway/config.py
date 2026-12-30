"""Configuration settings for the REST-to-gRPC Gateway service."""

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class GatewaySettings(BaseSettings):
    """Environment-backed settings for the FastAPI REST Gateway service."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    grpc_target: str = "localhost:50051"
    gateway_host: str = "0.0.0.0"
    gateway_port: int = Field(default=8000, ge=1, le=65535)
    log_level: str = "INFO"


settings = GatewaySettings()
