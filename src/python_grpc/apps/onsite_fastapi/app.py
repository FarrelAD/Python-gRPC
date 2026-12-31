"""Place 1 On-Site FastAPI Server: MQTT ingestion, local PostgreSQL, LAN SSE, and outbound gRPC push."""

from __future__ import annotations

import argparse
import asyncio
import logging
import os
import time
from collections import defaultdict
from collections.abc import AsyncGenerator, AsyncIterable
from contextlib import asynccontextmanager
from typing import Annotated

import uvicorn
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.sse import EventSourceResponse

from python_grpc.apps.onsite_fastapi.config import OnsiteSettings, settings
from python_grpc.apps.onsite_fastapi.grpc_forwarder import GrpcOutboundForwarder
from python_grpc.core.common.mqtt import AsyncMQTTConsumer
from python_grpc.core.common.schemas import AckResponse, ReadingPayload
from python_grpc.core.storage import (
    InMemoryTelemetryRepository,
    PostgresTelemetryRepository,
    TelemetryRepository,
)
from python_grpc.proto import pzem_004t_pb2

logger = logging.getLogger("onsite_fastapi")


class _LocalPubSubHub:
    """Lightweight in-memory Pub/Sub hub for Place 1 local LAN SSE monitoring."""

    def __init__(self) -> None:
        self._subscribers: dict[
            str, set[asyncio.Queue[pzem_004t_pb2.ReadingReport]]
        ] = defaultdict(set)

    def broadcast(self, report: pzem_004t_pb2.ReadingReport) -> None:
        targets = self._subscribers.get(
            report.device_id, set()
        ) | self._subscribers.get("*", set())
        for q in targets:
            try:
                q.put_nowait(report)
            except asyncio.QueueFull:
                logger.warning(
                    "Local SSE subscriber queue full for %s", report.device_id
                )

    async def subscribe(
        self, device_id: str = "*"
    ) -> AsyncGenerator[pzem_004t_pb2.ReadingReport]:
        target = device_id or "*"
        q: asyncio.Queue[pzem_004t_pb2.ReadingReport] = asyncio.Queue(maxsize=100)
        self._subscribers[target].add(q)
        try:
            while True:
                yield await q.get()
        except asyncio.CancelledError:
            return
        finally:
            self._subscribers[target].discard(q)
            if not self._subscribers[target]:
                self._subscribers.pop(target, None)


async def _ingest_reading(
    repo: TelemetryRepository,
    forwarder: GrpcOutboundForwarder | None,
    hub: _LocalPubSubHub,
    report: pzem_004t_pb2.ReadingReport,
) -> pzem_004t_pb2.Ack:
    stored_id = await repo.save_reading(report)
    hub.broadcast(report)
    if forwarder is not None:
        forwarder.enqueue(report)
    return pzem_004t_pb2.Ack(
        success=True,
        message=f"stored reading #{stored_id} from {report.device_id}",
        received_at_unix_ms=int(time.time() * 1000),
    )


def create_app(app_settings: OnsiteSettings | None = None) -> FastAPI:
    """Build the Place 1 On-Site FastAPI application."""
    cfg = app_settings or settings

    @asynccontextmanager
    async def lifespan(fastapi_app: FastAPI) -> AsyncGenerator[None]:
        repo: TelemetryRepository = (
            PostgresTelemetryRepository(cfg.database_url)
            if cfg.database_url
            else InMemoryTelemetryRepository()
        )
        hub = _LocalPubSubHub()
        forwarder: GrpcOutboundForwarder | None = (
            GrpcOutboundForwarder(
                cfg.external_grpc_target,
                tls_enabled=cfg.external_grpc_tls,
                ca_cert_path=cfg.external_grpc_ca_cert,
                queue_size=cfg.grpc_forward_queue_size,
            )
            if cfg.external_grpc_target
            else None
        )
        if forwarder is not None:
            await forwarder.start()

        mqtt_consumer: AsyncMQTTConsumer | None = None
        if cfg.mqtt_broker_host:
            mqtt_consumer = AsyncMQTTConsumer(
                on_reading=lambda r: _ingest_reading(repo, forwarder, hub, r),
                broker_host=cfg.mqtt_broker_host,
                broker_port=cfg.mqtt_broker_port,
                topic=cfg.mqtt_topic,
                loop=asyncio.get_running_loop(),
                username=cfg.mqtt_username,
                password=cfg.mqtt_password,
                tls_enabled=cfg.mqtt_tls_enabled,
                ca_cert_path=cfg.mqtt_ca_cert_path,
                tls_insecure=cfg.mqtt_tls_insecure,
            )
            mqtt_consumer.start()

        fastapi_app.state.repo = repo
        fastapi_app.state.hub = hub
        fastapi_app.state.forwarder = forwarder
        fastapi_app.state.mqtt_consumer = mqtt_consumer

        try:
            yield
        finally:
            if mqtt_consumer is not None:
                mqtt_consumer.stop()
            if forwarder is not None:
                await forwarder.stop()
            await repo.close()

    fastapi_app = FastAPI(
        title="PZEM-004T On-Site FastAPI Server (Place 1)",
        description="Local building backend: ingests MQTT, persists to PostgreSQL, serves LAN SSE, and pushes outbound over gRPC.",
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
        forwarder: GrpcOutboundForwarder | None = request.app.state.forwarder
        mqtt_consumer: AsyncMQTTConsumer | None = request.app.state.mqtt_consumer
        return {
            "status": "ready",
            "database": "ok",
            "mqtt_connected": mqtt_consumer.is_connected if mqtt_consumer else None,
            "grpc_forwarder_target": forwarder.target if forwarder else None,
            "grpc_connected": forwarder.is_connected if forwarder else None,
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
        hub: _LocalPubSubHub = request.app.state.hub
        async for reading in hub.subscribe(device_id):
            yield ReadingPayload.from_proto(reading)

    @fastapi_app.post("/api/telemetry", tags=["Telemetry"])
    async def report_reading(
        payload: ReadingPayload,
        request: Request,
    ) -> AckResponse:
        repo: TelemetryRepository = request.app.state.repo
        hub: _LocalPubSubHub = request.app.state.hub
        forwarder: GrpcOutboundForwarder | None = request.app.state.forwarder
        ack = await _ingest_reading(repo, forwarder, hub, payload.to_proto())
        return AckResponse(
            success=ack.success,
            message=ack.message,
            received_at_unix_ms=ack.received_at_unix_ms,
        )

    return fastapi_app


app = create_app()


def main() -> None:
    parser = argparse.ArgumentParser(description="Place 1 On-Site FastAPI Server")
    parser.add_argument("--host", default=settings.host)
    parser.add_argument("--port", type=int, default=settings.port)
    parser.add_argument("--mqtt-host", default=settings.mqtt_broker_host)
    parser.add_argument("--mqtt-port", type=int, default=settings.mqtt_broker_port)
    parser.add_argument("--external-grpc-target", default=settings.external_grpc_target)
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
    if args.mqtt_host:
        os.environ["MQTT_BROKER_HOST"] = args.mqtt_host
    os.environ["MQTT_BROKER_PORT"] = str(args.mqtt_port)
    if args.external_grpc_target:
        os.environ["EXTERNAL_GRPC_TARGET"] = args.external_grpc_target

    uvicorn.run(
        "python_grpc.apps.onsite_fastapi.app:app",
        host=args.host,
        port=args.port,
        log_level=args.log_level.lower(),
        reload=False,
    )
