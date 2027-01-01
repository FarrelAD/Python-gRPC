"""Site REST user-sync endpoint (/api/internal/users-sync) for Central."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Header, Query, Request

from oyivolt_mbem.apps.central_service.user_sync import service
from oyivolt_mbem.core.common.auth import UserRecord
from oyivolt_mbem.core.common.user_store import UserStore

router = APIRouter(prefix="/api/internal", tags=["Internal"])


@router.get("/users-sync", response_model=list[UserRecord])
async def sync_users_for_building(
    request: Request,
    building_id: Annotated[str, Query(min_length=1)],
    authorization: Annotated[str | None, Header()] = None,
) -> list[UserRecord]:
    """Return scrypt-hashed user records permitted on a Place 1 building."""
    store: UserStore = request.app.state.user_store
    expected_global: str | None = getattr(
        request.app.state, "internal_sync_token", None
    )
    building_tokens: dict[str, str] = getattr(
        request.app.state, "building_sync_tokens", {}
    )
    return await service.sync_users_for_building(
        store,
        building_id=building_id,
        authorization=authorization,
        expected_global=expected_global,
        building_tokens=building_tokens,
    )
