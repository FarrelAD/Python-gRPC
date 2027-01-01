"""Shared SQLAlchemy ORM mixin and default telemetry model."""

from __future__ import annotations

from datetime import datetime
from typing import Self

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    Float,
    Index,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, declared_attr, mapped_column

from oyivolt_mbem.proto import pzem_004t_pb2


class TelemetryReadingMixin:
    """Shared PZEM-004T electrical reading columns and protobuf conversions."""

    __tablename__ = "telemetry_readings"

    @declared_attr.directive
    @classmethod
    def __table_args__(cls) -> tuple[Index, ...]:
        return (
            Index("ix_telemetry_device_ts", "device_id", "timestamp_unix_ms"),
            Index(
                "ix_telemetry_building_device_ts",
                "building_id",
                "device_id",
                "timestamp_unix_ms",
            ),
        )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    building_id: Mapped[str] = mapped_column(
        String(128), nullable=False, server_default="DEFAULT-BUILDING"
    )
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
        obj.building_id = report.building_id or "DEFAULT-BUILDING"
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
            building_id=self.building_id,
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


class UserAccountMixin:
    """Shared user account columns for Place 2 users and Place 1 cached users."""

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(
        String(128), unique=True, nullable=False, index=True
    )
    password_hash: Mapped[str] = mapped_column(String(256), nullable=False)
    role: Mapped[str] = mapped_column(String(32), nullable=False)
    allowed_buildings_json: Mapped[str] = mapped_column(
        Text, nullable=False, default='["*"]'
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class TelemetryReadingModel(TelemetryReadingMixin, Base):
    """Default persisted PZEM-004T electrical reading."""
