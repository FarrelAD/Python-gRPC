"""SQLAlchemy ORM models for Central Service (central-postgres)."""

from __future__ import annotations

from sqlalchemy.orm import DeclarativeBase

from oyivolt_mbem.core.storage.models import TelemetryReadingMixin, UserAccountMixin


class CentralBase(DeclarativeBase):
    """Central (central-postgres) declarative base for independent migrations."""


class CentralTelemetryReadingModel(TelemetryReadingMixin, CentralBase):
    """Central persisted PZEM-004T electrical reading."""


class CentralUserModel(UserAccountMixin, CentralBase):
    """Central authoritative user account for RBAC and Site sync."""

    __tablename__ = "users"
