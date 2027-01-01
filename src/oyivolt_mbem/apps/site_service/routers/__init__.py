"""Modular APIRouters for Site Service."""

from oyivolt_mbem.apps.site_service.routers.devices import router as devices_router
from oyivolt_mbem.apps.site_service.routers.health import router as health_router
from oyivolt_mbem.apps.site_service.routers.telemetry import (
    router as telemetry_router,
)

__all__ = ["devices_router", "health_router", "telemetry_router"]
