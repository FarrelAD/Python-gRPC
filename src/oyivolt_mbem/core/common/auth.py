"""Shared FastAPI authentication dependency for REST API endpoints."""

from __future__ import annotations

import hmac
from collections.abc import Callable
from typing import Annotated

from fastapi import Header, HTTPException


def make_api_auth_dependency(
    expected_token: str | None,
) -> Callable[[str | None, str | None], None]:
    """Create a FastAPI dependency enforcing Bearer or X-API-Key auth when configured."""

    def _verify(
        authorization: Annotated[str | None, Header()] = None,
        x_api_key: Annotated[str | None, Header()] = None,
    ) -> None:
        if not expected_token:
            return

        candidate: str | None = None
        if authorization and authorization.lower().startswith("bearer "):
            candidate = authorization[7:].strip()
        elif x_api_key:
            candidate = x_api_key.strip()

        if not candidate or not hmac.compare_digest(candidate, expected_token):
            raise HTTPException(
                status_code=401,
                detail="Invalid or missing API authentication token",
                headers={"WWW-Authenticate": "Bearer"},
            )

    return _verify
