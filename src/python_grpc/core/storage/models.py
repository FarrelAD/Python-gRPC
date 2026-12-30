"""SQLAlchemy ORM models for telemetry persistence."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import BigInteger, DateTime, Float, Index, String, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from python_grpc.proto import pzem_004t_pb2


class Base(DeclarativeBase):
    """SQLAlchemy declarative base for telemetry models."""


class TelemetryReadingModel(Base):
    """Persisted PZEM-004T electrical reading."""

    __tablename__ = "telemetry_readings"
    __table_args__ = (
        Index("ix_telemetry_device_ts", "device_id", "timestamp_unix_ms"),
    )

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
    def from_proto(cls, report: pzem_004t_pb2.ReadingReport) -> TelemetryReadingModel:
        return cls(
            device_id=report.device_id,
            device_type=report.device_type,
            timestamp_unix_ms=report.timestamp_unix_ms,
            voltage=report.voltage,
            current=report.current,
            active_power=report.active_power,
            energy=report.energy,
            frequency=report.frequency,
            power_factor=report.power_factor,
        )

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
