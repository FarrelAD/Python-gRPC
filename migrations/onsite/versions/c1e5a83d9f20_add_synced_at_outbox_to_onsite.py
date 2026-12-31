"""Add synced_at outbox column to Place 1 telemetry_readings.

Revision ID: c1e5a83d9f20
Revises: a7c3e91b4f02
Create Date: 2026-12-31 12:05:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c1e5a83d9f20"
down_revision: str | Sequence[str] | None = "a7c3e91b4f02"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "telemetry_readings",
        sa.Column("synced_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index(
        "ix_onsite_unsynced_id",
        "telemetry_readings",
        ["synced_at", "id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_onsite_unsynced_id", table_name="telemetry_readings")
    op.drop_column("telemetry_readings", "synced_at")
