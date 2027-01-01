"""Device discovery and latest-reading endpoints for Site Service."""

from __future__ import annotations

from fastapi import APIRouter

from oyivolt_mbem.apps.site_service.dependencies import RepoDep
from oyivolt_mbem.apps.site_service.devices import service
from oyivolt_mbem.apps.site_service.devices.schemas import (
    DeviceSummaryResponse,
    ReadingPayload,
)

router = APIRouter(prefix="/api/devices", tags=["Devices"])


@router.get("")
async def list_devices(repo: RepoDep) -> list[DeviceSummaryResponse]:
    """List all locally monitored devices with their latest telemetry reading."""
    return await service.list_devices(repo)


@router.get("/{device_id}/latest")
async def get_latest_reading(device_id: str, repo: RepoDep) -> ReadingPayload:
    """Return the most recent local reading for a specific device."""
    return await service.get_latest_reading(repo, device_id)
