"""In-memory telemetry repository used for unit tests and ephemeral runs."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence

from oyivolt_mbem.core.common.schemas import (
    DEFAULT_BUILDING_ID,
    BuildingSummaryResponse,
    TelemetrySummaryResponse,
)
from oyivolt_mbem.proto import pzem_004t_pb2


def compute_summary(
    reports: Sequence[pzem_004t_pb2.ReadingReport],
    device_id: str | None,
    building_id: str | None = None,
) -> TelemetrySummaryResponse:
    """Compute aggregated voltage, current, power, and energy delta stats."""
    if not reports:
        return TelemetrySummaryResponse(
            building_id=building_id,
            device_id=device_id,
            count=0,
            avg_voltage=0.0,
            avg_current=0.0,
            avg_active_power=0.0,
            max_active_power=0.0,
            energy_delta_kwh=0.0,
        )
    n = len(reports)
    energies = [r.energy for r in reports]
    return TelemetrySummaryResponse(
        building_id=building_id,
        device_id=device_id,
        count=n,
        avg_voltage=round(sum(r.voltage for r in reports) / n, 3),
        avg_current=round(sum(r.current for r in reports) / n, 3),
        avg_active_power=round(sum(r.active_power for r in reports) / n, 3),
        max_active_power=round(max(r.active_power for r in reports), 3),
        energy_delta_kwh=round(max(energies) - min(energies), 4),
    )


class InMemoryTelemetryRepository:
    """In-memory telemetry store with outbox tracking for unit tests."""

    def __init__(self) -> None:
        self._readings: list[pzem_004t_pb2.ReadingReport] = []
        self._synced_ids: set[int] = set()

    @property
    def readings(self) -> list[pzem_004t_pb2.ReadingReport]:
        return self._readings

    async def save_reading(self, report: pzem_004t_pb2.ReadingReport) -> int:
        self._readings.append(report)
        return len(self._readings)

    async def save_readings(
        self, reports: Sequence[pzem_004t_pb2.ReadingReport]
    ) -> int:
        self._readings.extend(reports)
        return len(reports)

    def _filter(
        self,
        device_id: str | None = None,
        start_ms: int | None = None,
        end_ms: int | None = None,
        building_id: str | None = None,
    ) -> list[pzem_004t_pb2.ReadingReport]:
        items = self._readings
        if building_id:
            items = [
                r
                for r in items
                if (r.building_id or DEFAULT_BUILDING_ID) == building_id
            ]
        if device_id:
            items = [r for r in items if r.device_id == device_id]
        if start_ms is not None:
            items = [r for r in items if r.timestamp_unix_ms >= start_ms]
        if end_ms is not None:
            items = [r for r in items if r.timestamp_unix_ms <= end_ms]
        return items

    async def list_readings(
        self,
        device_id: str | None = None,
        limit: int = 50,
        *,
        building_id: str | None = None,
        start_ms: int | None = None,
        end_ms: int | None = None,
        offset: int = 0,
    ) -> list[pzem_004t_pb2.ReadingReport]:
        items = list(reversed(self._filter(device_id, start_ms, end_ms, building_id)))
        return items[offset : offset + limit]

    async def list_devices(
        self, *, building_id: str | None = None
    ) -> list[pzem_004t_pb2.ReadingReport]:
        latest_by_device: dict[tuple[str, str], pzem_004t_pb2.ReadingReport] = {}
        for r in self._filter(building_id=building_id):
            b_id = r.building_id or DEFAULT_BUILDING_ID
            latest_by_device[(b_id, r.device_id)] = r
        return list(latest_by_device.values())

    async def get_latest_reading(
        self, device_id: str, *, building_id: str | None = None
    ) -> pzem_004t_pb2.ReadingReport | None:
        for r in reversed(self._filter(device_id=device_id, building_id=building_id)):
            return r
        return None

    async def get_summary(
        self,
        device_id: str | None = None,
        *,
        building_id: str | None = None,
        start_ms: int | None = None,
        end_ms: int | None = None,
    ) -> TelemetrySummaryResponse:
        return compute_summary(
            self._filter(device_id, start_ms, end_ms, building_id),
            device_id,
            building_id,
        )

    async def list_buildings(self) -> list[BuildingSummaryResponse]:
        by_building: dict[str, list[pzem_004t_pb2.ReadingReport]] = defaultdict(list)
        for r in self._readings:
            by_building[r.building_id or DEFAULT_BUILDING_ID].append(r)

        summaries: list[BuildingSummaryResponse] = []
        for b_id in sorted(by_building):
            reports = by_building[b_id]
            latest_by_device: dict[str, pzem_004t_pb2.ReadingReport] = {}
            for r in reports:
                latest_by_device[r.device_id] = r
            latest_vals = list(latest_by_device.values())
            summaries.append(
                BuildingSummaryResponse(
                    building_id=b_id,
                    device_count=len(latest_vals),
                    reading_count=len(reports),
                    latest_timestamp_ms=max(r.timestamp_unix_ms for r in reports),
                    total_active_power_w=round(
                        sum(r.active_power for r in latest_vals), 3
                    ),
                    total_energy_kwh=round(sum(r.energy for r in latest_vals), 4),
                    avg_power_factor=round(
                        sum(r.power_factor for r in reports) / len(reports), 3
                    ),
                )
            )
        return summaries

    async def list_unsynced(
        self, limit: int = 100
    ) -> list[tuple[int, pzem_004t_pb2.ReadingReport]]:
        unsynced: list[tuple[int, pzem_004t_pb2.ReadingReport]] = []
        for idx, r in enumerate(self._readings, start=1):
            if idx not in self._synced_ids:
                unsynced.append((idx, r))
                if len(unsynced) >= limit:
                    break
        return unsynced

    async def mark_synced(self, reading_id: int) -> None:
        self._synced_ids.add(reading_id)

    async def ping(self) -> bool:
        return True

    async def close(self) -> None:
        return None
