"""Site telemetry ingestion, query, and LAN SSE module."""

from oyivolt_mbem.apps.site_service.telemetry.router import router
from oyivolt_mbem.apps.site_service.telemetry.service import ingest_reading

__all__ = ["ingest_reading", "router"]
