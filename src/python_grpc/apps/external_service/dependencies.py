"""FastAPI dependency injection helpers for Place 2 External Service."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Request

from python_grpc.core.common.servicer import DeviceTelemetryServicer
from python_grpc.core.storage import TelemetryRepository


def get_repository(request: Request) -> TelemetryRepository:
    return request.app.state.repo  # type: ignore[no-any-return]


def get_servicer(request: Request) -> DeviceTelemetryServicer:
    return request.app.state.servicer  # type: ignore[no-any-return]


def get_grpc_port(request: Request) -> int:
    return int(request.app.state.grpc_port)


RepoDep = Annotated[TelemetryRepository, Depends(get_repository)]
ServicerDep = Annotated[DeviceTelemetryServicer, Depends(get_servicer)]
GrpcPortDep = Annotated[int, Depends(get_grpc_port)]
