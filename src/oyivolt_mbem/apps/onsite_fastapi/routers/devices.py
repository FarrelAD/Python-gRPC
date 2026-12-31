"""Device discovery and latest-reading endpoints for Place 1 On-Site FastAPI."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from oyivolt_mbem.apps.onsite_fastapi.dependencies import RepoDep
from oyivolt_mbem.core.common.schemas import DeviceSummaryResponse, ReadingPayload

router = APIRouter(prefix="/api/devices", tags=["Devices"])


@router.get("")
async def list_devices(repo: RepoDep) -> list[DeviceSummaryResponse]:
    """List all locally monitored devices with their latest telemetry reading."""
    latest_reports = await repo.list_devices()
    return [DeviceSummaryResponse.from_proto(r) for r in latest_reports]


@router.get("/{device_id}/latest")
async def get_latest_reading(device_id: str, repo: RepoDep) -> ReadingPayload:
    """Return the most recent local reading for a specific device."""
    report = await repo.get_latest_reading(device_id)
    if report is None:
        raise HTTPException(
            status_code=404, detail=f"No readings found for device '{device_id}'"
        )
    return ReadingPayload.from_proto(report)
