"""Pydantic data validation schemas for the REST-to-gRPC Gateway."""

from typing import Annotated, Literal

from pydantic import BaseModel, Field

from python_grpc.core.common.schemas import (
    Current,
    DeviceId,
    Frequency,
    NonNegativeFloat,
    PowerFactor,
    Voltage,
)


class ReadingPayload(BaseModel):
    device_id: Annotated[DeviceId, Field(examples=["PZEM-004T-REST-01"])]
    device_type: str = "PZEM-004T"
    timestamp_unix_ms: int | None = None
    voltage: Voltage
    current: Current
    active_power: NonNegativeFloat
    energy: NonNegativeFloat
    frequency: Frequency
    power_factor: PowerFactor


class AckResponse(BaseModel):
    success: bool
    message: str
    received_at_unix_ms: int


class BatchSummaryResponse(BaseModel):
    received: int
    rejected: int
    avg_active_power: float


class HealthResponse(BaseModel):
    status: Literal["ok", "ready"]
    grpc_target: str
    grpc_status: str | None = None
