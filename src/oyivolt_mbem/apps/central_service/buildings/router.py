"""Multi-building fleet aggregation and downlink command endpoints for Central."""

from __future__ import annotations

from fastapi import APIRouter

from oyivolt_mbem.apps.central_service.buildings import service
from oyivolt_mbem.apps.central_service.buildings.schemas import (
    BuildingCommandRequest,
    BuildingCommandResponse,
    BuildingSummaryResponse,
    TelemetrySummaryResponse,
)
from oyivolt_mbem.apps.central_service.dependencies import RepoDep, ServicerDep

router = APIRouter(prefix="/api/buildings", tags=["Buildings"])


@router.get("")
async def list_buildings(
    repo: RepoDep,
    servicer: ServicerDep,
) -> list[BuildingSummaryResponse]:
    """List all monitored buildings with aggregated power, energy, and live stream status."""
    return await service.list_buildings(repo, servicer)


@router.get("/{building_id}/summary")
async def get_building_summary(
    building_id: str,
    repo: RepoDep,
) -> TelemetrySummaryResponse:
    """Return aggregated electrical stats for a specific building."""
    return await service.get_building_summary(repo, building_id)


@router.post("/{building_id}/commands")
async def dispatch_building_command(
    building_id: str,
    body: BuildingCommandRequest,
    servicer: ServicerDep,
) -> BuildingCommandResponse:
    """Dispatch a downlink command to a connected building over gRPC BuildingControl."""
    return await service.dispatch_building_command(servicer, building_id, body)


@router.get("/{building_id}/commands/{command_id}")
async def get_command_status(
    building_id: str,
    command_id: str,
    servicer: ServicerDep,
) -> BuildingCommandResponse:
    """Check the delivery/acknowledgment status of a dispatched downlink command."""
    return service.get_command_status(servicer, building_id, command_id)
