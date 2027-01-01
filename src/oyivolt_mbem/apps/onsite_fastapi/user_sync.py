"""Periodic REST user-snapshot sync worker for Place 1 On-Site FastAPI."""

from __future__ import annotations

import asyncio
import json
import logging
import urllib.parse
import urllib.request

from oyivolt_mbem.core.common.auth import UserRecord
from oyivolt_mbem.core.common.user_store import UserStore

logger = logging.getLogger("onsite_fastapi.user_sync")


def derive_external_http_url(
    explicit_url: str | None,
    grpc_target: str | None,
) -> str | None:
    """Resolve Place 2 HTTP base URL from explicit setting or gRPC target host."""
    if explicit_url:
        return explicit_url.rstrip("/")
    if not grpc_target:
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
        interval_s: float = 60.0,
    ) -> None:
        self._base_url = external_http_url.rstrip("/")
        self._building_id = building_id
        self._user_store = user_store
        self._auth_token = auth_token
        self._interval_s = interval_s
        self._task: asyncio.Task[None] | None = None
        self._stop_event = asyncio.Event()

    def _fetch_sync_payload(self) -> list[UserRecord]:
        query = urllib.parse.urlencode({"building_id": self._building_id})
        url = f"{self._base_url}/api/internal/users-sync?{query}"
        headers = {"Accept": "application/json"}
        if self._auth_token:
            headers["Authorization"] = f"Bearer {self._auth_token}"
        req = urllib.request.Request(url, headers=headers, method="GET")
        with urllib.request.urlopen(req, timeout=5.0) as resp:
            raw = json.loads(resp.read().decode("utf-8"))
        return [UserRecord.model_validate(item) for item in raw]

    async def sync_once(self) -> int:
        records = await asyncio.to_thread(self._fetch_sync_payload)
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
