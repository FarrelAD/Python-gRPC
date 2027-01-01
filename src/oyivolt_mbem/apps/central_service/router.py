"""Master APIRouter aggregating all Central Service feature module routers."""

from __future__ import annotations

from collections.abc import Callable

from fastapi import APIRouter, Depends
from slowapi import Limiter  # type: ignore[import-untyped]

from oyivolt_mbem.apps.central_service.admin import make_admin_router
from oyivolt_mbem.apps.central_service.auth import make_central_auth_router
from oyivolt_mbem.apps.central_service.buildings import router as buildings_router
from oyivolt_mbem.apps.central_service.devices import router as devices_router
from oyivolt_mbem.apps.central_service.health import router as health_router
from oyivolt_mbem.apps.central_service.telemetry import router as telemetry_router
from oyivolt_mbem.apps.central_service.user_sync import router as user_sync_router
from oyivolt_mbem.core.common.auth import AuthenticatedUser


def build_central_router(
    auth_dep: Callable[[str | None, str | None], AuthenticatedUser],
    limiter: Limiter,
) -> APIRouter:
    """Assemble all Central HTTP routers with consistent authentication guards."""
    root = APIRouter()
    auth_deps = [Depends(auth_dep)]

    root.include_router(health_router)
    root.include_router(make_central_auth_router(auth_dep=auth_dep, limiter=limiter))
    root.include_router(make_admin_router(auth_dep))
    root.include_router(user_sync_router)
    root.include_router(buildings_router, dependencies=auth_deps)
    root.include_router(devices_router, dependencies=auth_deps)
    root.include_router(telemetry_router, dependencies=auth_deps)
    return root
