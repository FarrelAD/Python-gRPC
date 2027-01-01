"""Modular APIRouters for Central Service."""

from oyivolt_mbem.apps.central_service.routers.admin import make_admin_routers
from oyivolt_mbem.apps.central_service.routers.buildings import (
    router as buildings_router,
)
from oyivolt_mbem.apps.central_service.routers.devices import router as devices_router
from oyivolt_mbem.apps.central_service.routers.health import router as health_router
from oyivolt_mbem.apps.central_service.routers.telemetry import (
    router as telemetry_router,
)

__all__ = [
    "buildings_router",
    "devices_router",
    "health_router",
    "make_admin_routers",
    "telemetry_router",
]
