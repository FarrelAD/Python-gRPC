"""Business logic for Central multi-building fleet aggregation and commands."""

from __future__ import annotations

from fastapi import HTTPException

from oyivolt_mbem.apps.central_service.buildings.schemas import (
    BuildingCommandRequest,
    BuildingCommandResponse,
    BuildingSummaryResponse,
    TelemetrySummaryResponse,
)
from oyivolt_mbem.core.common.servicer import DeviceTelemetryServicer
from oyivolt_mbem.core.storage import TelemetryRepository


async def list_buildings(
    repo: TelemetryRepository,
    servicer: DeviceTelemetryServicer,
) -> list[BuildingSummaryResponse]:
    """List all monitored buildings with aggregated power, energy, and live stream status."""
    buildings = await repo.list_buildings()
    seen = {b.building_id for b in buildings}
    enriched = [
        b.model_copy(
            update={"is_streaming": servicer.is_building_streaming(b.building_id)}
        )
        for b in buildings
    ]
    for b_id in sorted(servicer.active_building_ids() - seen):
        enriched.append(
            BuildingSummaryResponse(
                building_id=b_id,
                device_count=0,
                reading_count=0,
                latest_timestamp_ms=0,
                total_active_power_w=0.0,
                total_energy_kwh=0.0,
                avg_power_factor=0.0,
                is_streaming=True,
            )
        )
    return enriched


async def get_building_summary(
    repo: TelemetryRepository,
    building_id: str,
) -> TelemetrySummaryResponse:
    """Return aggregated electrical stats for a specific building."""
    return await repo.get_summary(building_id=building_id)


async def dispatch_building_command(
    servicer: DeviceTelemetryServicer,
    building_id: str,
    body: BuildingCommandRequest,
) -> BuildingCommandResponse:
    """Dispatch a downlink command to a connected building over gRPC BuildingControl."""
    return await servicer.dispatch_command(
        building_id=building_id,
        command_type=body.command_type,
        payload=body.payload,
    )


def get_command_status(
    servicer: DeviceTelemetryServicer,
    building_id: str,
    command_id: str,
) -> BuildingCommandResponse:
    """Check the delivery/acknowledgment status of a dispatched downlink command."""
    status = servicer.get_command_status(command_id)
    if status is None or status.building_id != building_id:
        raise HTTPException(
            status_code=404,
            detail=f"Command '{command_id}' not found for building '{building_id}'",
        )
    return status
