"""Health check probes for Place 1 On-Site FastAPI."""

from __future__ import annotations

import asyncio

from fastapi import APIRouter, HTTPException, Request, Response

from oyivolt_mbem.apps.onsite_fastapi.dependencies import (
    ForwarderDep,
    MqttDep,
    RepoDep,
)
from oyivolt_mbem.core.common.schemas import LivenessResponse, ReadinessResponse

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
    if getattr(request.app.state, "shutting_down", False):
        raise HTTPException(
            status_code=503,
            detail="Service is shutting down",
            headers={"Cache-Control": "no-store"},
        )

    try:
        db_ok = await asyncio.wait_for(repo.ping(), timeout=2.0)
    except TimeoutError:
        db_ok = False

    if not db_ok:
        raise HTTPException(
            status_code=503,
            detail="Database unreachable",
            headers={"Cache-Control": "no-store"},
        )

    checks: dict[str, str] = {"database": "ok"}
    degraded = False

    if mqtt_consumer is not None:
        checks["mqtt"] = "connected" if mqtt_consumer.is_connected else "disconnected"
        if not mqtt_consumer.is_connected:
            degraded = True

    if forwarder is not None:
        checks["grpc_forwarder"] = "connected" if forwarder.is_connected else "retrying"
        if not forwarder.is_connected:
            degraded = True

    return ReadinessResponse(
        status="degraded" if degraded else "ready",
        checks=checks,
    )
