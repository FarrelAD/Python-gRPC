"""Health check probes for Place 1 On-Site FastAPI."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from python_grpc.apps.onsite_fastapi.dependencies import (
    ForwarderDep,
    MqttDep,
    RepoDep,
)

router = APIRouter(prefix="/health", tags=["Health"])


@router.get("/live")
async def liveness() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/ready")
async def readiness(
    repo: RepoDep,
    forwarder: ForwarderDep,
    mqtt_consumer: MqttDep,
) -> dict[str, object]:
    if not await repo.ping():
        raise HTTPException(status_code=503, detail="Database unreachable")
    return {
        "status": "ready",
        "database": "ok",
        "mqtt_connected": mqtt_consumer.is_connected if mqtt_consumer else None,
        "grpc_forwarder_target": forwarder.target if forwarder else None,
        "grpc_connected": forwarder.is_connected if forwarder else None,
    }
