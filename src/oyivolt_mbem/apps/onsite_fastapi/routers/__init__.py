"""Modular APIRouters for Place 1 On-Site FastAPI."""

from oyivolt_mbem.apps.onsite_fastapi.routers.devices import router as devices_router
from oyivolt_mbem.apps.onsite_fastapi.routers.health import router as health_router
from oyivolt_mbem.apps.onsite_fastapi.routers.telemetry import (
    router as telemetry_router,
)

__all__ = ["devices_router", "health_router", "telemetry_router"]
