"""FastAPI REST Gateway exposing HTTP endpoints that proxy to the gRPC Telemetry Collector."""

from __future__ import annotations

from fastapi import FastAPI

from python_grpc.apps.rest_gateway.routers import health_router, telemetry_router

app = FastAPI(
    title="PZEM-004t REST-to-gRPC Gateway",
    description="Demonstrates REST API consumers communicating with internal gRPC microservices.",
    version="1.0.0",
)
app.include_router(health_router)
app.include_router(telemetry_router)

__all__ = ["app"]
