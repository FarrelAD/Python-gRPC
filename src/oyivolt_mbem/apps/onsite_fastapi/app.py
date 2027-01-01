"""Place 1 On-Site FastAPI Server: MQTT ingestion, local PostgreSQL, LAN SSE, and outbound gRPC push."""

from __future__ import annotations

import argparse
import asyncio
import logging
import os
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

import uvicorn
from asgi_correlation_id import CorrelationIdMiddleware  # type: ignore[import-untyped]
from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from oyivolt_mbem.apps.onsite_fastapi.config import OnsiteSettings, settings
from oyivolt_mbem.apps.onsite_fastapi.grpc_forwarder import GrpcOutboundForwarder
from oyivolt_mbem.apps.onsite_fastapi.hub import ingest_reading
from oyivolt_mbem.apps.onsite_fastapi.models import OnsiteUserCacheModel
from oyivolt_mbem.apps.onsite_fastapi.repository import OnsitePostgresRepository
from oyivolt_mbem.apps.onsite_fastapi.routers import (
    devices_router,
    health_router,
    telemetry_router,
)
from oyivolt_mbem.apps.onsite_fastapi.scheduler import create_onsite_scheduler
from oyivolt_mbem.apps.onsite_fastapi.user_sync import (
    OnsiteUserSyncWorker,
    derive_external_http_url,
)
from oyivolt_mbem.core.common.auth import make_api_auth_dependency
from oyivolt_mbem.core.common.auth_router import make_auth_router
from oyivolt_mbem.core.common.errors import register_exception_handlers
from oyivolt_mbem.core.common.mqtt import AsyncMQTTConsumer
from oyivolt_mbem.core.common.pubsub import TelemetryPubSubHub
from oyivolt_mbem.core.common.rate_limit import create_limiter, register_rate_limiting
from oyivolt_mbem.core.common.user_store import (
    InMemoryUserStore,
    SqlAlchemyUserStore,
    UserStore,
    bootstrap_admin_user,
)
from oyivolt_mbem.core.storage import (
    InMemoryTelemetryRepository,
    TelemetryRepository,
)

logger = logging.getLogger("onsite_fastapi")


def create_app(app_settings: OnsiteSettings | None = None) -> FastAPI:
    """Build the Place 1 On-Site FastAPI application."""
    cfg = app_settings or settings

    @asynccontextmanager
    async def lifespan(fastapi_app: FastAPI) -> AsyncGenerator[None]:
        repo: TelemetryRepository = (
            OnsitePostgresRepository(cfg.database_url)
            if cfg.database_url
            else InMemoryTelemetryRepository()
        )
        user_store: UserStore = (
            SqlAlchemyUserStore(cfg.database_url, OnsiteUserCacheModel)
            if cfg.database_url
            else InMemoryUserStore()
        )
        await bootstrap_admin_user(
            user_store,
            username=cfg.auth_admin_username,
            password=cfg.auth_admin_password,
        )
        hub = TelemetryPubSubHub()
        forwarder: GrpcOutboundForwarder | None = (
            GrpcOutboundForwarder(
                cfg.external_grpc_target,
                building_id=cfg.building_id,
                repository=repo,
                tls_enabled=cfg.external_grpc_tls,
                ca_cert_path=cfg.external_grpc_ca_cert,
                auth_token=cfg.external_grpc_auth_token,
                queue_size=cfg.grpc_forward_queue_size,
                outbox_batch_size=cfg.grpc_outbox_batch_size,
            )
            if cfg.external_grpc_target
            else None
        )
        if forwarder is not None:
            await forwarder.start()

        mqtt_consumer: AsyncMQTTConsumer | None = None
        if cfg.mqtt_broker_host:
            mqtt_consumer = AsyncMQTTConsumer(
                on_reading=lambda r: ingest_reading(
                    repo, forwarder, hub, r, building_id=cfg.building_id
                ),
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

        sync_url = derive_external_http_url(
            cfg.external_http_url,
            cfg.external_grpc_target,
            tls_enabled=cfg.external_grpc_tls,
        )
        user_sync: OnsiteUserSyncWorker | None = (
            OnsiteUserSyncWorker(
                external_http_url=sync_url,
                building_id=cfg.building_id,
                user_store=user_store,
                auth_token=cfg.external_grpc_auth_token,
                ca_cert_path=cfg.external_grpc_ca_cert,
                interval_s=cfg.user_sync_interval_s,
            )
            if sync_url and cfg.auth_jwt_secret
            else None
        )
        if user_sync is not None:
            await user_sync.open()

        scheduler = create_onsite_scheduler(
            user_sync=user_sync,
            user_sync_interval_s=cfg.user_sync_interval_s,
            forwarder=forwarder,
            outbox_catchup_interval_s=cfg.grpc_outbox_catchup_interval_s,
        )
        scheduler.start()

        fastapi_app.state.repo = repo
        fastapi_app.state.user_store = user_store
        fastapi_app.state.jwt_secret = cfg.auth_jwt_secret
        fastapi_app.state.api_auth_token = cfg.api_auth_token
        fastapi_app.state.auth_token_ttl_s = cfg.auth_token_ttl_s
        fastapi_app.state.hub = hub
        fastapi_app.state.forwarder = forwarder
        fastapi_app.state.mqtt_consumer = mqtt_consumer
        fastapi_app.state.scheduler = scheduler
        fastapi_app.state.building_id = cfg.building_id
        fastapi_app.state.shutting_down = False

        try:
            yield
        finally:
            fastapi_app.state.shutting_down = True
            await scheduler.shutdown(wait=False)
            if mqtt_consumer is not None:
                mqtt_consumer.stop()
            if user_sync is not None:
                await user_sync.close()
            if forwarder is not None:
                await forwarder.stop()
            await user_store.close()
            await repo.close()

    fastapi_app = FastAPI(
        title="PZEM-004T On-Site FastAPI Server (Place 1)",
        description="Local building backend: ingests MQTT, persists to PostgreSQL, serves LAN SSE, and pushes outbound over gRPC.",
        version="2.0.0",
        lifespan=lifespan,
    )
    fastapi_app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    fastapi_app.add_middleware(CorrelationIdMiddleware)
    limiter = create_limiter()
    register_exception_handlers(fastapi_app)
    register_rate_limiting(fastapi_app, limiter)
    auth_dep = make_api_auth_dependency(
        cfg.api_auth_token,
        jwt_secret=cfg.auth_jwt_secret,
        site="place1",
        building_id=cfg.building_id,
    )
    auth_deps = [Depends(auth_dep)]
    fastapi_app.include_router(health_router)
    fastapi_app.include_router(
        make_auth_router(
            auth_dep=auth_dep,
            site="place1",
            building_id=cfg.building_id,
            limiter=limiter,
        )
    )
    fastapi_app.include_router(devices_router, dependencies=auth_deps)
    fastapi_app.include_router(telemetry_router, dependencies=auth_deps)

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
        "oyivolt_mbem.apps.onsite_fastapi.app:app",
        host=args.host,
        port=args.port,
        log_level=args.log_level.lower(),
        reload=False,
    )
