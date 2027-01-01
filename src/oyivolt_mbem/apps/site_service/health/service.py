"""Business logic for Site Service liveness and readiness probes."""

from __future__ import annotations

import asyncio

from fastapi import HTTPException

from oyivolt_mbem.apps.site_service.health.schemas import ReadinessResponse
from oyivolt_mbem.apps.site_service.sync.grpc_forwarder import GrpcOutboundForwarder
from oyivolt_mbem.core.common.mqtt import AsyncMQTTConsumer
from oyivolt_mbem.core.storage import TelemetryRepository


async def check_readiness(
    repo: TelemetryRepository,
    *,
    forwarder: GrpcOutboundForwarder | None,
    mqtt_consumer: AsyncMQTTConsumer | None,
    shutting_down: bool,
) -> ReadinessResponse:
    """Verify DB connectivity and report MQTT / gRPC forwarder degradation state."""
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
