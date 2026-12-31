"""Modular APIRouters for Place 2 External Service."""

from python_grpc.apps.external_service.routers.buildings import (
    router as buildings_router,
)
from python_grpc.apps.external_service.routers.devices import router as devices_router
from python_grpc.apps.external_service.routers.health import router as health_router
from python_grpc.apps.external_service.routers.telemetry import (
    router as telemetry_router,
)

__all__ = [
    "buildings_router",
    "devices_router",
    "health_router",
    "telemetry_router",
]
