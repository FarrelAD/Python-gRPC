"""Unit tests for correlation IDs, global error handlers, and SlowAPI rate limiting."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.testclient import TestClient

from oyivolt_mbem.apps.external_service.app import create_app as create_external_app
from oyivolt_mbem.apps.external_service.config import ExternalSettings
from oyivolt_mbem.core.common.auth import make_api_auth_dependency
from oyivolt_mbem.core.common.auth_router import make_auth_router
from oyivolt_mbem.core.common.errors import register_exception_handlers
from oyivolt_mbem.core.common.rate_limit import create_limiter, register_rate_limiting
from oyivolt_mbem.core.common.user_store import InMemoryUserStore


def test_correlation_id_and_problem_details_on_validation_error() -> None:
    app = create_external_app(
        ExternalSettings(
            database_url=None,
            grpc_port=0,
            auth_jwt_secret="test-secret-key-for-unit-test-only",
        )
    )
    with TestClient(app) as client:
        req_id = "11111111-2222-4333-8444-555555555555"
        resp = client.post(
            "/api/auth/login",
            json={"username": ""},
            headers={"X-Request-ID": req_id},
        )
        assert resp.status_code == 422
        assert resp.headers["x-request-id"] == req_id
        body = resp.json()
        assert body["status"] == 422
        assert body["title"] == "Validation Error"
        assert body["request_id"] == req_id
        assert isinstance(body["errors"], list)


def test_unhandled_exception_returns_uniform_500_without_leaking_details() -> None:
    from asgi_correlation_id import (
        CorrelationIdMiddleware,  # type: ignore[import-untyped]
    )

    app = FastAPI()
    app.add_middleware(CorrelationIdMiddleware)
    register_exception_handlers(app)

    @app.get("/boom")
    async def boom() -> None:
        raise RuntimeError("sensitive internal stack info")

    with TestClient(app, raise_server_exceptions=False) as client:
        resp = client.get("/boom")
        assert resp.status_code == 500
        assert "x-request-id" in resp.headers
        body = resp.json()
        assert body["status"] == 500
        assert body["detail"] == "Internal server error"
        assert "sensitive" not in str(body)
        assert body["request_id"] == resp.headers["x-request-id"]


def test_auth_login_rate_limit_returns_429() -> None:
    from asgi_correlation_id import (
        CorrelationIdMiddleware,  # type: ignore[import-untyped]
    )

    app = FastAPI()
    app.add_middleware(CorrelationIdMiddleware)
    limiter = create_limiter()
    register_exception_handlers(app)
    register_rate_limiting(app, limiter)

    app.state.jwt_secret = "test-secret-key-for-unit-test-only"
    app.state.api_auth_token = None
    app.state.auth_token_ttl_s = 3600
    app.state.user_store = InMemoryUserStore()

    auth_dep = make_api_auth_dependency(
        None, jwt_secret=app.state.jwt_secret, site="place2"
    )
    app.include_router(
        make_auth_router(
            auth_dep=auth_dep,
            site="place2",
            limiter=limiter,
            auth_rate_limit="2/minute",
        )
    )

    with TestClient(app) as client:
        for _ in range(2):
            r = client.post(
                "/api/auth/login",
                json={"username": "nobody", "password": "wrong"},
            )
            assert r.status_code == 401

        r3 = client.post(
            "/api/auth/login",
            json={"username": "nobody", "password": "wrong"},
        )
        assert r3.status_code == 429
        assert r3.json()["status"] == 429
        assert "Rate limit exceeded" in r3.json()["detail"]
