"""Place 2 External Service: Embedded gRPC Server + FastAPI Client API for Web/Mobile."""

from __future__ import annotations

import argparse
import asyncio
import logging
import os
from collections.abc import AsyncGenerator, AsyncIterable
from contextlib import asynccontextmanager
from typing import Annotated

import grpc
import uvicorn
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.sse import EventSourceResponse
from grpc_health.v1 import health, health_pb2, health_pb2_grpc

from python_grpc.apps.external_service.config import ExternalSettings, settings
from python_grpc.core.common.config import DEFAULT_GRPC_CHANNEL_OPTIONS
from python_grpc.core.common.interceptors import ServerLoggingAndRecoveryInterceptor
from python_grpc.core.common.schemas import ReadingPayload
from python_grpc.core.common.servicer import DeviceTelemetryServicer
from python_grpc.core.storage import (
    InMemoryTelemetryRepository,
    PostgresTelemetryRepository,
    TelemetryRepository,
)
from python_grpc.proto import pzem_004t_pb2_grpc

logger = logging.getLogger("external_service")


def create_app(app_settings: ExternalSettings | None = None) -> FastAPI:
    """Build the Place 2 External Service FastAPI application with embedded gRPC server."""
    cfg = app_settings or settings

    @asynccontextmanager
    async def lifespan(fastapi_app: FastAPI) -> AsyncGenerator[None]:
        repo: TelemetryRepository = (
            PostgresTelemetryRepository(cfg.database_url)
            if cfg.database_url
            else InMemoryTelemetryRepository()
        )
        servicer = DeviceTelemetryServicer(repository=repo)

        grpc_server = grpc.aio.server(
            interceptors=[ServerLoggingAndRecoveryInterceptor()],
            options=DEFAULT_GRPC_CHANNEL_OPTIONS,
        )
        pzem_004t_pb2_grpc.add_DeviceTelemetryServicer_to_server(servicer, grpc_server)

        health_servicer = health.HealthServicer()
        health_pb2_grpc.add_HealthServicer_to_server(health_servicer, grpc_server)
        service_name = pzem_004t_pb2_grpc.DeviceTelemetryServicer.__name__
        health_servicer.set("", health_pb2.HealthCheckResponse.SERVING)
        health_servicer.set(service_name, health_pb2.HealthCheckResponse.SERVING)

        bind_addr = f"{cfg.grpc_bind_host}:{cfg.grpc_port}"
        bound_port = grpc_server.add_insecure_port(bind_addr)
        await grpc_server.start()
        logger.info(
            "Embedded gRPC Server listening on %s (port=%d)", bind_addr, bound_port
        )

        fastapi_app.state.repo = repo
        fastapi_app.state.servicer = servicer
        fastapi_app.state.grpc_server = grpc_server
        fastapi_app.state.grpc_port = bound_port

        try:
            yield
        finally:
            health_servicer.set("", health_pb2.HealthCheckResponse.NOT_SERVING)
            health_servicer.set(
                service_name, health_pb2.HealthCheckResponse.NOT_SERVING
            )
            await grpc_server.stop(grace=5.0)
            await repo.close()
            logger.info("Embedded gRPC Server stopped.")

    fastapi_app = FastAPI(
        title="PZEM-004T External Client API (Place 2)",
        description="Receives telemetry pushed via gRPC from Place 1 and serves Web/Mobile clients.",
        version="2.0.0",
        lifespan=lifespan,
    )

    @fastapi_app.get("/health/live", tags=["Health"])
    async def liveness() -> dict[str, str]:
        return {"status": "ok"}

    @fastapi_app.get("/health/ready", tags=["Health"])
    async def readiness(request: Request) -> dict[str, object]:
        repo: TelemetryRepository = request.app.state.repo
        db_ok = await repo.ping()
        if not db_ok:
            raise HTTPException(status_code=503, detail="Database unreachable")
        return {
            "status": "ready",
            "database": "ok",
            "grpc_port": request.app.state.grpc_port,
        }

    @fastapi_app.get("/api/telemetry", tags=["Telemetry"])
    async def list_readings(
        request: Request,
        device_id: Annotated[str | None, Query()] = None,
        limit: Annotated[int, Query(ge=1, le=500)] = 50,
    ) -> list[ReadingPayload]:
        repo: TelemetryRepository = request.app.state.repo
        reports = await repo.list_readings(device_id=device_id, limit=limit)
        return [ReadingPayload.from_proto(r) for r in reports]

    @fastapi_app.get(
        "/api/telemetry/live", response_class=EventSourceResponse, tags=["Telemetry"]
    )
    async def stream_live_telemetry(
        request: Request,
        device_id: Annotated[str, Query()] = "*",
    ) -> AsyncIterable[ReadingPayload]:
        servicer: DeviceTelemetryServicer = request.app.state.servicer
        try:
            async for reading in servicer.subscribe(device_id):
                yield ReadingPayload.from_proto(reading)
        except asyncio.CancelledError:
            return

    return fastapi_app


app = create_app()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Place 2 External FastAPI + gRPC Server"
    )
    parser.add_argument("--grpc-host", default=settings.grpc_bind_host)
    parser.add_argument("--grpc-port", type=int, default=settings.grpc_port)
    parser.add_argument("--http-host", default=settings.http_host)
    parser.add_argument("--http-port", type=int, default=settings.http_port)
    parser.add_argument(
        "--log-level",
        default=settings.log_level,
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
    )
    args = parser.parse_args()

    logging.basicConfig(
        level=getattr(logging, args.log_level),
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    os.environ["GRPC_BIND_HOST"] = args.grpc_host
    os.environ["GRPC_PORT"] = str(args.grpc_port)

    uvicorn.run(
        "python_grpc.apps.external_service.app:app",
        host=args.http_host,
        port=args.http_port,
        log_level=args.log_level.lower(),
        reload=False,
    )
