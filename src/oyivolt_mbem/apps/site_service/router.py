"""Master APIRouter aggregating all Site Service feature module routers."""

from __future__ import annotations

from collections.abc import Callable

from fastapi import APIRouter, Depends
from slowapi import Limiter  # type: ignore[import-untyped]

from oyivolt_mbem.apps.site_service.auth import make_site_auth_router
from oyivolt_mbem.apps.site_service.devices import router as devices_router
from oyivolt_mbem.apps.site_service.health import router as health_router
from oyivolt_mbem.apps.site_service.telemetry import router as telemetry_router
from oyivolt_mbem.core.common.auth import AuthenticatedUser


def build_site_router(
    auth_dep: Callable[[str | None, str | None], AuthenticatedUser],
    *,
    building_id: str,
    limiter: Limiter,
) -> APIRouter:
    """Assemble all Site HTTP routers with consistent authentication guards."""
    root = APIRouter()
    auth_deps = [Depends(auth_dep)]

    root.include_router(health_router)
    root.include_router(
        make_site_auth_router(
            auth_dep=auth_dep,
            building_id=building_id,
            limiter=limiter,
        )
    )
    root.include_router(devices_router, dependencies=auth_deps)
    root.include_router(telemetry_router, dependencies=auth_deps)
    return root
