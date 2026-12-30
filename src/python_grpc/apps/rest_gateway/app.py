"""FastAPI REST Gateway exposing HTTP endpoints that proxy to the gRPC Telemetry Collector."""

from __future__ import annotations

import argparse
import logging
import os

import uvicorn
from fastapi import FastAPI

from python_grpc.apps.rest_gateway.config import settings
from python_grpc.apps.rest_gateway.routers import health_router, telemetry_router

logger = logging.getLogger("rest_gateway")

app = FastAPI(
    title="PZEM-004t REST-to-gRPC Gateway",
    description="Demonstrates REST API consumers communicating with internal gRPC microservices.",
    version="1.0.0",
)
app.include_router(health_router)
app.include_router(telemetry_router)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="PZEM-004t REST-to-gRPC Gateway Service"
    )
    parser.add_argument("--host", default=settings.gateway_host, help="Host to bind")
    parser.add_argument(
        "--port", type=int, default=settings.gateway_port, help="Port to bind"
    )
    parser.add_argument(
        "--grpc-target",
        default=settings.grpc_target,
        help="Target gRPC server",
    )
    parser.add_argument(
        "--log-level",
        default=settings.log_level,
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        help="Logging level",
    )
    args = parser.parse_args()

    logging.basicConfig(
        level=getattr(logging, args.log_level),
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    os.environ["GRPC_TARGET"] = args.grpc_target
    logger.info(
        "Starting REST-to-gRPC Gateway on http://%s:%d -> gRPC %s",
        args.host,
        args.port,
        args.grpc_target,
    )
    uvicorn.run(
        "python_grpc.apps.rest_gateway.app:app",
        host=args.host,
        port=args.port,
        log_level=args.log_level.lower(),
        reload=False,
    )


__all__ = ["app", "main"]
