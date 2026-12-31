"""SQLAlchemy ORM models for telemetry persistence across Place 1 and Place 2."""

from __future__ import annotations

from datetime import datetime
from typing import Self

from sqlalchemy import BigInteger, DateTime, Float, Index, String, func
from sqlalchemy.orm import DeclarativeBase, Mapped, declared_attr, mapped_column

from python_grpc.proto import pzem_004t_pb2


class TelemetryReadingMixin:
    """Shared PZEM-004T electrical reading columns and protobuf conversions."""

    __tablename__ = "telemetry_readings"

    @declared_attr.directive
    @classmethod
    def __table_args__(cls) -> tuple[Index, ...]:
        return (Index("ix_telemetry_device_ts", "device_id", "timestamp_unix_ms"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    device_id: Mapped[str] = mapped_column(String(128), nullable=False)
    device_type: Mapped[str] = mapped_column(String(64), nullable=False)
    timestamp_unix_ms: Mapped[int] = mapped_column(BigInteger, nullable=False)
    voltage: Mapped[float] = mapped_column(Float, nullable=False)
    current: Mapped[float] = mapped_column(Float, nullable=False)
    active_power: Mapped[float] = mapped_column(Float, nullable=False)
    energy: Mapped[float] = mapped_column(Float, nullable=False)
    frequency: Mapped[float] = mapped_column(Float, nullable=False)
    power_factor: Mapped[float] = mapped_column(Float, nullable=False)
    ingested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    @classmethod
    def from_proto(cls, report: pzem_004t_pb2.ReadingReport) -> Self:
        obj = cls()
        obj.device_id = report.device_id
        obj.device_type = report.device_type
        obj.timestamp_unix_ms = report.timestamp_unix_ms
        obj.voltage = report.voltage
        obj.current = report.current
        obj.active_power = report.active_power
        obj.energy = report.energy
        obj.frequency = report.frequency
        obj.power_factor = report.power_factor
        return obj

    def to_proto(self) -> pzem_004t_pb2.ReadingReport:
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


class Base(DeclarativeBase):
    """Default SQLAlchemy declarative base."""


class TelemetryReadingModel(TelemetryReadingMixin, Base):
    """Default persisted PZEM-004T electrical reading."""


class OnsiteBase(DeclarativeBase):
    """Place 1 (onsite-postgres) declarative base for independent migrations."""


class OnsiteTelemetryReadingModel(TelemetryReadingMixin, OnsiteBase):
    """Place 1 persisted PZEM-004T reading with transactional outbox sync state."""

    __table_args__ = (
        Index("ix_telemetry_device_ts", "device_id", "timestamp_unix_ms"),
        Index("ix_onsite_unsynced_id", "synced_at", "id"),
    )

    synced_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, default=None
    )


class ExternalBase(DeclarativeBase):
    """Place 2 (external-postgres) declarative base for independent migrations."""


class ExternalTelemetryReadingModel(TelemetryReadingMixin, ExternalBase):
    """Place 2 persisted PZEM-004T reading."""
