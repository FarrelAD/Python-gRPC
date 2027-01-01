"""Business logic for Site device discovery and latest readings."""

from __future__ import annotations

from fastapi import HTTPException

from oyivolt_mbem.apps.site_service.devices.schemas import (
    DeviceSummaryResponse,
    ReadingPayload,
)
from oyivolt_mbem.core.storage import TelemetryRepository


async def list_devices(repo: TelemetryRepository) -> list[DeviceSummaryResponse]:
    """List all locally monitored devices with their latest telemetry reading."""
    latest_reports = await repo.list_devices()
    return [DeviceSummaryResponse.from_proto(r) for r in latest_reports]


async def get_latest_reading(
    repo: TelemetryRepository,
    device_id: str,
) -> ReadingPayload:
    """Return the most recent local reading for a specific device."""
    report = await repo.get_latest_reading(device_id)
    if report is None:
        raise HTTPException(
            status_code=404, detail=f"No readings found for device '{device_id}'"
        )
    return ReadingPayload.from_proto(report)
