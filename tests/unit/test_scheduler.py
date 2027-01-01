"""Unit tests for the shared AppScheduler registry."""

from __future__ import annotations

import asyncio

from apscheduler.triggers.cron import CronTrigger  # type: ignore[import-untyped]
from apscheduler.triggers.interval import (  # type: ignore[import-untyped]
    IntervalTrigger,
)

from oyivolt_mbem.core.common.scheduler import AppScheduler


def test_app_scheduler_registers_interval_and_cron_jobs() -> None:
    scheduler = AppScheduler()

    async def noop() -> None:
        return None

    interval_job = scheduler.register_interval(
        noop, job_id="heartbeat", seconds=15, name="Heartbeat"
    )
    cron_job = scheduler.register_cron(
        noop, job_id="nightly_prune", cron_expr="0 2 * * *", name="Nightly Prune"
    )

    assert isinstance(interval_job.trigger, IntervalTrigger)
    assert isinstance(cron_job.trigger, CronTrigger)

    infos = {info.id: info for info in scheduler.list_jobs()}
    assert set(infos) == {"heartbeat", "nightly_prune"}
    assert infos["heartbeat"].name == "Heartbeat"
    assert infos["nightly_prune"].name == "Nightly Prune"


async def test_app_scheduler_enqueue_background_runs_once() -> None:
    scheduler = AppScheduler()
    ran = asyncio.Event()
    received: list[str] = []

    async def bg_task(label: str) -> None:
        received.append(label)
        ran.set()

    scheduler.start()
    try:
        scheduler.enqueue_background(
            bg_task, job_id="oneshot", args=("hello",), name="One-shot Task"
        )
        await asyncio.wait_for(ran.wait(), timeout=2.0)
        assert received == ["hello"]
    finally:
        await scheduler.shutdown(wait=False)

    assert scheduler.running is False
