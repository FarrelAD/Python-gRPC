"""Scheduled REST user-snapshot sync job for Site Service."""

from __future__ import annotations

import logging

import httpx

from oyivolt_mbem.core.common.auth import UserRecord
from oyivolt_mbem.core.common.user_store import UserStore

logger = logging.getLogger("site_service.user_sync")


def derive_central_http_url(
    explicit_url: str | None,
    grpc_target: str | None,
    *,
    tls_enabled: bool = False,
) -> str | None:
    """Resolve Central HTTP base URL from explicit setting or local gRPC target host."""
    if explicit_url:
        return explicit_url.rstrip("/")
    if not grpc_target:
        return None
    if tls_enabled:
        logger.warning(
            "CENTRAL_HTTP_URL is not set while CENTRAL_GRPC_TLS=true; "
            "skipping host derivation from gRPC target %s.",
            grpc_target,
        )
        return None
    host = grpc_target.rsplit(":", 1)[0].strip("[]")
    if not host:
        return None
    return f"http://{host}:8080"


async def sync_site_users(
    *,
    central_http_url: str,
    building_id: str,
    user_store: UserStore,
    auth_token: str | None = None,
    ca_cert_path: str | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
) -> int:
    """Fetch user records from Central over REST and upsert them into the local store."""
    headers = {"Accept": "application/json"}
    if auth_token:
        headers["Authorization"] = f"Bearer {auth_token}"

    verify: str | bool = ca_cert_path if ca_cert_path else True
    async with httpx.AsyncClient(
        base_url=central_http_url.rstrip("/"),
        timeout=5.0,
        verify=verify,
        transport=transport,
    ) as client:
        resp = await client.get(
            "/api/internal/users-sync",
            params={"building_id": building_id},
            headers=headers,
        )
        resp.raise_for_status()
        raw = resp.json()

    records = [UserRecord.model_validate(item) for item in raw]
    return await user_store.sync_users(records)


async def run_site_user_sync(
    *,
    central_http_url: str,
    building_id: str,
    user_store: UserStore,
    auth_token: str | None = None,
    ca_cert_path: str | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
) -> None:
    """Execute one scheduled user sync, logging warnings on transient failures."""
    try:
        count = await sync_site_users(
            central_http_url=central_http_url,
            building_id=building_id,
            user_store=user_store,
            auth_token=auth_token,
            ca_cert_path=ca_cert_path,
            transport=transport,
        )
        logger.debug(
            "Synced %d user(s) for building %s from Central",
            count,
            building_id,
        )
    except Exception as exc:
        logger.warning("User sync from Central failed (using cached users): %s", exc)
