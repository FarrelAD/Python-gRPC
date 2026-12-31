"""Unit tests for telemetry storage repositories and URL normalization."""

from __future__ import annotations

import pytest

from oyivolt_mbem.core.storage import (
    InMemoryTelemetryRepository,
    PostgresTelemetryRepository,
    normalize_postgres_url,
)
from oyivolt_mbem.proto import pzem_004t_pb2


@pytest.mark.parametrize(
    ("raw_url", "expected"),
    [
        ("postgresql://u:p@host:5432/db", "postgresql+psycopg://u:p@host:5432/db"),
        ("postgres://u:p@host:5432/db", "postgresql+psycopg://u:p@host:5432/db"),
        (
            "postgresql+psycopg2://u:p@host:5432/db",
            "postgresql+psycopg://u:p@host:5432/db",
        ),
        (
            "postgresql+psycopg://u:p@host:5432/db",
            "postgresql+psycopg://u:p@host:5432/db",
        ),
    ],
)
def test_normalize_postgres_url(raw_url: str, expected: str) -> None:
    assert normalize_postgres_url(raw_url) == expected


async def test_in_memory_repository_crud_and_filtering() -> None:
    repo = InMemoryTelemetryRepository()
    assert await repo.ping() is True
    assert await repo.save_readings([]) == 0

    r1 = pzem_004t_pb2.ReadingReport(device_id="D1", voltage=230.0)
    r2 = pzem_004t_pb2.ReadingReport(device_id="D2", voltage=231.0)
    r3 = pzem_004t_pb2.ReadingReport(device_id="D1", voltage=232.0)

    assert await repo.save_reading(r1) == 1
    assert await repo.save_readings([r2, r3]) == 2

    all_latest = await repo.list_readings(limit=2)
    assert [r.device_id for r in all_latest] == ["D1", "D2"]
    assert all_latest[0].voltage == 232.0

    d1_only = await repo.list_readings(device_id="D1", limit=10)
    assert len(d1_only) == 2
    assert [r.voltage for r in d1_only] == [232.0, 230.0]

    await repo.close()


async def test_postgres_repository_ping_returns_false_when_unreachable() -> None:
    repo = PostgresTelemetryRepository(
        "postgresql+psycopg://u:p@127.0.0.1:1/nonexistent"
    )
    try:
        assert await repo.ping() is False
    finally:
        await repo.close()
