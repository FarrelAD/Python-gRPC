"""Health check probes for Place 2 External Service."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from python_grpc.apps.external_service.dependencies import GrpcPortDep, RepoDep

router = APIRouter(prefix="/health", tags=["Health"])


@router.get("/live")
async def liveness() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/ready")
async def readiness(repo: RepoDep, grpc_port: GrpcPortDep) -> dict[str, object]:
    if not await repo.ping():
        raise HTTPException(status_code=503, detail="Database unreachable")
    return {
        "status": "ready",
        "database": "ok",
        "grpc_port": grpc_port,
    }
