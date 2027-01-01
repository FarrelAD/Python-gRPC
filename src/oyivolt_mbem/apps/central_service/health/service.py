"""Business logic for Central Service liveness and readiness probes."""

from __future__ import annotations

import asyncio

from fastapi import HTTPException

from oyivolt_mbem.apps.central_service.health.schemas import ReadinessResponse
from oyivolt_mbem.core.storage import TelemetryRepository


async def check_readiness(
    repo: TelemetryRepository,
    *,
    shutting_down: bool,
    grpc_serving: bool,
) -> ReadinessResponse:
    """Verify PostgreSQL connectivity and embedded gRPC server serving state."""
    if shutting_down:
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

    if not grpc_serving:
        raise HTTPException(
            status_code=503,
            detail="Embedded gRPC server not serving",
            headers={"Cache-Control": "no-store"},
        )

    return ReadinessResponse(
        status="ready",
        checks={"database": "ok", "grpc_server": "serving"},
    )
