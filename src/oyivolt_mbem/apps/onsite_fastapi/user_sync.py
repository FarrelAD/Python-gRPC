"""Periodic REST user-snapshot sync worker for Place 1 On-Site FastAPI."""

from __future__ import annotations

import asyncio
import logging

import httpx

from oyivolt_mbem.core.common.auth import UserRecord
from oyivolt_mbem.core.common.user_store import UserStore

logger = logging.getLogger("onsite_fastapi.user_sync")


def derive_external_http_url(
    explicit_url: str | None,
    grpc_target: str | None,
    *,
    tls_enabled: bool = False,
) -> str | None:
    """Resolve Place 2 HTTP base URL from explicit setting or local gRPC target host."""
    if explicit_url:
        return explicit_url.rstrip("/")
    if not grpc_target:
        return None
    if tls_enabled:
        logger.warning(
            "EXTERNAL_HTTP_URL is not set while EXTERNAL_GRPC_TLS=true; "
            "skipping host derivation from gRPC target %s.",
            grpc_target,
        )
        return None
    host = grpc_target.rsplit(":", 1)[0].strip("[]")
    if not host:
        return None
    return f"http://{host}:8080"


class OnsiteUserSyncWorker:
    """Pulls authorized user snapshots from Place 2 over REST for offline-resilient login."""

    def __init__(
        self,
        *,
        external_http_url: str,
        building_id: str,
        user_store: UserStore,
        auth_token: str | None = None,
        ca_cert_path: str | None = None,
        interval_s: float = 60.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._base_url = external_http_url.rstrip("/")
        self._building_id = building_id
        self._user_store = user_store
        self._auth_token = auth_token
        self._ca_cert_path = ca_cert_path
        self._interval_s = interval_s
        self._transport = transport
        self._client: httpx.AsyncClient | None = None
        self._task: asyncio.Task[None] | None = None
        self._stop_event = asyncio.Event()

    def _build_client(self) -> httpx.AsyncClient:
        verify: str | bool = self._ca_cert_path if self._ca_cert_path else True
        return httpx.AsyncClient(
            base_url=self._base_url,
            timeout=5.0,
            verify=verify,
            transport=self._transport,
        )

    async def _fetch_sync_payload(self) -> list[UserRecord]:
        headers = {"Accept": "application/json"}
        if self._auth_token:
            headers["Authorization"] = f"Bearer {self._auth_token}"

        if self._client is not None:
            resp = await self._client.get(
                "/api/internal/users-sync",
                params={"building_id": self._building_id},
                headers=headers,
            )
            resp.raise_for_status()
            raw = resp.json()
        else:
            async with self._build_client() as client:
                resp = await client.get(
                    "/api/internal/users-sync",
                    params={"building_id": self._building_id},
                    headers=headers,
                )
                resp.raise_for_status()
                raw = resp.json()
        return [UserRecord.model_validate(item) for item in raw]

    async def sync_once(self) -> int:
        records = await self._fetch_sync_payload()
        return await self._user_store.sync_users(records)

    async def _run_loop(self) -> None:
        while not self._stop_event.is_set():
            try:
                count = await self.sync_once()
                logger.debug(
                    "Synced %d user(s) for building %s from Place 2",
                    count,
                    self._building_id,
                )
            except Exception as exc:
                logger.warning(
                    "User sync from Place 2 failed (using cached users): %s", exc
                )

            try:
                await asyncio.wait_for(
                    self._stop_event.wait(), timeout=self._interval_s
                )
            except TimeoutError:
                continue

    async def start(self) -> None:
        if self._task is None:
            self._stop_event.clear()
            self._client = self._build_client()
            self._task = asyncio.create_task(self._run_loop())

    async def stop(self) -> None:
        if self._task is not None:
            self._stop_event.set()
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None
        if self._client is not None:
            await self._client.aclose()
            self._client = None
