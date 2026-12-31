"""Integration tests against a real PostgreSQL 18 container."""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

import grpc
import pytest
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import text
from testcontainers.community.postgres import PostgresContainer

from oyivolt_mbem.core.common.servicer import DeviceTelemetryServicer
from oyivolt_mbem.core.storage import (
    PostgresTelemetryRepository,
    normalize_postgres_url,
)
from oyivolt_mbem.proto import pzem_004t_pb2, pzem_004t_pb2_grpc

pytestmark = pytest.mark.integration

_REPO_ROOT = Path(__file__).resolve().parents[2]


def _run_migrations(
    connection_url: str, config_name: str = "alembic.onsite.ini"
) -> str | None:
    cfg = Config(str(_REPO_ROOT / config_name))
    script_loc = (
        "migrations/onsite"
        if config_name == "alembic.onsite.ini"
        else "migrations/external"
    )
    cfg.set_main_option("script_location", str(_REPO_ROOT / script_loc))
    cfg.set_main_option("sqlalchemy.url", normalize_postgres_url(connection_url))
    command.upgrade(cfg, "head")
    return ScriptDirectory.from_config(cfg).get_current_head()


def test_postgres_18_repository_persistence() -> None:
    """Verify SQLAlchemy + psycopg persistence against a real PostgreSQL 18 container."""

    async def _run(connection_url: str) -> None:
        repo = PostgresTelemetryRepository(connection_url)
        try:
            assert await repo.ping() is True
            async with repo._engine.connect() as conn:
                version = await conn.scalar(
                    text("SELECT version_num FROM alembic_version")
                )
                assert version == expected_head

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
        url = pg.get_connection_url()
        expected_head = _run_migrations(url)
        loop_factory = asyncio.SelectorEventLoop if sys.platform == "win32" else None
        asyncio.run(_run(url), loop_factory=loop_factory)


def test_servicer_grpc_rpcs_with_real_postgres_18() -> None:
    """Verify all gRPC servicer RPCs persist and query back from real PostgreSQL 18."""

    async def _run(connection_url: str) -> None:
        repo = PostgresTelemetryRepository(connection_url)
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
        url = pg.get_connection_url()
        _run_migrations(url)
        loop_factory = asyncio.SelectorEventLoop if sys.platform == "win32" else None
        asyncio.run(_run(url), loop_factory=loop_factory)
