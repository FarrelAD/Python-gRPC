"""User storage abstractions (In-Memory and SQLAlchemy) for Place 2 and Place 1."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Protocol

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from oyivolt_mbem.core.common.auth import UserRecord, UserRole, hash_password
from oyivolt_mbem.core.storage.models import UserAccountMixin
from oyivolt_mbem.core.storage.repository import normalize_postgres_url


class UserStore(Protocol):
    """Async user repository interface shared by Place 2 and Place 1."""

    async def get_user(self, username: str) -> UserRecord | None: ...

    async def list_users(self) -> list[UserRecord]: ...

    async def upsert_user(self, user: UserRecord) -> UserRecord: ...

    async def delete_user(self, username: str) -> bool: ...

    async def sync_users(self, users: list[UserRecord]) -> int: ...

    async def close(self) -> None: ...


class InMemoryUserStore:
    """In-memory user store for unit tests and DB-less development."""

    def __init__(self) -> None:
        self._users: dict[str, UserRecord] = {}

    async def get_user(self, username: str) -> UserRecord | None:
        return self._users.get(username)

    async def list_users(self) -> list[UserRecord]:
        return sorted(self._users.values(), key=lambda u: u.username)

    async def upsert_user(self, user: UserRecord) -> UserRecord:
        self._users[user.username] = user
        return user

    async def delete_user(self, username: str) -> bool:
        return self._users.pop(username, None) is not None

    async def sync_users(self, users: list[UserRecord]) -> int:
        self._users = {u.username: u for u in users}
        return len(users)

    async def close(self) -> None:
        return None


class SqlAlchemyUserStore:
    """PostgreSQL-backed user store shared by ExternalUserModel and OnsiteUserCacheModel."""

    def __init__(
        self,
        database_url: str,
        model_cls: type[UserAccountMixin],
    ) -> None:
        self._engine = create_async_engine(
            normalize_postgres_url(database_url), pool_pre_ping=True
        )
        self._session_factory: async_sessionmaker[AsyncSession] = async_sessionmaker(
            self._engine, expire_on_commit=False
        )
        self._model_cls = model_cls

    def _to_record(self, row: UserAccountMixin) -> UserRecord:
        return UserRecord(
            username=row.username,
            password_hash=row.password_hash,
            role=row.role,  # type: ignore[arg-type]
            allowed_buildings=json.loads(row.allowed_buildings_json),
            is_active=row.is_active,
        )

    async def get_user(self, username: str) -> UserRecord | None:
        async with self._session_factory() as session:
            stmt = select(self._model_cls).where(self._model_cls.username == username)
            row = await session.scalar(stmt)
            return self._to_record(row) if row is not None else None

    async def list_users(self) -> list[UserRecord]:
        async with self._session_factory() as session:
            stmt = select(self._model_cls).order_by(self._model_cls.username)
            rows = (await session.scalars(stmt)).all()
            return [self._to_record(r) for r in rows]

    async def upsert_user(self, user: UserRecord) -> UserRecord:
        now = datetime.now(UTC)
        buildings_json = json.dumps(user.allowed_buildings)
        async with self._session_factory() as session:
            stmt = select(self._model_cls).where(
                self._model_cls.username == user.username
            )
            row = await session.scalar(stmt)
            if row is None:
                row = self._model_cls()
                row.username = user.username
                session.add(row)
            row.password_hash = user.password_hash
            row.role = user.role
            row.allowed_buildings_json = buildings_json
            row.is_active = user.is_active
            row.updated_at = now
            await session.commit()
            return user

    async def delete_user(self, username: str) -> bool:
        async with self._session_factory() as session:
            stmt = select(self._model_cls).where(self._model_cls.username == username)
            row = await session.scalar(stmt)
            if row is None:
                return False
            await session.delete(row)
            await session.commit()
            return True

    async def sync_users(self, users: list[UserRecord]) -> int:
        now = datetime.now(UTC)
        incoming_names = {u.username for u in users}
        async with self._session_factory() as session:
            existing_rows = (await session.scalars(select(self._model_cls))).all()
            by_name = {r.username: r for r in existing_rows}

            for name, row in by_name.items():
                if name not in incoming_names:
                    await session.delete(row)

            for u in users:
                row = by_name.get(u.username)
                if row is None:
                    row = self._model_cls()
                    row.username = u.username
                    session.add(row)
                row.password_hash = u.password_hash
                row.role = u.role
                row.allowed_buildings_json = json.dumps(u.allowed_buildings)
                row.is_active = u.is_active
                row.updated_at = now

            await session.commit()
            return len(users)

    async def close(self) -> None:
        await self._engine.dispose()


async def bootstrap_admin_user(
    store: UserStore,
    *,
    username: str,
    password: str | None,
    role: UserRole = "admin",
) -> None:
    """Seed an initial admin user if password is configured and user does not exist."""
    if not password:
        return
    existing = await store.get_user(username)
    if existing is not None:
        return
    await store.upsert_user(
        UserRecord(
            username=username,
            password_hash=hash_password(password),
            role=role,
            allowed_buildings=["*"],
            is_active=True,
        )
    )
