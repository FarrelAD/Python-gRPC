"""Lifecycle, health, signal, and CLI helpers for the Telemetry Collector."""

from __future__ import annotations

import argparse
import asyncio
import logging
import signal
from collections.abc import Callable
from typing import Any

import grpc
from grpc_health.v1 import health, health_pb2, health_pb2_grpc

from python_grpc.apps.collector.config import (
    COLLECTOR_HOST,
    COLLECTOR_PORT,
    DATABASE_URL,
    LOG_LEVEL,
    MQTT_BROKER_HOST,
    MQTT_BROKER_PORT,
    MQTT_CA_CERT_PATH,
    MQTT_PASSWORD,
    MQTT_TLS_ENABLED,
    MQTT_TLS_INSECURE,
    MQTT_TOPIC,
    MQTT_USERNAME,
)
from python_grpc.apps.collector.mqtt_consumer import CollectorMQTTConsumer
from python_grpc.apps.collector.servicer import DeviceTelemetryServicer
from python_grpc.core.storage import (
    InMemoryTelemetryRepository,
    PostgresTelemetryRepository,
    TelemetryRepository,
)
from python_grpc.proto import pzem_004t_pb2_grpc

logger = logging.getLogger("telemetry_collector_server")


async def create_repository(database_url: str | None) -> TelemetryRepository:
    """Initialize PostgreSQL repository when configured, otherwise in-memory."""
    if not database_url:
        logger.info("No DATABASE_URL configured; using in-memory repository.")
        return InMemoryTelemetryRepository()
    pg_repo = PostgresTelemetryRepository(database_url)
    await pg_repo.ensure_schema()
    logger.info("Initialized PostgreSQL telemetry repository.")
    return pg_repo


def configure_health(
    server: grpc.aio.Server, *, has_postgres: bool
) -> health.HealthServicer:
    """Register grpc.health.v1 servicer and set initial service statuses."""
    health_servicer = health.HealthServicer()
    health_pb2_grpc.add_HealthServicer_to_server(health_servicer, server)
    service_name = pzem_004t_pb2_grpc.DeviceTelemetryServicer.__name__
    health_servicer.set("", health_pb2.HealthCheckResponse.SERVING)
    health_servicer.set(service_name, health_pb2.HealthCheckResponse.SERVING)
    if has_postgres:
        health_servicer.set("postgres", health_pb2.HealthCheckResponse.SERVING)
    return health_servicer


def mark_not_serving(
    health_servicer: health.HealthServicer,
    *,
    has_mqtt: bool,
    has_postgres: bool,
) -> None:
    """Mark all registered gRPC health services as NOT_SERVING for graceful drain."""
    service_name = pzem_004t_pb2_grpc.DeviceTelemetryServicer.__name__
    for name in ("", service_name):
        health_servicer.set(name, health_pb2.HealthCheckResponse.NOT_SERVING)
    if has_mqtt:
        health_servicer.set("mqtt", health_pb2.HealthCheckResponse.NOT_SERVING)
    if has_postgres:
        health_servicer.set("postgres", health_pb2.HealthCheckResponse.NOT_SERVING)


def start_mqtt_consumer(
    servicer: DeviceTelemetryServicer,
    health_servicer: health.HealthServicer,
    mqtt_host: str | None,
    mqtt_port: int,
    mqtt_topic: str,
) -> CollectorMQTTConsumer | None:
    """Start the embedded MQTT consumer if a broker host is configured."""
    if not mqtt_host:
        return None
    health_servicer.set("mqtt", health_pb2.HealthCheckResponse.NOT_SERVING)

    def _on_mqtt_status(connected: bool) -> None:
        status = (
            health_pb2.HealthCheckResponse.SERVING
            if connected
            else health_pb2.HealthCheckResponse.NOT_SERVING
        )
        health_servicer.set("mqtt", status)

    consumer = CollectorMQTTConsumer(
        servicer=servicer,
        broker_host=mqtt_host,
        broker_port=mqtt_port,
        topic=mqtt_topic,
        on_status_change=_on_mqtt_status,
        loop=asyncio.get_running_loop(),
        username=MQTT_USERNAME,
        password=MQTT_PASSWORD,
        tls_enabled=MQTT_TLS_ENABLED,
        ca_cert_path=MQTT_CA_CERT_PATH,
        tls_insecure=MQTT_TLS_INSECURE,
    )
    consumer.start()
    return consumer


async def wait_for_stop(server: grpc.aio.Server, on_stop: Callable[[], None]) -> None:
    """Wait until either SIGINT/SIGTERM is received or the gRPC server terminates."""
    stop_event = asyncio.Event()
    loop = asyncio.get_running_loop()

    def _trigger_stop(*_args: Any) -> None:
        logger.info("Shutdown signal received, initiating graceful termination...")
        on_stop()
        stop_event.set()

    try:
        for sig in (signal.SIGINT, signal.SIGTERM):
            loop.add_signal_handler(sig, _trigger_stop)
    except NotImplementedError, AttributeError:
        pass

    server_task = asyncio.create_task(server.wait_for_termination())
    stop_task = asyncio.create_task(stop_event.wait())
    _done, pending = await asyncio.wait(
        [server_task, stop_task],
        return_when=asyncio.FIRST_COMPLETED,
    )
    for task in pending:
        task.cancel()


def parse_args() -> argparse.Namespace:
    """Parse CLI arguments for the Telemetry Collector service."""
    parser = argparse.ArgumentParser(
        description="PZEM-004t gRPC Telemetry Collector Service"
    )
    parser.add_argument(
        "--host", default=COLLECTOR_HOST, help="Host address to bind to"
    )
    parser.add_argument(
        "--port", type=int, default=COLLECTOR_PORT, help="Port to listen on"
    )
    parser.add_argument(
        "--mqtt-host",
        default=MQTT_BROKER_HOST,
        help="Optional MQTT broker host to subscribe to sensor readings",
    )
    parser.add_argument(
        "--mqtt-port", type=int, default=MQTT_BROKER_PORT, help="MQTT broker port"
    )
    parser.add_argument(
        "--mqtt-topic",
        default=MQTT_TOPIC,
        help="MQTT topic filter to subscribe to",
    )
    parser.add_argument(
        "--database-url",
        default=DATABASE_URL,
        help="Optional PostgreSQL connection URL for persistent storage",
    )
    parser.add_argument(
        "--log-level",
        default=LOG_LEVEL,
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        help="Logging level",
    )
    return parser.parse_args()
