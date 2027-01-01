"""Business logic for Central admin user management."""

from __future__ import annotations

from fastapi import HTTPException

from oyivolt_mbem.apps.central_service.admin.schemas import (
    CreateUserRequest,
    UpdateUserRequest,
    UserSummary,
)
from oyivolt_mbem.core.common.auth import (
    AuthenticatedUser,
    UserRecord,
    hash_password,
)
from oyivolt_mbem.core.common.user_store import UserStore


def to_summary(rec: UserRecord) -> UserSummary:
    """Convert an internal UserRecord into a public UserSummary DTO."""
    return UserSummary(
        username=rec.username,
        role=rec.role,
        allowed_buildings=rec.allowed_buildings,
        is_active=rec.is_active,
    )


async def list_users(store: UserStore) -> list[UserSummary]:
    """List all user accounts."""
    return [to_summary(u) for u in await store.list_users()]


async def create_user(store: UserStore, body: CreateUserRequest) -> UserSummary:
    """Create a new user account, rejecting duplicate usernames."""
    username = body.username.strip()
    if await store.get_user(username) is not None:
        raise HTTPException(
            status_code=409,
            detail=f"User '{username}' already exists",
        )
    record = UserRecord(
        username=username,
        password_hash=hash_password(body.password),
        role=body.role,
        allowed_buildings=body.allowed_buildings or ["*"],
        is_active=body.is_active,
    )
    await store.upsert_user(record)
    return to_summary(record)


async def update_user(
    store: UserStore,
    username: str,
    body: UpdateUserRequest,
) -> UserSummary:
    """Update an existing user's role, buildings, status, or password."""
    existing = await store.get_user(username)
    if existing is None:
        raise HTTPException(status_code=404, detail=f"User '{username}' not found")
    updated = UserRecord(
        username=existing.username,
        password_hash=(
            hash_password(body.password)
            if body.password is not None
            else existing.password_hash
        ),
        role=body.role if body.role is not None else existing.role,
        allowed_buildings=(
            body.allowed_buildings
            if body.allowed_buildings is not None
            else existing.allowed_buildings
        ),
        is_active=(
            body.is_active if body.is_active is not None else existing.is_active
        ),
    )
    await store.upsert_user(updated)
    return to_summary(updated)


async def delete_user(
    store: UserStore,
    username: str,
    current_user: AuthenticatedUser,
) -> dict[str, bool]:
    """Delete a user account, preventing self-deletion."""
    if username == current_user.username:
        raise HTTPException(
            status_code=400,
            detail="Cannot delete the currently authenticated admin user",
        )
    deleted = await store.delete_user(username)
    if not deleted:
        raise HTTPException(status_code=404, detail=f"User '{username}' not found")
    return {"deleted": True}
