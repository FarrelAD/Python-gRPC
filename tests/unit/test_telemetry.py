"""End-to-end tests for all four gRPC call types using a real (local) server."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator

import grpc
import pytest

from oyivolt_mbem.core.common.servicer import DeviceTelemetryServicer
from oyivolt_mbem.core.device.pzem_004t import PZEM004TDevice
from oyivolt_mbem.proto import pzem_004t_pb2, pzem_004t_pb2_grpc


@pytest.fixture
async def telemetry_env() -> AsyncGenerator[
    tuple[
        DeviceTelemetryServicer, pzem_004t_pb2_grpc.DeviceTelemetryStub, PZEM004TDevice
    ]
]:
    server = grpc.aio.server()
    servicer = DeviceTelemetryServicer()
    pzem_004t_pb2_grpc.add_DeviceTelemetryServicer_to_server(servicer, server)
    port = server.add_insecure_port("127.0.0.1:0")
    await server.start()

    channel = grpc.aio.insecure_channel(f"127.0.0.1:{port}")
    stub = pzem_004t_pb2_grpc.DeviceTelemetryStub(channel)
    device = PZEM004TDevice(seed=42)

    try:
        yield servicer, stub, device
    finally:
        await channel.close()
        await server.stop(grace=0)


async def test_valid_reading_is_acknowledged_and_stored(
    telemetry_env: tuple[
        DeviceTelemetryServicer, pzem_004t_pb2_grpc.DeviceTelemetryStub, PZEM004TDevice
    ],
) -> None:
    servicer, stub, device = telemetry_env

    async def _one():
        yield device.read()

    acks = [ack async for ack in stub.StreamTelemetry(_one())]
    assert len(acks) == 1
    assert acks[0].success is True
    assert device.device_id in acks[0].message
    assert acks[0].received_at_unix_ms > 0
    assert len(servicer.readings) == 1


async def test_invalid_reading_is_rejected(
    telemetry_env: tuple[
        DeviceTelemetryServicer, pzem_004t_pb2_grpc.DeviceTelemetryStub, PZEM004TDevice
    ],
) -> None:
    servicer, stub, device = telemetry_env
    report = device.read()
    report.voltage = 0.0

    async def _one():
        yield report

    acks = [ack async for ack in stub.StreamTelemetry(_one())]
    assert len(acks) == 1
    assert acks[0].success is False
    assert len(servicer.readings) == 0


async def test_batch_upload_produces_summary(
    telemetry_env: tuple[
        DeviceTelemetryServicer, pzem_004t_pb2_grpc.DeviceTelemetryStub, PZEM004TDevice
    ],
) -> None:
    servicer, stub, device = telemetry_env

    async def readings():
        for _ in range(10):
            yield device.read()
        bad_voltage = device.read()
        bad_voltage.voltage = 9999.0
        yield bad_voltage
        no_id = device.read()
        no_id.device_id = ""
        yield no_id

    summary = await stub.ReportReadings(readings())
    assert summary.received == 10
    assert summary.rejected == 2
    assert summary.avg_active_power > 0.0
    assert len(servicer.readings) == 10


async def test_streams_live_readings_for_device(
    telemetry_env: tuple[
        DeviceTelemetryServicer, pzem_004t_pb2_grpc.DeviceTelemetryStub, PZEM004TDevice
    ],
) -> None:
    servicer, stub, device = telemetry_env
    received: list[pzem_004t_pb2.ReadingReport] = []

    async def _consumer() -> None:
        async for report in servicer.subscribe(device.device_id):
            received.append(report)
            if len(received) == 3:
                break

    async def _producer() -> None:
        # Short yield to ensure subscriber registration is active
        await asyncio.sleep(0.05)

        async def _three():
            for _ in range(3):
                yield device.read()
                await asyncio.sleep(0.01)

        async for _ in stub.StreamTelemetry(_three()):
            pass

    consumer_task = asyncio.create_task(_consumer())
    producer_task = asyncio.create_task(_producer())

    await asyncio.gather(consumer_task, producer_task)

    assert len(received) == 3
    for report in received:
        assert report.device_id == device.device_id
        assert report.voltage > 0.0
        assert report.frequency > 0.0


async def test_every_reading_gets_an_ack(
    telemetry_env: tuple[
        DeviceTelemetryServicer, pzem_004t_pb2_grpc.DeviceTelemetryStub, PZEM004TDevice
    ],
) -> None:
    servicer, stub, device = telemetry_env

    async def readings():
        for _ in range(5):
            yield device.read()

    acks: list[pzem_004t_pb2.Ack] = []
    async for ack in stub.StreamTelemetry(readings()):
        acks.append(ack)
    assert len(acks) == 5
    assert all(a.success for a in acks)
    assert len(servicer.readings) == 5


async def test_bidi_stream_rejects_invalid_and_accepts_valid(
    telemetry_env: tuple[
        DeviceTelemetryServicer, pzem_004t_pb2_grpc.DeviceTelemetryStub, PZEM004TDevice
    ],
) -> None:
    servicer, stub, device = telemetry_env
    invalid = pzem_004t_pb2.ReadingReport(device_id="BAD", voltage=-1.0)

    async def readings():
        yield device.read()
        yield invalid
        yield device.read()

    acks = [ack async for ack in stub.StreamTelemetry(readings())]
    assert [a.success for a in acks] == [True, False, True]
    assert len(servicer.readings) == 2


async def test_batch_mixed_valid_invalid_and_empty(
    telemetry_env: tuple[
        DeviceTelemetryServicer, pzem_004t_pb2_grpc.DeviceTelemetryStub, PZEM004TDevice
    ],
) -> None:
    _servicer, stub, device = telemetry_env

    async def mixed():
        yield device.read()
        yield pzem_004t_pb2.ReadingReport(device_id="", voltage=230.0)

    summary = await stub.ReportReadings(mixed())
    assert summary.received == 1
    assert summary.rejected == 1

    async def empty():
        if False:
            yield device.read()

    empty_summary = await stub.ReportReadings(empty())
    assert empty_summary.received == 0
    assert empty_summary.rejected == 0
    assert empty_summary.avg_active_power == 0.0


@pytest.mark.parametrize(
    "bad_report",
    [
        pzem_004t_pb2.ReadingReport(
            device_id="", voltage=230.0, frequency=50.0, power_factor=1.0
        ),
        pzem_004t_pb2.ReadingReport(
            device_id="D1", voltage=0.0, frequency=50.0, power_factor=1.0
        ),
        pzem_004t_pb2.ReadingReport(
            device_id="D1",
            voltage=230.0,
            current=-1.0,
            frequency=50.0,
            power_factor=1.0,
        ),
        pzem_004t_pb2.ReadingReport(
            device_id="D1",
            voltage=230.0,
            active_power=-5.0,
            frequency=50.0,
            power_factor=1.0,
        ),
        pzem_004t_pb2.ReadingReport(
            device_id="D1", voltage=230.0, frequency=70.0, power_factor=1.0
        ),
        pzem_004t_pb2.ReadingReport(
            device_id="D1", voltage=230.0, frequency=50.0, power_factor=1.5
        ),
    ],
)
async def test_is_valid_boundary_conditions(
    telemetry_env: tuple[
        DeviceTelemetryServicer, pzem_004t_pb2_grpc.DeviceTelemetryStub, PZEM004TDevice
    ],
    bad_report: pzem_004t_pb2.ReadingReport,
) -> None:
    servicer, _stub, _device = telemetry_env
    ack = await servicer.ingest_reading_async(bad_report)
    assert ack.success is False


def test_subscriber_queue_full_drops_gracefully() -> None:
    servicer = DeviceTelemetryServicer()
    q: asyncio.Queue[pzem_004t_pb2.ReadingReport] = asyncio.Queue(maxsize=1)
    servicer._subscribers["D1"].add(q)
    valid = pzem_004t_pb2.ReadingReport(
        device_id="D1", voltage=230.0, frequency=50.0, power_factor=1.0
    )
    ack1 = servicer.ingest_reading(valid)
    ack2 = servicer.ingest_reading(valid)
    assert ack1.success is True
    assert ack2.success is True
    assert q.qsize() == 1
