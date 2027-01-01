"""SQLAlchemy ORM models for Place 1 (onsite-postgres)."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, Index
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from oyivolt_mbem.core.storage.models import TelemetryReadingMixin, UserAccountMixin


class OnsiteBase(DeclarativeBase):
    """Place 1 (onsite-postgres) declarative base for independent migrations."""


class OnsiteTelemetryReadingModel(TelemetryReadingMixin, OnsiteBase):
    """Place 1 persisted PZEM-004T reading with transactional outbox sync state."""

    __table_args__ = (
        Index("ix_telemetry_device_ts", "device_id", "timestamp_unix_ms"),
        Index(
            "ix_telemetry_building_device_ts",
            "building_id",
            "device_id",
            "timestamp_unix_ms",
        ),
        Index("ix_onsite_unsynced_id", "synced_at", "id"),
    )

    synced_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, default=None
    )


class OnsiteUserCacheModel(UserAccountMixin, OnsiteBase):
    """Place 1 locally cached user snapshot synced from Place 2 for offline-resilient login."""

    __tablename__ = "users_cache"
