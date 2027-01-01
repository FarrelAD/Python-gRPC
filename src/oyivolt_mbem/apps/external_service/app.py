"""Place 2 External Service: Embedded gRPC Server + FastAPI Client API for Web/Mobile."""

from __future__ import annotations

import argparse
import logging
import os
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

import grpc
import uvicorn
from asgi_correlation_id import CorrelationIdMiddleware  # type: ignore[import-untyped]
from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from grpc_health.v1 import health, health_pb2, health_pb2_grpc

from oyivolt_mbem.apps.external_service.config import ExternalSettings, settings
from oyivolt_mbem.apps.external_service.models import ExternalUserModel
from oyivolt_mbem.apps.external_service.repository import ExternalPostgresRepository
from oyivolt_mbem.apps.external_service.routers import (
    buildings_router,
    devices_router,
    health_router,
    make_admin_routers,
    telemetry_router,
)
from oyivolt_mbem.core.common.auth import make_api_auth_dependency
from oyivolt_mbem.core.common.auth_router import make_auth_router
from oyivolt_mbem.core.common.config import DEFAULT_GRPC_CHANNEL_OPTIONS
from oyivolt_mbem.core.common.errors import register_exception_handlers
from oyivolt_mbem.core.common.interceptors import (
    ServerAuthInterceptor,
    ServerLoggingAndRecoveryInterceptor,
)
from oyivolt_mbem.core.common.rate_limit import create_limiter, register_rate_limiting
from oyivolt_mbem.core.common.servicer import DeviceTelemetryServicer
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
from oyivolt_mbem.proto import pzem_004t_pb2_grpc

logger = logging.getLogger("external_service")


def create_app(app_settings: ExternalSettings | None = None) -> FastAPI:
    """Build the Place 2 External Service FastAPI application with embedded gRPC server."""
    cfg = app_settings or settings

    @asynccontextmanager
    async def lifespan(fastapi_app: FastAPI) -> AsyncGenerator[None]:
        repo: TelemetryRepository = (
            ExternalPostgresRepository(cfg.database_url)
            if cfg.database_url
            else InMemoryTelemetryRepository()
        )
        user_store: UserStore = (
            SqlAlchemyUserStore(cfg.database_url, ExternalUserModel)
            if cfg.database_url
            else InMemoryUserStore()
        )
        await bootstrap_admin_user(
            user_store,
            username=cfg.auth_admin_username,
            password=cfg.auth_admin_password,
        )
        servicer = DeviceTelemetryServicer(repository=repo)

        grpc_server = grpc.aio.server(
            interceptors=[
                ServerAuthInterceptor(
                    cfg.grpc_auth_token,
                    building_tokens=cfg.grpc_building_tokens,
                ),
                ServerLoggingAndRecoveryInterceptor(),
            ],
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
        fastapi_app.state.user_store = user_store
        fastapi_app.state.jwt_secret = cfg.auth_jwt_secret
        fastapi_app.state.api_auth_token = cfg.api_auth_token
        fastapi_app.state.auth_token_ttl_s = cfg.auth_token_ttl_s
        fastapi_app.state.internal_sync_token = cfg.grpc_auth_token
        fastapi_app.state.building_sync_tokens = cfg.grpc_building_tokens
        fastapi_app.state.servicer = servicer
        fastapi_app.state.grpc_server = grpc_server
        fastapi_app.state.grpc_port = bound_port
        fastapi_app.state.shutting_down = False
        fastapi_app.state.grpc_serving = True

        try:
            yield
        finally:
            fastapi_app.state.shutting_down = True
            fastapi_app.state.grpc_serving = False
            health_servicer.set("", health_pb2.HealthCheckResponse.NOT_SERVING)
            health_servicer.set(
                service_name, health_pb2.HealthCheckResponse.NOT_SERVING
            )
            await grpc_server.stop(grace=5.0)
            await user_store.close()
            await repo.close()
            logger.info("Embedded gRPC Server stopped.")

    fastapi_app = FastAPI(
        title="PZEM-004T Central Multi-Building Platform (Place 2)",
        description=(
            "Central HQ platform: receives streamed telemetry from multiple buildings via gRPC, "
            "dispatches downlink control commands, and serves fleet APIs to Web/Mobile clients."
        ),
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
        site="place2",
    )
    auth_deps = [Depends(auth_dep)]
    admin_router, internal_router = make_admin_routers(auth_dep)
    fastapi_app.include_router(health_router)
    fastapi_app.include_router(
        make_auth_router(auth_dep=auth_dep, site="place2", limiter=limiter)
    )
    fastapi_app.include_router(admin_router)
    fastapi_app.include_router(internal_router)
    fastapi_app.include_router(buildings_router, dependencies=auth_deps)
    fastapi_app.include_router(devices_router, dependencies=auth_deps)
    fastapi_app.include_router(telemetry_router, dependencies=auth_deps)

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
        "oyivolt_mbem.apps.external_service.app:app",
        host=args.http_host,
        port=args.http_port,
        log_level=args.log_level.lower(),
        reload=False,
    )
