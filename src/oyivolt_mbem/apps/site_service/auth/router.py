"""Authentication endpoints (/api/auth/*) for Site Service."""

from __future__ import annotations

from collections.abc import Callable

from fastapi import APIRouter
from slowapi import Limiter  # type: ignore[import-untyped]

from oyivolt_mbem.core.common.auth import AuthenticatedUser
from oyivolt_mbem.core.common.auth_router import make_auth_router


def make_site_auth_router(
    *,
    auth_dep: Callable[[str | None, str | None], AuthenticatedUser],
    building_id: str,
    limiter: Limiter | None = None,
) -> APIRouter:
    """Create the /api/auth router bound to the Site building context."""
    return make_auth_router(
        auth_dep=auth_dep,
        site="site",
        building_id=building_id,
        limiter=limiter,
    )
