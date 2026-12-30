"""Dependency injection and gRPC connection management for the REST Gateway."""

from __future__ import annotations

from collections.abc import AsyncGenerator
from typing import Annotated

import grpc
from fastapi import Depends
from grpc_health.v1 import health_pb2_grpc

from python_grpc.apps.rest_gateway.config import settings
from python_grpc.core.common.config import DEFAULT_GRPC_CHANNEL_OPTIONS
from python_grpc.core.common.interceptors import RequestIdClientInterceptor
from python_grpc.proto import pzem_004t_pb2_grpc


async def get_grpc_channel() -> AsyncGenerator[grpc.aio.Channel]:
    """Manage a shared gRPC channel for the application lifespan."""
    channel = grpc.aio.insecure_channel(
        settings.grpc_target,
        options=DEFAULT_GRPC_CHANNEL_OPTIONS,
        interceptors=[RequestIdClientInterceptor(client_version="gateway-1.0")],
    )
    try:
        yield channel
    finally:
        await channel.close()


GrpcChannelDep = Annotated[
    grpc.aio.Channel, Depends(get_grpc_channel, scope="lifespan")
]


def get_telemetry_stub(
    channel: GrpcChannelDep,
) -> pzem_004t_pb2_grpc.DeviceTelemetryStub:
    """FastAPI dependency returning the active gRPC telemetry client stub."""
    return pzem_004t_pb2_grpc.DeviceTelemetryStub(channel)


def get_health_stub(
    channel: GrpcChannelDep,
) -> health_pb2_grpc.HealthStub:
    """FastAPI dependency returning the gRPC health check client stub."""
    return health_pb2_grpc.HealthStub(channel)


TelemetryStubDep = Annotated[
    pzem_004t_pb2_grpc.DeviceTelemetryStub, Depends(get_telemetry_stub)
]
HealthStubDep = Annotated[health_pb2_grpc.HealthStub, Depends(get_health_stub)]
