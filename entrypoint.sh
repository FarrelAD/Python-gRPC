#!/bin/sh
set -e

# ==============================================================================
# Unified Container Entrypoint Script
# Dispatches execution based on service name or executes custom commands.
# ==============================================================================

show_help() {
    echo "Python gRPC & MQTT IoT 2-Site Container"
    echo ""
    echo "Usage: docker run <image> [service_name|command] [args...]"
    echo ""
    echo "Available Services:"
    echo "  onsite           Run Place 1 On-Site FastAPI (MQTT + PostgreSQL + gRPC Push)"
    echo "  external         Run Place 2 External FastAPI + gRPC Server"
    echo "  sensor-node      Run simulated MQTT sensor node (ESP32 PZEM-004T)"
    echo "  migrate          Run Alembic database migrations (upgrade head)"
    echo "  help             Show this help message"
}

case "$1" in
    onsite|onsite-fastapi)
        shift
        exec python -m python_grpc.apps.onsite_fastapi "$@"
        ;;
    external|external-service)
        shift
        exec python -m python_grpc.apps.external_service "$@"
        ;;
    sensor-node|mqtt-sensor-node)
        shift
        exec python -m python_grpc.apps.mqtt_sensor_node "$@"
        ;;
    migrate)
        shift
        exec python -m alembic upgrade head "$@"
        ;;
    help|--help|-h)
        show_help
        exit 0
        ;;
    "")
        echo "No command specified. Displaying usage:"
        show_help
        exit 1
        ;;
    *)
        exec "$@"
        ;;
esac
