"""Place 2 External Service (FastAPI + embedded gRPC Server)."""

from oyivolt_mbem.apps.external_service.app import app, create_app, main

__all__ = ["app", "create_app", "main"]
