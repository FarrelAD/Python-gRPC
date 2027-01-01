"""Centralized FastAPI exception handlers (RFC 9457 Problem Details + request_id)."""

from __future__ import annotations

import logging
from http import HTTPStatus
from typing import Any

from asgi_correlation_id import correlation_id  # type: ignore[import-untyped]
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger("oyivolt_mbem.errors")


def _problem_response(
    *,
    status_code: int,
    detail: Any,
    title: str | None = None,
    errors: list[Any] | None = None,
    headers: dict[str, str] | None = None,
    include_request_id_header: bool = False,
) -> JSONResponse:
    try:
        resolved_title = title or HTTPStatus(status_code).phrase
    except ValueError:
        resolved_title = "Error"

    cid = correlation_id.get()
    body: dict[str, Any] = {
        "type": f"https://httpstatuses.com/{status_code}",
        "title": resolved_title,
        "status": status_code,
        "detail": detail,
        "request_id": cid,
    }
    if errors is not None:
        body["errors"] = errors
    resp_headers = dict(headers) if headers else {}
    if (
        include_request_id_header
        and cid
        and "x-request-id" not in {k.lower() for k in resp_headers}
    ):
        resp_headers["X-Request-ID"] = cid
    return JSONResponse(status_code=status_code, content=body, headers=resp_headers)


def register_exception_handlers(app: FastAPI) -> None:
    """Register uniform exception handlers across the FastAPI application."""

    @app.exception_handler(StarletteHTTPException)
    async def _http_exception_handler(
        request: Request, exc: StarletteHTTPException
    ) -> JSONResponse:
        return _problem_response(
            status_code=exc.status_code,
            detail=exc.detail,
            headers=dict(exc.headers) if exc.headers else None,
        )

    @app.exception_handler(RequestValidationError)
    async def _validation_exception_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        return _problem_response(
            status_code=422,
            title="Validation Error",
            detail="Request validation failed",
            errors=list(exc.errors()),
        )

    @app.exception_handler(IntegrityError)
    async def _integrity_error_handler(
        request: Request, exc: IntegrityError
    ) -> JSONResponse:
        logger.warning(
            "Database integrity error on %s %s (request_id=%s): %s",
            request.method,
            request.url.path,
            correlation_id.get(),
            exc,
        )
        return _problem_response(
            status_code=409,
            title="Conflict",
            detail="Resource conflict or duplicate record",
        )

    @app.exception_handler(SQLAlchemyError)
    async def _sqlalchemy_error_handler(
        request: Request, exc: SQLAlchemyError
    ) -> JSONResponse:
        logger.exception(
            "Database error on %s %s (request_id=%s)",
            request.method,
            request.url.path,
            correlation_id.get(),
        )
        return _problem_response(
            status_code=503,
            title="Service Unavailable",
            detail="Database operation failed",
        )

    @app.exception_handler(Exception)
    async def _unhandled_exception_handler(
        request: Request, exc: Exception
    ) -> JSONResponse:
        logger.exception(
            "Unhandled error on %s %s (request_id=%s)",
            request.method,
            request.url.path,
            correlation_id.get(),
        )
        return _problem_response(
            status_code=500,
            title="Internal Server Error",
            detail="Internal server error",
            include_request_id_header=True,
        )
