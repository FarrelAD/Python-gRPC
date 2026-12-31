"""Multi-building fleet aggregation and downlink command endpoints for Place 2."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from oyivolt_mbem.apps.external_service.dependencies import RepoDep, ServicerDep
from oyivolt_mbem.core.common.schemas import (
    BuildingCommandRequest,
    BuildingCommandResponse,
    BuildingSummaryResponse,
    TelemetrySummaryResponse,
)

router = APIRouter(prefix="/api/buildings", tags=["Buildings"])


@router.get("")
async def list_buildings(
    repo: RepoDep,
    servicer: ServicerDep,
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


@router.get("/{building_id}/summary")
async def get_building_summary(
    building_id: str,
    repo: RepoDep,
) -> TelemetrySummaryResponse:
    """Return aggregated electrical stats for a specific building."""
    return await repo.get_summary(building_id=building_id)


@router.post("/{building_id}/commands")
async def dispatch_building_command(
    building_id: str,
    body: BuildingCommandRequest,
    servicer: ServicerDep,
) -> BuildingCommandResponse:
    """Dispatch a downlink command to a connected building over gRPC BuildingControl."""
    return await servicer.dispatch_command(
        building_id=building_id,
        command_type=body.command_type,
        payload=body.payload,
    )


@router.get("/{building_id}/commands/{command_id}")
async def get_command_status(
    building_id: str,
    command_id: str,
    servicer: ServicerDep,
) -> BuildingCommandResponse:
    """Check the delivery/acknowledgment status of a dispatched downlink command."""
    status = servicer.get_command_status(command_id)
    if status is None or status.building_id != building_id:
        raise HTTPException(
            status_code=404,
            detail=f"Command '{command_id}' not found for building '{building_id}'",
        )
    return status
