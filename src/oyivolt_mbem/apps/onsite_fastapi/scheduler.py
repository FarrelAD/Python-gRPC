"""APScheduler registration for Place 1 On-Site FastAPI periodic jobs."""

from __future__ import annotations

from oyivolt_mbem.apps.onsite_fastapi.config import OnsiteSettings
from oyivolt_mbem.apps.onsite_fastapi.grpc_forwarder import GrpcOutboundForwarder
from oyivolt_mbem.apps.onsite_fastapi.user_sync import (
    derive_external_http_url,
    run_onsite_user_sync,
)
from oyivolt_mbem.core.common.scheduler import AppScheduler
from oyivolt_mbem.core.common.user_store import UserStore


def register_onsite_jobs(
    scheduler: AppScheduler,
    *,
    cfg: OnsiteSettings,
    user_store: UserStore,
    forwarder: GrpcOutboundForwarder | None = None,
) -> None:
    """Register Place 1 periodic jobs onto the shared AppScheduler."""
    sync_url = derive_external_http_url(
        cfg.external_http_url,
        cfg.external_grpc_target,
        tls_enabled=cfg.external_grpc_tls,
    )
    if sync_url and cfg.auth_jwt_secret:
        # Jitter avoids synchronized bursts across buildings; run_on_startup syncs immediately.
        jitter_s = min(5, max(1, int(cfg.user_sync_interval_s // 10)))

        async def _sync_users_job() -> None:
            await run_onsite_user_sync(
                external_http_url=sync_url,
                building_id=cfg.building_id,
                user_store=user_store,
                auth_token=cfg.external_grpc_auth_token,
                ca_cert_path=cfg.external_grpc_ca_cert,
            )

        scheduler.register_interval(
            _sync_users_job,
            job_id="onsite_user_sync",
            name="Sync authorized users from Place 2",
            seconds=cfg.user_sync_interval_s,
            jitter_s=jitter_s,
            run_on_startup=True,
        )

    if forwarder is not None:
        scheduler.register_interval(
            forwarder.flush_outbox_if_connected,
            job_id="grpc_outbox_catchup",
            name="Safety-net flush of stranded gRPC outbox rows",
            seconds=cfg.grpc_outbox_catchup_interval_s,
        )


def create_onsite_scheduler(
    *,
    cfg: OnsiteSettings,
    user_store: UserStore,
    forwarder: GrpcOutboundForwarder | None = None,
) -> AppScheduler:
    """Create and configure the AppScheduler for Place 1 periodic jobs."""
    scheduler = AppScheduler()
    register_onsite_jobs(
        scheduler,
        cfg=cfg,
        user_store=user_store,
        forwarder=forwarder,
    )
    return scheduler
