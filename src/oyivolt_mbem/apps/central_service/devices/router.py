"""Device discovery and latest-reading endpoints for Central Service."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query

from oyivolt_mbem.apps.central_service.dependencies import RepoDep
from oyivolt_mbem.apps.central_service.devices import service
from oyivolt_mbem.apps.central_service.devices.schemas import (
    DeviceSummaryResponse,
    ReadingPayload,
)

router = APIRouter(prefix="/api/devices", tags=["Devices"])


@router.get("")
async def list_devices(
    repo: RepoDep,
    building_id: Annotated[str | None, Query()] = None,
) -> list[DeviceSummaryResponse]:
    """List all monitored devices (optionally filtered by building) with their latest reading."""
    return await service.list_devices(repo, building_id=building_id)


@router.get("/{device_id}/latest")
async def get_latest_reading(
    device_id: str,
    repo: RepoDep,
    building_id: Annotated[str | None, Query()] = None,
) -> ReadingPayload:
    """Return the most recent reading for a specific device."""
    return await service.get_latest_reading(repo, device_id, building_id=building_id)
