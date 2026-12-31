"""Add building_id column and index to Place 2 telemetry_readings.

Revision ID: e3a9b21d5c42
Revises: b8d4f02c5e13
Create Date: 2027-01-01 00:15:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "e3a9b21d5c42"
down_revision: str | Sequence[str] | None = "b8d4f02c5e13"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "telemetry_readings",
        sa.Column(
            "building_id",
            sa.String(length=128),
            server_default="DEFAULT-BUILDING",
            nullable=False,
        ),
    )
    op.create_index(
        "ix_telemetry_building_device_ts",
        "telemetry_readings",
        ["building_id", "device_id", "timestamp_unix_ms"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_telemetry_building_device_ts", table_name="telemetry_readings")
    op.drop_column("telemetry_readings", "building_id")
