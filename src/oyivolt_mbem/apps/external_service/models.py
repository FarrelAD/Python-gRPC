"""SQLAlchemy ORM models for Place 2 (external-postgres)."""

from __future__ import annotations

from sqlalchemy.orm import DeclarativeBase

from oyivolt_mbem.core.storage.models import TelemetryReadingMixin, UserAccountMixin


class ExternalBase(DeclarativeBase):
    """Place 2 (external-postgres) declarative base for independent migrations."""


class ExternalTelemetryReadingModel(TelemetryReadingMixin, ExternalBase):
    """Place 2 persisted PZEM-004T electrical reading."""


class ExternalUserModel(UserAccountMixin, ExternalBase):
    """Place 2 authoritative user account for RBAC and Place 1 sync."""

    __tablename__ = "users"
