"""Configuration settings for the Place 2 External FastAPI + gRPC Server."""

import json
from typing import Annotated

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class ExternalSettings(BaseSettings):
    """Environment-backed settings for the Place 2 Central Multi-Building Platform."""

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
    grpc_building_tokens: Annotated[dict[str, str], NoDecode] = Field(
        default_factory=dict
    )
    api_auth_token: str | None = None
    auth_jwt_secret: str | None = None
    auth_token_ttl_s: int = Field(default=3600, ge=60, le=86400)
    auth_admin_username: str = "admin"
    auth_admin_password: str | None = None
    cors_origins: list[str] = ["*"]

    @field_validator("grpc_building_tokens", mode="before")
    @classmethod
    def _parse_building_tokens(cls, v: object) -> dict[str, str]:
        if v is None or v == "":
            return {}
        if isinstance(v, dict):
            return {str(k).strip(): str(val).strip() for k, val in v.items()}
        if isinstance(v, str):
            raw = v.strip()
            if raw.startswith("{"):
                parsed = json.loads(raw)
                return {str(k).strip(): str(val).strip() for k, val in parsed.items()}
            tokens: dict[str, str] = {}
            for pair in raw.split(","):
                if "=" in pair:
                    b_id, tok = pair.split("=", 1)
                    if b_id.strip():
                        tokens[b_id.strip()] = tok.strip()
            return tokens
        raise ValueError(
            "grpc_building_tokens must be a dict, JSON string, or key=val list"
        )


settings = ExternalSettings()
