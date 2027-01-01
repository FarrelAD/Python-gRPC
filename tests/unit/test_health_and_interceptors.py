"""Integration tests for standard gRPC health checks and interceptors."""

# pyrefly: ignore-errors[missing-attribute]

from __future__ import annotations

from collections.abc import AsyncGenerator
from typing import override

import grpc
import pytest
from grpc_health.v1 import health, health_pb2, health_pb2_grpc

from oyivolt_mbem.core.common.interceptors import (
    RequestIdClientInterceptor,
    ServerLoggingAndRecoveryInterceptor,
)
from oyivolt_mbem.core.common.mqtt import AsyncMQTTConsumer
from oyivolt_mbem.core.common.servicer import DeviceTelemetryServicer
from oyivolt_mbem.core.device.pzem_004t import PZEM004TDevice
from oyivolt_mbem.core.storage import InMemoryTelemetryRepository
from oyivolt_mbem.proto import pzem_004t_pb2, pzem_004t_pb2_grpc


@pytest.fixture
async def health_and_interceptors_env() -> AsyncGenerator[
    tuple[
        DeviceTelemetryServicer,
        pzem_004t_pb2_grpc.DeviceTelemetryStub,
        health_pb2_grpc.HealthStub,
        str,
    ]
]:
    server = grpc.aio.server(interceptors=[ServerLoggingAndRecoveryInterceptor()])
    servicer = DeviceTelemetryServicer()
    health_servicer = health.HealthServicer()

    pzem_004t_pb2_grpc.add_DeviceTelemetryServicer_to_server(servicer, server)
    health_pb2_grpc.add_HealthServicer_to_server(health_servicer, server)

    service_name = pzem_004t_pb2_grpc.DeviceTelemetryServicer.__name__
    health_servicer.set("", health_pb2.HealthCheckResponse.SERVING)
    health_servicer.set(service_name, health_pb2.HealthCheckResponse.SERVING)

    port = server.add_insecure_port("127.0.0.1:0")
    await server.start()

    channel = grpc.aio.insecure_channel(
        f"localhost:{port}",
        interceptors=[RequestIdClientInterceptor(client_version="test-1.0")],
    )
    stub = pzem_004t_pb2_grpc.DeviceTelemetryStub(channel)
    health_stub = health_pb2_grpc.HealthStub(channel)

    try:
        yield servicer, stub, health_stub, service_name
    finally:
        await channel.close()
        await server.stop(grace=0)


async def test_health_check_returns_serving(
    health_and_interceptors_env: tuple[
        DeviceTelemetryServicer,
        pzem_004t_pb2_grpc.DeviceTelemetryStub,
        health_pb2_grpc.HealthStub,
        str,
    ],
) -> None:
    _, _, health_stub, service_name = health_and_interceptors_env
    res = await health_stub.Check(health_pb2.HealthCheckRequest(service=service_name))
    assert res.status == health_pb2.HealthCheckResponse.SERVING


async def test_health_check_unknown_service_returns_not_found(
    health_and_interceptors_env: tuple[
        DeviceTelemetryServicer,
        pzem_004t_pb2_grpc.DeviceTelemetryStub,
        health_pb2_grpc.HealthStub,
        str,
    ],
) -> None:
    _, _, health_stub, _ = health_and_interceptors_env
    with pytest.raises(grpc.aio.AioRpcError) as ctx:
        await health_stub.Check(
            health_pb2.HealthCheckRequest(service="non.existent.Service")
        )
    assert ctx.value.code() == grpc.StatusCode.NOT_FOUND


async def test_streaming_call_with_client_and_server_interceptors(
    health_and_interceptors_env: tuple[
        DeviceTelemetryServicer,
        pzem_004t_pb2_grpc.DeviceTelemetryStub,
        health_pb2_grpc.HealthStub,
        str,
    ],
) -> None:
    servicer, stub, _, _ = health_and_interceptors_env
    device = PZEM004TDevice(seed=99)

    async def _reports():
        yield device.read()

    acks = [ack async for ack in stub.StreamTelemetry(_reports())]
    assert len(acks) == 1
    assert acks[0].success is True
    assert len(servicer.readings) == 1

    summary = await stub.ReportReadings(_reports())
    assert summary.received == 1
    assert len(servicer.readings) == 2


def test_mqtt_consumer_status_tracking() -> None:
    transitions: list[bool] = []
    servicer = DeviceTelemetryServicer()
    consumer = AsyncMQTTConsumer(
        on_reading=servicer.ingest_reading_async,
        broker_host="localhost",
        on_status_change=transitions.append,
    )
    assert consumer.is_connected is False
    consumer._set_connected(True)
    assert consumer.is_connected is True
    consumer._set_connected(False)
    assert consumer.is_connected is False
    assert transitions == [True, False]


async def test_server_interceptor_recovers_unexpected_exception() -> None:
    class FailingServicer(DeviceTelemetryServicer):
        @override
        async def ReportReadings(
            self,
            request_iterator: grpc.aio.AsyncIterable[pzem_004t_pb2.ReadingReport],
            context: grpc.aio.ServicerContext[
                pzem_004t_pb2.ReadingReport, pzem_004t_pb2.BatchSummary
            ],
        ) -> pzem_004t_pb2.BatchSummary:
            raise RuntimeError("boom")

    server = grpc.aio.server(interceptors=[ServerLoggingAndRecoveryInterceptor()])
    pzem_004t_pb2_grpc.add_DeviceTelemetryServicer_to_server(FailingServicer(), server)
    port = server.add_insecure_port("127.0.0.1:0")
    await server.start()
    channel = grpc.aio.insecure_channel(f"127.0.0.1:{port}")
    stub = pzem_004t_pb2_grpc.DeviceTelemetryStub(channel)
    try:

        async def _reports():
            yield PZEM004TDevice(seed=1).read()

        with pytest.raises(grpc.aio.AioRpcError) as exc_info:
            await stub.ReportReadings(_reports())
        assert exc_info.value.code() == grpc.StatusCode.INTERNAL
    finally:
        await channel.close()
        await server.stop(grace=0)


async def test_repository_factory_fallback() -> None:
    repo = InMemoryTelemetryRepository()
    assert await repo.ping() is True
