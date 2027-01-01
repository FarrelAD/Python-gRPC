"""Unit tests for the Place 1 APScheduler integration and user sync worker."""

from __future__ import annotations

import httpx

from oyivolt_mbem.apps.onsite_fastapi.app import create_app
from oyivolt_mbem.apps.onsite_fastapi.config import OnsiteSettings
from oyivolt_mbem.apps.onsite_fastapi.scheduler import create_onsite_scheduler
from oyivolt_mbem.apps.onsite_fastapi.user_sync import OnsiteUserSyncWorker
from oyivolt_mbem.core.common.user_store import InMemoryUserStore


def test_create_onsite_scheduler_without_user_sync() -> None:
    scheduler = create_onsite_scheduler(user_sync=None)
    assert scheduler.get_jobs() == []


def test_create_onsite_scheduler_registers_user_sync_job() -> None:
    store = InMemoryUserStore()
    worker = OnsiteUserSyncWorker(
        external_http_url="https://cloud.example.com",
        building_id="BLDG-01",
        user_store=store,
        interval_s=30.0,
    )
    scheduler = create_onsite_scheduler(user_sync=worker, user_sync_interval_s=30.0)
    jobs = scheduler.get_jobs()
    assert len(jobs) == 1
    job = jobs[0]
    assert job.id == "onsite_user_sync"
    assert job.max_instances == 1
    assert job.coalesce is True


async def test_user_sync_run_scheduled_sync_swallows_transient_errors() -> None:
    def _failing_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("Place 2 unreachable", request=request)

    store = InMemoryUserStore()
    worker = OnsiteUserSyncWorker(
        external_http_url="https://cloud.example.com",
        building_id="BLDG-01",
        user_store=store,
        transport=httpx.MockTransport(_failing_handler),
    )
    await worker.open()
    try:
        # Should log a warning and not raise into APScheduler
        await worker.run_scheduled_sync()
    finally:
        await worker.close()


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
