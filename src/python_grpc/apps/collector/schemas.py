"""Pydantic data validation schemas for the Telemetry Collector."""

from pydantic import BaseModel

from python_grpc.core.common.schemas import (
    Current,
    DeviceId,
    Frequency,
    NonNegativeFloat,
    PowerFactor,
    Voltage,
)
from python_grpc.proto import pzem_004t_pb2


class MQTTReadingPayload(BaseModel):
    """Validated JSON schema for incoming MQTT telemetry messages."""

    device_id: DeviceId = "UNKNOWN"
    device_type: str = "PZEM-004T"
    timestamp_unix_ms: int = 0
    voltage: Voltage = 0.0
    current: Current = 0.0
    active_power: NonNegativeFloat = 0.0
    energy: NonNegativeFloat = 0.0
    frequency: Frequency = 50.0
    power_factor: PowerFactor = 1.0

    def to_proto(self) -> pzem_004t_pb2.ReadingReport:
        """Convert validated payload to a protobuf ReadingReport."""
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
        )
