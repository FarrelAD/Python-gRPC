"""Unit tests for the Place 1 APScheduler integration and scheduled jobs."""

from __future__ import annotations

import httpx

from oyivolt_mbem.apps.onsite_fastapi.app import create_app
from oyivolt_mbem.apps.onsite_fastapi.config import OnsiteSettings
from oyivolt_mbem.apps.onsite_fastapi.grpc_forwarder import GrpcOutboundForwarder
from oyivolt_mbem.apps.onsite_fastapi.scheduler import create_onsite_scheduler
from oyivolt_mbem.apps.onsite_fastapi.user_sync import run_onsite_user_sync
from oyivolt_mbem.core.common.user_store import InMemoryUserStore
from oyivolt_mbem.core.storage import InMemoryTelemetryRepository
from oyivolt_mbem.proto import pzem_004t_pb2


def test_create_onsite_scheduler_without_jobs() -> None:
    scheduler = create_onsite_scheduler(
        cfg=OnsiteSettings(
            external_http_url=None,
            external_grpc_target=None,
            auth_jwt_secret=None,
        ),
        user_store=InMemoryUserStore(),
    )
    assert scheduler.get_jobs() == []


def test_create_onsite_scheduler_registers_user_sync_job() -> None:
    scheduler = create_onsite_scheduler(
        cfg=OnsiteSettings(
            external_http_url="https://cloud.example.com",
            auth_jwt_secret="test-secret-key-for-unit-test-only",
            user_sync_interval_s=30.0,
        ),
        user_store=InMemoryUserStore(),
    )
    jobs = scheduler.get_jobs()
    assert len(jobs) == 1
    job = jobs[0]
    assert job.id == "onsite_user_sync"
    assert job.max_instances == 1
    assert job.coalesce is True


async def test_run_onsite_user_sync_swallows_transient_errors() -> None:
    def _failing_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("Place 2 unreachable", request=request)

    # Should log a warning and not raise into APScheduler
    await run_onsite_user_sync(
        external_http_url="https://cloud.example.com",
        building_id="BLDG-01",
        user_store=InMemoryUserStore(),
        transport=httpx.MockTransport(_failing_handler),
    )


async def test_onsite_app_lifespan_starts_and_stops_scheduler() -> None:
    app = create_app(
        OnsiteSettings(
            database_url=None,
            mqtt_broker_host=None,
            external_grpc_target=None,
            external_http_url="http://127.0.0.1:1",
            auth_jwt_secret="test-secret-key-for-unit-test-only",
            user_sync_interval_s=60.0,
        )
    )
    async with app.router.lifespan_context(app):
        scheduler = app.state.scheduler
        assert scheduler.running is True
        job = scheduler.get_job("onsite_user_sync")
        assert job is not None

    assert app.state.scheduler.running is False


def test_create_onsite_scheduler_registers_outbox_catchup_when_forwarder_present() -> (
    None
):
    forwarder = GrpcOutboundForwarder("127.0.0.1:50051", building_id="BLDG-01")
    scheduler = create_onsite_scheduler(
        cfg=OnsiteSettings(
            external_http_url=None,
            external_grpc_target=None,
            auth_jwt_secret=None,
            grpc_outbox_catchup_interval_s=45.0,
        ),
        user_store=InMemoryUserStore(),
        forwarder=forwarder,
    )
    job = scheduler.get_job("grpc_outbox_catchup")
    assert job is not None
    assert job.max_instances == 1
    assert job.coalesce is True


async def test_forwarder_flush_outbox_if_connected_and_bounded_flushed_ids() -> None:
    repo = InMemoryTelemetryRepository()
    reading_id = await repo.save_reading(
        pzem_004t_pb2.ReadingReport(
            device_id="ESP32-01",
            building_id="BLDG-01",
            voltage=230.0,
        )
    )
    assert reading_id is not None

    forwarder = GrpcOutboundForwarder(
        "127.0.0.1:50051",
        building_id="BLDG-01",
        repository=repo,
        queue_size=10,
    )

    # Disconnected -> no-op
    assert await forwarder.flush_outbox_if_connected() == 0

    class _FakeStub:
        async def ReportReadings(self, req_iter, timeout=None, metadata=None):  # type: ignore[no-untyped-def]
            count = 0
            async for _ in req_iter:
                count += 1
            return pzem_004t_pb2.BatchSummary(received=count)

    forwarder._stub = _FakeStub()  # type: ignore[assignment]
    forwarder.is_connected = True

    flushed = await forwarder.flush_outbox_if_connected()
    assert flushed == 1
    assert await repo.list_unsynced() == []
    assert reading_id in forwarder._flushed_ids

    # Bounded eviction keeps _flushed_ids within _max_flushed_ids
    forwarder._max_flushed_ids = 3
    forwarder._flushed_ids.clear()
    for i in range(5):
        forwarder._record_flushed_id(i)
    assert list(forwarder._flushed_ids.keys()) == [2, 3, 4]
