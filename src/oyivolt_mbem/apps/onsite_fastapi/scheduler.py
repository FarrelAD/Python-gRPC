"""APScheduler registration for Place 1 On-Site FastAPI periodic jobs."""

from __future__ import annotations

from oyivolt_mbem.apps.onsite_fastapi.grpc_forwarder import GrpcOutboundForwarder
from oyivolt_mbem.apps.onsite_fastapi.user_sync import OnsiteUserSyncWorker
from oyivolt_mbem.core.common.scheduler import AppScheduler


def register_onsite_jobs(
    scheduler: AppScheduler,
    *,
    user_sync: OnsiteUserSyncWorker | None = None,
    user_sync_interval_s: float = 60.0,
    forwarder: GrpcOutboundForwarder | None = None,
    outbox_catchup_interval_s: float = 60.0,
) -> None:
    """Register Place 1 periodic jobs onto the shared AppScheduler."""
    if user_sync is not None:
        # Jitter avoids synchronized bursts across buildings; run_on_startup syncs immediately.
        jitter_s = min(5, max(1, int(user_sync_interval_s // 10)))
        scheduler.register_interval(
            user_sync.run_scheduled_sync,
            job_id="onsite_user_sync",
            name="Sync authorized users from Place 2",
            seconds=user_sync_interval_s,
            jitter_s=jitter_s,
            run_on_startup=True,
        )

    if forwarder is not None:
        scheduler.register_interval(
            forwarder.flush_outbox_if_connected,
            job_id="grpc_outbox_catchup",
            name="Safety-net flush of stranded gRPC outbox rows",
            seconds=outbox_catchup_interval_s,
        )


def create_onsite_scheduler(
    *,
    user_sync: OnsiteUserSyncWorker | None = None,
    user_sync_interval_s: float = 60.0,
    forwarder: GrpcOutboundForwarder | None = None,
    outbox_catchup_interval_s: float = 60.0,
) -> AppScheduler:
    """Create and configure the AppScheduler for Place 1 periodic jobs."""
    scheduler = AppScheduler()
    register_onsite_jobs(
        scheduler,
        user_sync=user_sync,
        user_sync_interval_s=user_sync_interval_s,
        forwarder=forwarder,
        outbox_catchup_interval_s=outbox_catchup_interval_s,
    )
    return scheduler
