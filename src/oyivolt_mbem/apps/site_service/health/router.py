"""Health check probes for Site Service."""

from __future__ import annotations

from fastapi import APIRouter, Request, Response

from oyivolt_mbem.apps.site_service.dependencies import (
    ForwarderDep,
    MqttDep,
    RepoDep,
)
from oyivolt_mbem.apps.site_service.health import service
from oyivolt_mbem.apps.site_service.health.schemas import (
    LivenessResponse,
    ReadinessResponse,
)

router = APIRouter(prefix="/health", tags=["Health"])


@router.get("/live", response_model=LivenessResponse)
async def liveness(response: Response) -> LivenessResponse:
    """Fast process-level liveness probe (no external dependency checks)."""
    response.headers["Cache-Control"] = "no-store"
    return LivenessResponse(status="ok")


@router.get("/ready", response_model=ReadinessResponse)
async def readiness(
    request: Request,
    response: Response,
    repo: RepoDep,
    forwarder: ForwarderDep,
    mqtt_consumer: MqttDep,
) -> ReadinessResponse:
    """Readiness probe: fails (503) on shutdown or DB outage; degrades (200) on MQTT/WAN loss."""
    response.headers["Cache-Control"] = "no-store"
    return await service.check_readiness(
        repo,
        forwarder=forwarder,
        mqtt_consumer=mqtt_consumer,
        shutting_down=getattr(request.app.state, "shutting_down", False),
    )
