"""Device discovery and latest-reading endpoints for Place 2 External Service."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, HTTPException, Query

from oyivolt_mbem.apps.external_service.dependencies import RepoDep
from oyivolt_mbem.core.common.schemas import DeviceSummaryResponse, ReadingPayload

router = APIRouter(prefix="/api/devices", tags=["Devices"])


@router.get("")
async def list_devices(
    repo: RepoDep,
    building_id: Annotated[str | None, Query()] = None,
) -> list[DeviceSummaryResponse]:
    """List all monitored devices (optionally filtered by building) with their latest reading."""
    latest_reports = await repo.list_devices(building_id=building_id)
    return [DeviceSummaryResponse.from_proto(r) for r in latest_reports]


@router.get("/{device_id}/latest")
async def get_latest_reading(
    device_id: str,
    repo: RepoDep,
    building_id: Annotated[str | None, Query()] = None,
) -> ReadingPayload:
    """Return the most recent reading for a specific device."""
    report = await repo.get_latest_reading(device_id, building_id=building_id)
    if report is None:
        raise HTTPException(
            status_code=404, detail=f"No readings found for device '{device_id}'"
        )
    return ReadingPayload.from_proto(report)
