"""Pydantic DTOs for Central admin user management."""

from __future__ import annotations

from pydantic import BaseModel, Field

from oyivolt_mbem.core.common.auth import UserRole


class UserSummary(BaseModel):
    """Public user representation (without password hash)."""

    username: str
    role: UserRole
    allowed_buildings: list[str]
    is_active: bool


class CreateUserRequest(BaseModel):
    """Request body to create or replace a user account."""

    username: str = Field(min_length=1, max_length=128)
    password: str = Field(min_length=4, max_length=256)
    role: UserRole
    allowed_buildings: list[str] = Field(default_factory=lambda: ["*"])
    is_active: bool = True


class UpdateUserRequest(BaseModel):
    """Request body to update user role, buildings, status, or password."""

    password: str | None = Field(default=None, min_length=4, max_length=256)
    role: UserRole | None = None
    allowed_buildings: list[str] | None = None
    is_active: bool | None = None
