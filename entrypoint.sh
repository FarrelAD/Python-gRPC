#!/bin/sh
set -e

# ==============================================================================
# Unified Container Entrypoint Script
# Dispatches execution based on service name or executes custom commands.
# ==============================================================================

show_help() {
    echo "OyiVolt MBEM — Multi-Building Energy Monitoring Container"
    echo ""
    echo "Usage: docker run <image> [service_name|command] [args...]"
    echo ""
    echo "Available Services:"
    echo "  site             Run Site Service (MQTT + PostgreSQL + gRPC Push)"
    echo "  central          Run Central Service (FastAPI + gRPC Server)"
    echo "  sensor-node      Run simulated MQTT sensor node (ESP32 PZEM-004T)"
    echo "  migrate-site     Run Site Alembic migrations (alembic.site.ini)"
    echo "  migrate-central  Run Central Alembic migrations (alembic.central.ini)"
    echo "  help             Show this help message"
}

case "$1" in
    site|site-service)
        shift
        exec python -m oyivolt_mbem.apps.site_service "$@"
        ;;
    central|central-service)
        shift
        exec python -m oyivolt_mbem.apps.central_service "$@"
        ;;
    sensor-node|mqtt-sensor-node)
        shift
        exec python -m oyivolt_mbem.apps.mqtt_sensor_node "$@"
        ;;
    migrate-site)
        shift
        exec python -m alembic -c alembic.site.ini upgrade head "$@"
        ;;
    migrate-central)
        shift
        exec python -m alembic -c alembic.central.ini upgrade head "$@"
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
