"""Add users_cache table for Place 1 offline-resilient RBAC login.

Revision ID: e5c2d34f7a65
Revises: d2f8a10c4b31
Create Date: 2027-01-01 11:15:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "e5c2d34f7a65"
down_revision: str | Sequence[str] | None = "d2f8a10c4b31"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "users_cache",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("username", sa.String(length=128), nullable=False),
        sa.Column("password_hash", sa.String(length=256), nullable=False),
        sa.Column("role", sa.String(length=32), nullable=False),
        sa.Column(
            "allowed_buildings_json",
            sa.Text(),
            server_default='["*"]',
            nullable=False,
        ),
        sa.Column(
            "is_active",
            sa.Boolean(),
            server_default=sa.true(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_users_cache_username", "users_cache", ["username"], unique=True)


def downgrade() -> None:
    op.drop_index("ix_users_cache_username", table_name="users_cache")
    op.drop_table("users_cache")
