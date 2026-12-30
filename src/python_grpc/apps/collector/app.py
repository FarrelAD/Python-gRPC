"""Async gRPC telemetry collector application bootstrap."""

from __future__ import annotations

import asyncio
import logging
import sys

import grpc

from python_grpc.apps.collector.lifecycle import (
    configure_health,
    create_repository,
    mark_not_serving,
    parse_args,
    start_mqtt_consumer,
    wait_for_stop,
)
from python_grpc.apps.collector.servicer import DeviceTelemetryServicer
from python_grpc.core.common.config import DEFAULT_GRPC_CHANNEL_OPTIONS
from python_grpc.core.common.interceptors import ServerLoggingAndRecoveryInterceptor
from python_grpc.proto import pzem_004t_pb2_grpc

logger = logging.getLogger("telemetry_collector_server")


async def serve(
    host: str = "0.0.0.0",
    port: int = 50051,
    mqtt_host: str | None = None,
    mqtt_port: int = 1883,
    mqtt_topic: str = "devices/+/telemetry",
    database_url: str | None = None,
) -> None:
    """Start the gRPC telemetry collector server and manage its lifecycle."""
    repository = await create_repository(database_url)
    server = grpc.aio.server(
        interceptors=[ServerLoggingAndRecoveryInterceptor()],
        options=DEFAULT_GRPC_CHANNEL_OPTIONS,
    )
    servicer = DeviceTelemetryServicer(repository=repository)
    pzem_004t_pb2_grpc.add_DeviceTelemetryServicer_to_server(servicer, server)
    health_servicer = configure_health(server, has_postgres=bool(database_url))

    listen_addr = f"{host}:{port}"
    server.add_insecure_port(listen_addr)
    await server.start()
    logger.info("Collector service started on %s (Health check enabled)", listen_addr)

    mqtt_consumer = start_mqtt_consumer(
        servicer, health_servicer, mqtt_host, mqtt_port, mqtt_topic
    )
    try:
        await wait_for_stop(
            server,
            lambda: mark_not_serving(
                health_servicer,
                has_mqtt=bool(mqtt_host),
                has_postgres=bool(database_url),
            ),
        )
    finally:
        if mqtt_consumer is not None:
            mqtt_consumer.stop()
        logger.info("Stopping gRPC server with 5s grace period...")
        await server.stop(grace=5.0)
        await repository.close()
        logger.info("Collector service stopped cleanly.")


def main() -> None:
    args = parse_args()
    logging.basicConfig(
        level=getattr(logging, args.log_level),
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    try:
        loop_factory = (
            asyncio.SelectorEventLoop
            if sys.platform == "win32" and args.database_url
            else None
        )
        asyncio.run(
            serve(
                host=args.host,
                port=args.port,
                mqtt_host=args.mqtt_host,
                mqtt_port=args.mqtt_port,
                mqtt_topic=args.mqtt_topic,
                database_url=args.database_url,
            ),
            loop_factory=loop_factory,
        )
    except KeyboardInterrupt:
        logger.info("Application interrupted by user.")
