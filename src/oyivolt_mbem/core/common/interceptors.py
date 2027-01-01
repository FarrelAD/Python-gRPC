"""Shared gRPC interceptors for telemetry microservices."""

# pyrefly: ignore-errors[bad-override, missing-override-decorator, direct-abstract-base-instantiation, bad-argument-type, implicit-any-empty-container]

from __future__ import annotations

import hmac
import logging
import time
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Any

import grpc
from grpc.aio import (
    ClientCallDetails,
    Metadata,
    ServerInterceptor,
    StreamStreamClientInterceptor,
    StreamUnaryClientInterceptor,
    UnaryStreamClientInterceptor,
    UnaryUnaryClientInterceptor,
)

logger = logging.getLogger(__name__)

REQUEST_ID_HEADER = "x-request-id"
CLIENT_VERSION_HEADER = "x-client-version"


class RequestIdClientInterceptor(
    UnaryUnaryClientInterceptor,
    UnaryStreamClientInterceptor,
    StreamUnaryClientInterceptor,
    StreamStreamClientInterceptor,
):
    """Injects a unique request-id header into outgoing gRPC calls if not already present."""

    def __init__(self, client_version: str = "1.0.0") -> None:
        self.client_version = client_version

    def _inject_metadata(
        self, client_call_details: ClientCallDetails
    ) -> ClientCallDetails:
        metadata = Metadata(*tuple(client_call_details.metadata or ()))
        if REQUEST_ID_HEADER not in metadata:
            metadata.add(REQUEST_ID_HEADER, str(uuid.uuid4()))
        metadata.add(CLIENT_VERSION_HEADER, self.client_version)

        return ClientCallDetails(
            method=client_call_details.method,
            timeout=client_call_details.timeout,
            metadata=metadata,
            credentials=client_call_details.credentials,
            wait_for_ready=client_call_details.wait_for_ready,
        )

    async def intercept_unary_unary(
        self,
        continuation: Callable[[ClientCallDetails, Any], Awaitable[Any]],
        client_call_details: ClientCallDetails,
        request: Any,
    ) -> Any:
        new_details = self._inject_metadata(client_call_details)
        return await continuation(new_details, request)

    async def intercept_unary_stream(
        self,
        continuation: Callable[[ClientCallDetails, Any], Awaitable[AsyncIterator[Any]]],
        client_call_details: ClientCallDetails,
        request: Any,
    ) -> AsyncIterator[Any]:
        new_details = self._inject_metadata(client_call_details)
        return await continuation(new_details, request)

    async def intercept_stream_unary(
        self,
        continuation: Callable[[ClientCallDetails, AsyncIterator[Any]], Awaitable[Any]],
        client_call_details: ClientCallDetails,
        request_iterator: AsyncIterator[Any],
    ) -> Any:
        new_details = self._inject_metadata(client_call_details)
        return await continuation(new_details, request_iterator)

    async def intercept_stream_stream(
        self,
        continuation: Callable[
            [ClientCallDetails, AsyncIterator[Any]], Awaitable[AsyncIterator[Any]]
        ],
        client_call_details: ClientCallDetails,
        request_iterator: AsyncIterator[Any],
    ) -> AsyncIterator[Any]:
        new_details = self._inject_metadata(client_call_details)
        return await continuation(new_details, request_iterator)


class ServerLoggingAndRecoveryInterceptor(ServerInterceptor):
    """Server-side interceptor that logs RPC metrics (method, duration, peer, status)

    and catches unexpected unhandled exceptions, returning standard gRPC status codes.
    """

    async def intercept_service(
        self,
        continuation: Callable[[grpc.HandlerCallDetails], Awaitable[Any]],
        handler_call_details: grpc.HandlerCallDetails,
    ) -> Any:
        handler = await continuation(handler_call_details)
        if handler is None:
            return None

        # Extract request id
        request_id = "unknown"
        if handler_call_details.invocation_metadata:
            for k, v in handler_call_details.invocation_metadata:
                if k.lower() == REQUEST_ID_HEADER:
                    request_id = str(v)
                    break

        method = handler_call_details.method

        if handler.unary_unary:
            unary_unary_fn = handler.unary_unary

            async def logged_unary_unary(
                request: Any, context: grpc.aio.ServicerContext[Any, Any]
            ) -> Any:
                start = time.perf_counter()
                peer = context.peer()
                try:
                    res_raw = unary_unary_fn(request, context)
                    if hasattr(res_raw, "__await__"):
                        res = await res_raw
                    else:
                        res = res_raw

                    duration_ms = (time.perf_counter() - start) * 1000.0
                    logger.info(
                        "gRPC Unary OK method=%s peer=%s req_id=%s duration=%.2fms",
                        method,
                        peer,
                        request_id,
                        duration_ms,
                    )
                    return res
                except grpc.RpcError:
                    raise
                except Exception as exc:  # noqa: BLE001
                    duration_ms = (time.perf_counter() - start) * 1000.0
                    logger.exception(
                        "gRPC Unary ERROR method=%s peer=%s req_id=%s duration=%.2fms err=%s",
                        method,
                        peer,
                        request_id,
                        duration_ms,
                        exc,
                    )
                    await context.abort(
                        grpc.StatusCode.INTERNAL, f"Internal server error: {exc}"
                    )

            return grpc.unary_unary_rpc_method_handler(
                logged_unary_unary,
                request_deserializer=handler.request_deserializer,
                response_serializer=handler.response_serializer,
            )

        if handler.stream_unary:
            stream_unary_fn = handler.stream_unary

            async def logged_stream_unary(
                request_iterator: AsyncIterator[Any],
                context: grpc.aio.ServicerContext[Any, Any],
            ) -> Any:
                start = time.perf_counter()
                peer = context.peer()
                try:
                    res_raw = stream_unary_fn(request_iterator, context)
                    res = await res_raw if hasattr(res_raw, "__await__") else res_raw
                    duration_ms = (time.perf_counter() - start) * 1000.0
                    logger.info(
                        "gRPC StreamUnary OK method=%s peer=%s req_id=%s duration=%.2fms",
                        method,
                        peer,
                        request_id,
                        duration_ms,
                    )
                    return res
                except grpc.RpcError:
                    raise
                except Exception as exc:  # noqa: BLE001
                    duration_ms = (time.perf_counter() - start) * 1000.0
                    logger.exception(
                        "gRPC StreamUnary ERROR method=%s peer=%s req_id=%s duration=%.2fms err=%s",
                        method,
                        peer,
                        request_id,
                        duration_ms,
                        exc,
                    )
                    await context.abort(
                        grpc.StatusCode.INTERNAL, f"Internal server error: {exc}"
                    )

            return grpc.stream_unary_rpc_method_handler(
                logged_stream_unary,
                request_deserializer=handler.request_deserializer,
                response_serializer=handler.response_serializer,
            )

        if handler.stream_stream:
            stream_stream_fn = handler.stream_stream

            async def logged_stream_stream(
                request_iterator: AsyncIterator[Any],
                context: grpc.aio.ServicerContext[Any, Any],
            ) -> AsyncIterator[Any]:
                start = time.perf_counter()
                peer = context.peer()
                logger.info(
                    "gRPC StreamStream START method=%s peer=%s req_id=%s",
                    method,
                    peer,
                    request_id,
                )
                try:
                    async for item in stream_stream_fn(request_iterator, context):
                        yield item
                    duration_ms = (time.perf_counter() - start) * 1000.0
                    logger.info(
                        "gRPC StreamStream END method=%s peer=%s req_id=%s duration=%.2fms",
                        method,
                        peer,
                        request_id,
                        duration_ms,
                    )
                except grpc.RpcError:
                    raise
                except Exception as exc:  # noqa: BLE001
                    duration_ms = (time.perf_counter() - start) * 1000.0
                    logger.exception(
                        "gRPC StreamStream ERROR method=%s peer=%s req_id=%s duration=%.2fms err=%s",
                        method,
                        peer,
                        request_id,
                        duration_ms,
                        exc,
                    )
                    await context.abort(
                        grpc.StatusCode.INTERNAL, f"Internal server error: {exc}"
                    )

            return grpc.stream_stream_rpc_method_handler(
                logged_stream_stream,
                request_deserializer=handler.request_deserializer,
                response_serializer=handler.response_serializer,
            )

        return handler


AUTH_HEADER = "authorization"
BUILDING_ID_HEADER = "x-building-id"


class AuthClientInterceptor(
    UnaryUnaryClientInterceptor,
    UnaryStreamClientInterceptor,
    StreamUnaryClientInterceptor,
    StreamStreamClientInterceptor,
):
    """Injects `authorization: Bearer <token>` and optional `x-building-id` into outgoing gRPC calls."""

    def __init__(self, token: str, building_id: str | None = None) -> None:
        self._bearer = f"Bearer {token}"
        self._building_id = building_id

    def _inject(self, client_call_details: ClientCallDetails) -> ClientCallDetails:
        metadata = Metadata(*tuple(client_call_details.metadata or ()))
        metadata.add(AUTH_HEADER, self._bearer)
        if self._building_id:
            metadata.add(BUILDING_ID_HEADER, self._building_id)
        return ClientCallDetails(
            method=client_call_details.method,
            timeout=client_call_details.timeout,
            metadata=metadata,
            credentials=client_call_details.credentials,
            wait_for_ready=client_call_details.wait_for_ready,
        )

    async def intercept_unary_unary(
        self,
        continuation: Callable[[ClientCallDetails, Any], Awaitable[Any]],
        client_call_details: ClientCallDetails,
        request: Any,
    ) -> Any:
        return await continuation(self._inject(client_call_details), request)

    async def intercept_unary_stream(
        self,
        continuation: Callable[[ClientCallDetails, Any], Awaitable[AsyncIterator[Any]]],
        client_call_details: ClientCallDetails,
        request: Any,
    ) -> AsyncIterator[Any]:
        return await continuation(self._inject(client_call_details), request)

    async def intercept_stream_unary(
        self,
        continuation: Callable[[ClientCallDetails, AsyncIterator[Any]], Awaitable[Any]],
        client_call_details: ClientCallDetails,
        request_iterator: AsyncIterator[Any],
    ) -> Any:
        return await continuation(self._inject(client_call_details), request_iterator)

    async def intercept_stream_stream(
        self,
        continuation: Callable[
            [ClientCallDetails, AsyncIterator[Any]], Awaitable[AsyncIterator[Any]]
        ],
        client_call_details: ClientCallDetails,
        request_iterator: AsyncIterator[Any],
    ) -> AsyncIterator[Any]:
        return await continuation(self._inject(client_call_details), request_iterator)


class ServerAuthInterceptor(ServerInterceptor):
    """Validates Bearer token on incoming gRPC calls (exempting grpc.health.v1).

    Supports both a shared fallback `expected_token` and per-building tokens
    keyed by `x-building-id` metadata (`building_tokens`).
    """

    def __init__(
        self,
        expected_token: str | None = None,
        *,
        building_tokens: dict[str, str] | None = None,
    ) -> None:
        self._expected_token = expected_token
        self._building_tokens = building_tokens or {}

    async def intercept_service(
        self,
        continuation: Callable[[grpc.HandlerCallDetails], Awaitable[Any]],
        handler_call_details: grpc.HandlerCallDetails,
    ) -> Any:
        if not self._expected_token and not self._building_tokens:
            return await continuation(handler_call_details)

        if handler_call_details.method.startswith("/grpc.health.v1.Health/"):
            return await continuation(handler_call_details)

        provided = ""
        building_id = ""
        if handler_call_details.invocation_metadata:
            for k, v in handler_call_details.invocation_metadata:
                key_lower = k.lower()
                if key_lower == AUTH_HEADER:
                    provided = str(v)
                elif key_lower == BUILDING_ID_HEADER:
                    building_id = str(v)

        expected: str | None = None
        if building_id and building_id in self._building_tokens:
            expected = self._building_tokens[building_id]
        elif self._expected_token:
            expected = self._expected_token

        expected_header = f"Bearer {expected}" if expected else ""
        if not expected or not hmac.compare_digest(provided, expected_header):
            logger.warning(
                "gRPC UNAUTHENTICATED method=%s building=%s",
                handler_call_details.method,
                building_id or "<none>",
            )

            async def _unauthenticated(
                _request: Any, context: grpc.aio.ServicerContext[Any, Any]
            ) -> Any:
                await context.abort(
                    grpc.StatusCode.UNAUTHENTICATED,
                    "Missing or invalid gRPC Bearer token",
                )

            return grpc.unary_unary_rpc_method_handler(_unauthenticated)

        return await continuation(handler_call_details)
