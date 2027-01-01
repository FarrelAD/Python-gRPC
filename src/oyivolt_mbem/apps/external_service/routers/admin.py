"""Admin user management and Place 1 REST user-sync endpoints for Place 2."""

from __future__ import annotations

import hmac
from collections.abc import Callable
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from pydantic import BaseModel, Field

from oyivolt_mbem.core.common.auth import (
    AuthenticatedUser,
    UserRecord,
    UserRole,
    can_access_site,
    hash_password,
    require_roles,
)
from oyivolt_mbem.core.common.user_store import UserStore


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


def _to_summary(rec: UserRecord) -> UserSummary:
    return UserSummary(
        username=rec.username,
        role=rec.role,
        allowed_buildings=rec.allowed_buildings,
        is_active=rec.is_active,
    )


def make_admin_routers(
    auth_dep: Callable[[str | None, str | None], AuthenticatedUser],
) -> tuple[APIRouter, APIRouter]:
    """Build /api/admin (admin-only) and /api/internal (Place 1 sync) routers."""
    admin_only = [Depends(require_roles(auth_dep, "admin"))]
    admin_router = APIRouter(
        prefix="/api/admin",
        tags=["Admin"],
        dependencies=admin_only,
    )

    @admin_router.get("/users", response_model=list[UserSummary])
    async def list_users(request: Request) -> list[UserSummary]:
        store: UserStore = request.app.state.user_store
        return [_to_summary(u) for u in await store.list_users()]

    @admin_router.post("/users", response_model=UserSummary, status_code=201)
    async def create_user(
        request: Request,
        body: CreateUserRequest,
    ) -> UserSummary:
        store: UserStore = request.app.state.user_store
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
        return _to_summary(record)

    @admin_router.patch("/users/{username}", response_model=UserSummary)
    async def update_user(
        username: str,
        request: Request,
        body: UpdateUserRequest,
    ) -> UserSummary:
        store: UserStore = request.app.state.user_store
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
        return _to_summary(updated)

    @admin_router.delete("/users/{username}")
    async def delete_user(
        username: str,
        request: Request,
        current_user: Annotated[AuthenticatedUser, Depends(auth_dep)],
    ) -> dict[str, bool]:
        if username == current_user.username:
            raise HTTPException(
                status_code=400,
                detail="Cannot delete the currently authenticated admin user",
            )
        store: UserStore = request.app.state.user_store
        deleted = await store.delete_user(username)
        if not deleted:
            raise HTTPException(status_code=404, detail=f"User '{username}' not found")
        return {"deleted": True}

    internal_router = APIRouter(prefix="/api/internal", tags=["Internal"])

    @internal_router.get("/users-sync", response_model=list[UserRecord])
    async def sync_users_for_building(
        request: Request,
        building_id: Annotated[str, Query(min_length=1)],
        authorization: Annotated[str | None, Header()] = None,
    ) -> list[UserRecord]:
        """Return scrypt-hashed user records permitted on a Place 1 building."""
        expected_global: str | None = getattr(
            request.app.state, "internal_sync_token", None
        )
        building_tokens: dict[str, str] = getattr(
            request.app.state, "building_sync_tokens", {}
        )
        expected_for_building = building_tokens.get(building_id) or expected_global

        if expected_for_building:
            token = (
                authorization[7:].strip()
                if authorization and authorization.lower().startswith("bearer ")
                else ""
            )
            if not token or not hmac.compare_digest(token, expected_for_building):
                raise HTTPException(
                    status_code=401,
                    detail="Invalid or missing internal sync token",
                )

        store: UserStore = request.app.state.user_store
        all_users = await store.list_users()
        return [
            u
            for u in all_users
            if u.is_active
            and can_access_site(u, site="place1", building_id=building_id)
        ]

    return admin_router, internal_router
