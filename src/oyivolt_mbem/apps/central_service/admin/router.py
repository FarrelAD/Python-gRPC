"""Admin user management endpoints for Central."""

from __future__ import annotations

from collections.abc import Callable
from typing import Annotated

from fastapi import APIRouter, Depends, Request

from oyivolt_mbem.apps.central_service.admin import service
from oyivolt_mbem.apps.central_service.admin.schemas import (
    CreateUserRequest,
    UpdateUserRequest,
    UserSummary,
)
from oyivolt_mbem.core.common.auth import AuthenticatedUser, require_roles
from oyivolt_mbem.core.common.user_store import UserStore


def make_admin_router(
    auth_dep: Callable[[str | None, str | None], AuthenticatedUser],
) -> APIRouter:
    """Build the /api/admin (admin-only) router."""
    admin_only = [Depends(require_roles(auth_dep, "admin"))]
    admin_router = APIRouter(
        prefix="/api/admin",
        tags=["Admin"],
        dependencies=admin_only,
    )

    @admin_router.get("/users", response_model=list[UserSummary])
    async def list_users(request: Request) -> list[UserSummary]:
        store: UserStore = request.app.state.user_store
        return await service.list_users(store)

    @admin_router.post("/users", response_model=UserSummary, status_code=201)
    async def create_user(
        request: Request,
        body: CreateUserRequest,
    ) -> UserSummary:
        store: UserStore = request.app.state.user_store
        return await service.create_user(store, body)

    @admin_router.patch("/users/{username}", response_model=UserSummary)
    async def update_user(
        username: str,
        request: Request,
        body: UpdateUserRequest,
    ) -> UserSummary:
        store: UserStore = request.app.state.user_store
        return await service.update_user(store, username, body)

    @admin_router.delete("/users/{username}")
    async def delete_user(
        username: str,
        request: Request,
        current_user: Annotated[AuthenticatedUser, Depends(auth_dep)],
    ) -> dict[str, bool]:
        store: UserStore = request.app.state.user_store
        return await service.delete_user(store, username, current_user)

    return admin_router
