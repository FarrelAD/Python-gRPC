"""FastAPI dependency injection helpers for Place 1 On-Site FastAPI."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Request

from oyivolt_mbem.apps.onsite_fastapi.grpc_forwarder import GrpcOutboundForwarder
from oyivolt_mbem.core.common.mqtt import AsyncMQTTConsumer
from oyivolt_mbem.core.common.pubsub import TelemetryPubSubHub
from oyivolt_mbem.core.storage import TelemetryRepository


def get_repository(request: Request) -> TelemetryRepository:
    return request.app.state.repo  # type: ignore[no-any-return]


def get_hub(request: Request) -> TelemetryPubSubHub:
    return request.app.state.hub  # type: ignore[no-any-return]


def get_forwarder(request: Request) -> GrpcOutboundForwarder | None:
    return request.app.state.forwarder  # type: ignore[no-any-return]


def get_mqtt_consumer(request: Request) -> AsyncMQTTConsumer | None:
    return request.app.state.mqtt_consumer  # type: ignore[no-any-return]


RepoDep = Annotated[TelemetryRepository, Depends(get_repository)]
HubDep = Annotated[TelemetryPubSubHub, Depends(get_hub)]
ForwarderDep = Annotated[GrpcOutboundForwarder | None, Depends(get_forwarder)]
MqttDep = Annotated[AsyncMQTTConsumer | None, Depends(get_mqtt_consumer)]
