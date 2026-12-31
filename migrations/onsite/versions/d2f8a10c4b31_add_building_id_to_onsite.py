"""Add building_id column and index to Place 1 telemetry_readings.

Revision ID: d2f8a10c4b31
Revises: c1e5a83d9f20
Create Date: 2027-01-01 00:15:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "d2f8a10c4b31"
down_revision: str | Sequence[str] | None = "c1e5a83d9f20"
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
