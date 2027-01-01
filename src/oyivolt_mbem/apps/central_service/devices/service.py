"""Business logic for Central device discovery and latest readings."""

from __future__ import annotations

from fastapi import HTTPException

from oyivolt_mbem.apps.central_service.devices.schemas import (
    DeviceSummaryResponse,
    ReadingPayload,
)
from oyivolt_mbem.core.storage import TelemetryRepository


async def list_devices(
    repo: TelemetryRepository,
    *,
    building_id: str | None = None,
) -> list[DeviceSummaryResponse]:
    """List all monitored devices (optionally filtered by building) with their latest reading."""
    latest_reports = await repo.list_devices(building_id=building_id)
    return [DeviceSummaryResponse.from_proto(r) for r in latest_reports]


async def get_latest_reading(
    repo: TelemetryRepository,
    device_id: str,
    *,
    building_id: str | None = None,
) -> ReadingPayload:
    """Return the most recent reading for a specific device."""
    report = await repo.get_latest_reading(device_id, building_id=building_id)
    if report is None:
        raise HTTPException(
            status_code=404, detail=f"No readings found for device '{device_id}'"
        )
    return ReadingPayload.from_proto(report)
