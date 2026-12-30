"""Integration tests against a real PostgreSQL 18 container."""

from __future__ import annotations

import asyncio
import sys

import grpc
import pytest
from testcontainers.community.postgres import PostgresContainer

from python_grpc.apps.collector.servicer import DeviceTelemetryServicer
from python_grpc.core.storage import PostgresTelemetryRepository
from python_grpc.proto import pzem_004t_pb2, pzem_004t_pb2_grpc

pytestmark = pytest.mark.integration


def test_postgres_18_repository_persistence() -> None:
    """Verify SQLAlchemy + psycopg persistence against a real PostgreSQL 18 container."""

    async def _run(connection_url: str) -> None:
        repo = PostgresTelemetryRepository(connection_url)
        await repo.ensure_schema()
        try:
            assert await repo.ping() is True

            r1 = pzem_004t_pb2.ReadingReport(
                device_id="PG-DEV-01",
                device_type="PZEM-004T",
                timestamp_unix_ms=1700000001000,
                voltage=230.1,
                current=1.5,
                active_power=345.15,
                energy=1.0,
                frequency=50.0,
                power_factor=1.0,
            )
            r2 = pzem_004t_pb2.ReadingReport(
                device_id="PG-DEV-02",
                device_type="PZEM-004T",
                timestamp_unix_ms=1700000002000,
                voltage=231.0,
                current=2.0,
                active_power=462.0,
                energy=1.5,
                frequency=50.0,
                power_factor=1.0,
            )
            await repo.save_reading(r1)
            await repo.save_readings([r2])

            all_rows = await repo.list_readings(limit=10)
            assert len(all_rows) == 2
            assert all_rows[0].device_id == "PG-DEV-02"

            filtered = await repo.list_readings(device_id="PG-DEV-01", limit=10)
            assert len(filtered) == 1
            assert filtered[0].voltage == pytest.approx(230.1)
        finally:
            await repo.close()

    with PostgresContainer("postgres:18-alpine") as pg:
        loop_factory = asyncio.SelectorEventLoop if sys.platform == "win32" else None
        asyncio.run(_run(pg.get_connection_url()), loop_factory=loop_factory)


def test_servicer_grpc_rpcs_with_real_postgres_18() -> None:
    """Verify all gRPC servicer RPCs persist and query back from real PostgreSQL 18."""

    async def _run(connection_url: str) -> None:
        repo = PostgresTelemetryRepository(connection_url)
        await repo.ensure_schema()
        server = grpc.aio.server()
        servicer = DeviceTelemetryServicer(repository=repo)
        pzem_004t_pb2_grpc.add_DeviceTelemetryServicer_to_server(servicer, server)
        port = server.add_insecure_port("127.0.0.1:0")
        await server.start()

        channel = grpc.aio.insecure_channel(f"127.0.0.1:{port}")
        stub = pzem_004t_pb2_grpc.DeviceTelemetryStub(channel)
        try:
            unary_ack = await stub.ReportReading(
                pzem_004t_pb2.ReadingReport(
                    device_id="GRPC-PG-01",
                    device_type="PZEM-004T",
                    timestamp_unix_ms=1700000010000,
                    voltage=230.0,
                    current=1.0,
                    active_power=230.0,
                    energy=0.5,
                    frequency=50.0,
                    power_factor=1.0,
                )
            )
            assert unary_ack.success is True

            async def _batch():
                for i in range(2):
                    yield pzem_004t_pb2.ReadingReport(
                        device_id="GRPC-PG-01",
                        device_type="PZEM-004T",
                        timestamp_unix_ms=1700000011000 + i,
                        voltage=231.0 + i,
                        current=1.2,
                        active_power=277.2,
                        energy=0.6,
                        frequency=50.0,
                        power_factor=1.0,
                    )

            summary = await stub.ReportReadings(_batch())
            assert summary.received == 2

            async def _bidi():
                yield pzem_004t_pb2.ReadingReport(
                    device_id="GRPC-PG-02",
                    device_type="PZEM-004T",
                    timestamp_unix_ms=1700000012000,
                    voltage=229.5,
                    current=1.1,
                    active_power=252.45,
                    energy=0.7,
                    frequency=50.0,
                    power_factor=1.0,
                )

            bidi_acks = [ack async for ack in stub.StreamTelemetry(_bidi())]
            assert len(bidi_acks) == 1
            assert bidi_acks[0].success is True

            res = await stub.GetReadings(
                pzem_004t_pb2.GetReadingsRequest(device_id="GRPC-PG-01", limit=10)
            )
            assert len(res.readings) == 3

            all_res = await stub.GetReadings(
                pzem_004t_pb2.GetReadingsRequest(device_id="", limit=10)
            )
            assert len(all_res.readings) == 4
        finally:
            await channel.close()
            await server.stop(grace=0)
            await repo.close()

    with PostgresContainer("postgres:18-alpine") as pg:
        loop_factory = asyncio.SelectorEventLoop if sys.platform == "win32" else None
        asyncio.run(_run(pg.get_connection_url()), loop_factory=loop_factory)
