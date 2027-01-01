"""In-memory SlowAPI rate limiting helpers for single-container FastAPI services."""

from __future__ import annotations

from asgi_correlation_id import correlation_id  # type: ignore[import-untyped]
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from slowapi import Limiter  # type: ignore[import-untyped]
from slowapi.errors import RateLimitExceeded  # type: ignore[import-untyped]
from slowapi.util import get_remote_address  # type: ignore[import-untyped]


def create_limiter(*, enabled: bool = True) -> Limiter:
    """Create an isolated in-memory SlowAPI limiter per app instance."""
    return Limiter(key_func=get_remote_address, enabled=enabled)


def register_rate_limiting(app: FastAPI, limiter: Limiter) -> None:
    """Attach a SlowAPI limiter and uniform 429 handler to a FastAPI app."""
    app.state.limiter = limiter

    @app.exception_handler(RateLimitExceeded)
    async def _rate_limit_exceeded_handler(
        request: Request, exc: RateLimitExceeded
    ) -> JSONResponse:
        return JSONResponse(
            status_code=429,
            content={
                "type": "https://httpstatuses.com/429",
                "title": "Too Many Requests",
                "status": 429,
                "detail": f"Rate limit exceeded: {exc.detail}",
                "request_id": correlation_id.get(),
            },
        )
