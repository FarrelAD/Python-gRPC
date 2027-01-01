"""Shared APScheduler wrapper for single-container FastAPI services."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from apscheduler.events import (  # type: ignore[import-untyped]
    EVENT_JOB_ERROR,
    EVENT_JOB_MISSED,
    JobEvent,
)
from apscheduler.job import Job  # type: ignore[import-untyped]
from apscheduler.schedulers.asyncio import (  # type: ignore[import-untyped]
    AsyncIOScheduler,
)
from apscheduler.triggers.cron import CronTrigger  # type: ignore[import-untyped]
from apscheduler.triggers.date import DateTrigger  # type: ignore[import-untyped]
from apscheduler.triggers.interval import (  # type: ignore[import-untyped]
    IntervalTrigger,
)

logger = logging.getLogger("oyivolt_mbem.scheduler")


@dataclass(frozen=True)
class ScheduledJobInfo:
    """Read-only summary of a registered scheduler job."""

    id: str
    name: str
    trigger: str
    next_run_time: datetime | None


class AppScheduler:
    """Single-process scheduler registry supporting interval, cron, and one-off jobs.

    Wraps APScheduler's ``AsyncIOScheduler`` with safe defaults (``coalesce=True``,
    ``max_instances=1``), centralized error/missed-run logging, and clean async shutdown.
    """

    def __init__(self, *, misfire_grace_time: int = 30) -> None:
        self._scheduler = AsyncIOScheduler(
            timezone=UTC,
            job_defaults={
                "coalesce": True,
                "max_instances": 1,
                "misfire_grace_time": misfire_grace_time,
            },
        )
        self._scheduler.add_listener(
            self._on_job_event, EVENT_JOB_ERROR | EVENT_JOB_MISSED
        )

    @property
    def running(self) -> bool:
        """Whether the underlying APScheduler instance is running."""
        return bool(self._scheduler.running)

    def _on_job_event(self, event: JobEvent) -> None:
        if event.code == EVENT_JOB_ERROR:
            logger.error(
                "Scheduled job %s failed: %s",
                event.job_id,
                getattr(event, "exception", None),
            )
        elif event.code == EVENT_JOB_MISSED:
            logger.warning(
                "Scheduled job %s missed its scheduled run time (%s)",
                event.job_id,
                getattr(event, "scheduled_run_time", None),
            )

    def register_interval(
        self,
        func: Callable[..., Any],
        *,
        job_id: str,
        seconds: float,
        name: str | None = None,
        run_on_startup: bool = False,
        jitter_s: int | None = None,
        max_instances: int = 1,
        misfire_grace_time: int = 30,
    ) -> Job:
        """Register a recurring fixed-interval job."""
        trigger = IntervalTrigger(seconds=seconds, jitter=jitter_s, timezone=UTC)
        kwargs: dict[str, Any] = {
            "trigger": trigger,
            "id": job_id,
            "name": name or job_id,
            "coalesce": True,
            "max_instances": max_instances,
            "misfire_grace_time": misfire_grace_time,
            "replace_existing": True,
        }
        if run_on_startup:
            kwargs["next_run_time"] = datetime.now(UTC)
        return self._scheduler.add_job(func, **kwargs)

    def register_cron(
        self,
        func: Callable[..., Any],
        *,
        job_id: str,
        cron_expr: str,
        name: str | None = None,
        jitter_s: int | None = None,
        max_instances: int = 1,
        misfire_grace_time: int = 30,
    ) -> Job:
        """Register a recurring job using a standard 5-field cron expression (UTC)."""
        trigger = CronTrigger.from_crontab(cron_expr, timezone=UTC)
        if jitter_s is not None:
            trigger.jitter = jitter_s
        return self._scheduler.add_job(
            func,
            trigger=trigger,
            id=job_id,
            name=name or job_id,
            coalesce=True,
            max_instances=max_instances,
            misfire_grace_time=misfire_grace_time,
            replace_existing=True,
        )

    def enqueue_background(
        self,
        func: Callable[..., Any],
        *,
        job_id: str | None = None,
        name: str | None = None,
        args: Sequence[Any] = (),
        kwargs: Mapping[str, Any] | None = None,
    ) -> Job:
        """Schedule a one-off job to run immediately in the background."""
        add_kwargs: dict[str, Any] = {
            "trigger": DateTrigger(run_date=datetime.now(UTC), timezone=UTC),
            "args": tuple(args),
            "kwargs": dict(kwargs) if kwargs is not None else {},
            "misfire_grace_time": None,
        }
        if job_id is not None:
            add_kwargs["id"] = job_id
            add_kwargs["replace_existing"] = True
        if name is not None:
            add_kwargs["name"] = name
        return self._scheduler.add_job(func, **add_kwargs)

    def get_job(self, job_id: str) -> Job | None:
        """Return the APScheduler Job for ``job_id``, if registered."""
        return self._scheduler.get_job(job_id)

    def get_jobs(self) -> list[Job]:
        """Return all registered APScheduler jobs."""
        return list(self._scheduler.get_jobs())

    def list_jobs(self) -> list[ScheduledJobInfo]:
        """Return read-only metadata for all registered jobs."""
        return [
            ScheduledJobInfo(
                id=str(job.id),
                name=str(job.name),
                trigger=str(job.trigger),
                next_run_time=getattr(job, "next_run_time", None),
            )
            for job in self._scheduler.get_jobs()
        ]

    def start(self) -> None:
        """Start the scheduler if not already running."""
        if not self._scheduler.running:
            self._scheduler.start()

    async def shutdown(self, *, wait: bool = False) -> None:
        """Shut down the scheduler and yield to the event loop to finalize teardown."""
        if self._scheduler.running:
            self._scheduler.shutdown(wait=wait)
            await asyncio.sleep(0)
