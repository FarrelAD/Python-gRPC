"""Business logic for Central-to-Site user snapshot synchronization."""

from __future__ import annotations

import hmac

from fastapi import HTTPException

from oyivolt_mbem.core.common.auth import UserRecord, can_access_site
from oyivolt_mbem.core.common.user_store import UserStore


async def sync_users_for_building(
    store: UserStore,
    *,
    building_id: str,
    authorization: str | None,
    expected_global: str | None,
    building_tokens: dict[str, str],
) -> list[UserRecord]:
    """Verify internal sync token and return active users permitted on the building."""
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

    all_users = await store.list_users()
    return [
        u
        for u in all_users
        if u.is_active and can_access_site(u, site="site", building_id=building_id)
    ]
