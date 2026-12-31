"""Shared Pydantic domain schemas and proto conversion helpers for PZEM-004T telemetry."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints

from oyivolt_mbem.proto import pzem_004t_pb2

DeviceId = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
BuildingId = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
DEFAULT_BUILDING_ID = "DEFAULT-BUILDING"
Voltage = Annotated[float, Field(ge=0.0, le=1000.0)]
Current = Annotated[float, Field(ge=0.0, le=1000.0)]
NonNegativeFloat = Annotated[float, Field(ge=0.0)]
Frequency = Annotated[float, Field(ge=45.0, le=65.0)]
PowerFactor = Annotated[float, Field(ge=0.0, le=1.0)]


class ReadingPayload(BaseModel):
    """Validated JSON schema for HTTP/REST telemetry payloads."""

    device_id: Annotated[DeviceId, Field(examples=["PZEM-004T-01"])]
    building_id: Annotated[BuildingId, Field(examples=["BLDG-01"])] = (
        DEFAULT_BUILDING_ID
    )
    device_type: str = "PZEM-004T"
    timestamp_unix_ms: int | None = None
    voltage: Voltage
    current: Current
    active_power: NonNegativeFloat
    energy: NonNegativeFloat
    frequency: Frequency
    power_factor: PowerFactor

    def to_proto(self) -> pzem_004t_pb2.ReadingReport:
        """Convert validated payload to a protobuf ReadingReport."""
        return pzem_004t_pb2.ReadingReport(
            device_id=self.device_id,
            device_type=self.device_type,
            timestamp_unix_ms=self.timestamp_unix_ms or 0,
            voltage=self.voltage,
            current=self.current,
            active_power=self.active_power,
            energy=self.energy,
            frequency=self.frequency,
            power_factor=self.power_factor,
            building_id=self.building_id,
        )

    @classmethod
    def from_proto(cls, report: pzem_004t_pb2.ReadingReport) -> ReadingPayload:
        """Construct a ReadingPayload from a protobuf ReadingReport."""
        return cls(
            device_id=report.device_id,
            building_id=report.building_id or DEFAULT_BUILDING_ID,
            device_type=report.device_type,
            timestamp_unix_ms=report.timestamp_unix_ms,
            voltage=report.voltage,
            current=report.current,
            active_power=report.active_power,
            energy=report.energy,
            frequency=report.frequency,
            power_factor=report.power_factor,
        )


class MQTTReadingPayload(BaseModel):
    """Validated JSON schema for incoming MQTT telemetry messages."""

    device_id: DeviceId = "UNKNOWN"
    building_id: BuildingId = DEFAULT_BUILDING_ID
    device_type: str = "PZEM-004T"
    timestamp_unix_ms: int = 0
    voltage: Voltage = 0.0
    current: Current = 0.0
    active_power: NonNegativeFloat = 0.0
    energy: NonNegativeFloat = 0.0
    frequency: Frequency = 50.0
    power_factor: PowerFactor = 1.0

    def to_proto(self) -> pzem_004t_pb2.ReadingReport:
        """Convert validated MQTT payload to a protobuf ReadingReport."""
        return pzem_004t_pb2.ReadingReport(
            device_id=self.device_id,
            device_type=self.device_type,
            timestamp_unix_ms=self.timestamp_unix_ms,
            voltage=self.voltage,
            current=self.current,
            active_power=self.active_power,
            energy=self.energy,
            frequency=self.frequency,
            power_factor=self.power_factor,
            building_id=self.building_id,
        )


class AckResponse(BaseModel):
    """HTTP acknowledgment response."""

    success: bool
    message: str
    received_at_unix_ms: int


class BatchSummaryResponse(BaseModel):
    """HTTP batch ingestion summary response."""

    received: int
    rejected: int
    avg_active_power: float


class DeviceSummaryResponse(BaseModel):
    """Latest status summary for a monitored PZEM-004T device."""

    device_id: str
    building_id: str = DEFAULT_BUILDING_ID
    device_type: str
    last_seen_unix_ms: int
    latest_reading: ReadingPayload

    @classmethod
    def from_proto(cls, report: pzem_004t_pb2.ReadingReport) -> DeviceSummaryResponse:
        return cls(
            device_id=report.device_id,
            building_id=report.building_id or DEFAULT_BUILDING_ID,
            device_type=report.device_type,
            last_seen_unix_ms=report.timestamp_unix_ms,
            latest_reading=ReadingPayload.from_proto(report),
        )


class LivenessResponse(BaseModel):
    """Liveness probe response."""

    status: Literal["ok"] = "ok"


class ReadinessResponse(BaseModel):
    """Readiness probe response with per-dependency status checks."""

    status: Literal["ready", "degraded", "not_ready"]
    checks: dict[str, str]


class TelemetrySummaryResponse(BaseModel):
    """Aggregated electrical telemetry statistics over a time window."""

    building_id: str | None = None
    device_id: str | None = None
    count: int
    avg_voltage: float
    avg_current: float
    avg_active_power: float
    max_active_power: float
    energy_delta_kwh: float


class BuildingSummaryResponse(BaseModel):
    """Aggregated fleet summary for a single monitored building."""

    building_id: str
    device_count: int
    reading_count: int
    latest_timestamp_ms: int
    total_active_power_w: float
    total_energy_kwh: float
    avg_power_factor: float
    is_streaming: bool = False


class BuildingCommandRequest(BaseModel):
    """Request payload to dispatch a downlink command to a connected building."""

    command_type: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1),
        Field(examples=["SET_SAMPLE_INTERVAL"]),
    ]
    payload: dict[str, object] = Field(default_factory=dict)


class BuildingCommandResponse(BaseModel):
    """Status of a dispatched downlink command."""

    command_id: str
    building_id: str
    command_type: str
    payload: dict[str, object]
    issued_at_unix_ms: int
    status: Literal["dispatched", "acked", "rejected", "building_offline"]
    ack_message: str | None = None
    acked_at_unix_ms: int | None = None
