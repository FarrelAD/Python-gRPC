"""Authentication endpoints (/api/auth/*) for Central Service."""

from __future__ import annotations

from collections.abc import Callable

from fastapi import APIRouter
from slowapi import Limiter  # type: ignore[import-untyped]

from oyivolt_mbem.core.common.auth import AuthenticatedUser
from oyivolt_mbem.core.common.auth_router import make_auth_router


def make_central_auth_router(
    *,
    auth_dep: Callable[[str | None, str | None], AuthenticatedUser],
    limiter: Limiter | None = None,
) -> APIRouter:
    """Create the /api/auth router bound to the Central site context."""
    return make_auth_router(auth_dep=auth_dep, site="central", limiter=limiter)
