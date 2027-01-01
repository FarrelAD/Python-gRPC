import type {
  BuildingCommandResponse,
  BuildingSummaryResponse,
  DeviceSummaryResponse,
  ReadingPayload,
} from "../../lib/types";
import { readJsonBody, requireMockUser, sendJson } from "../helpers.ts";
import { generateReading } from "../state.ts";
import type { MockRouteHandler } from "../types";

function buildTelemetrySummary(
  list: ReadingPayload[],
  buildingId: string | null,
  energyDeltaKwh: number
) {
  const count = Math.max(list.length, 1);
  return {
    building_id: buildingId,
    device_id: null,
    count: list.length,
    avg_voltage: list.reduce((s, r) => s + r.voltage, 0) / count,
    avg_current: list.reduce((s, r) => s + r.current, 0) / count,
    avg_active_power: list.reduce((s, r) => s + r.active_power, 0) / count,
    max_active_power: Math.max(0, ...list.map((r) => r.active_power)),
    energy_delta_kwh: energyDeltaKwh,
  };
}

/** Mock handlers for `/api/buildings/*`, `/api/devices`, and `/api/telemetry*`. */
export const handleTelemetryRoutes: MockRouteHandler = async (ctx) => {
  const { path, method, site, buildingId, state, url, req, res } = ctx;

  // Live SSE stream
  if (path === "/api/telemetry/live" && method === "GET") {
    if (!requireMockUser(ctx)) return true;

    const filterBldg =
      site === "place1" ? buildingId : url.searchParams.get("building_id");
    const filterDev = url.searchParams.get("device_id") ?? "*";

    res.writeHead(200, {
      "Content-Type": "text/event-stream",
      "Cache-Control": "no-cache",
      Connection: "keep-alive",
    });

    const emit = () => {
      const b = filterBldg ?? (Math.random() > 0.35 ? "BLDG-01" : "BLDG-02");
      const d =
        filterDev !== "*"
          ? filterDev
          : b === "BLDG-01"
            ? Math.random() > 0.5
              ? "ESP32-PZEM-01"
              : "ESP32-PZEM-02"
            : "ESP32-PZEM-03";
      const reading = generateReading(b, d, Date.now(), Math.random());
      state.readings.unshift(reading);
      if (state.readings.length > 100) state.readings.pop();
      res.write(`data: ${JSON.stringify(reading)}\n\n`);
    };

    emit();
    const timer = setInterval(emit, 2000);
    req.on("close", () => clearInterval(timer));
    return true;
  }

  // Buildings (Place 2)
  if (path === "/api/buildings" && method === "GET") {
    if (!requireMockUser(ctx)) return true;

    const bIds = ["BLDG-01", "BLDG-02"];
    const summaries: BuildingSummaryResponse[] = bIds.map((bId) => {
      const bReadings = state.readings.filter((r) => r.building_id === bId);
      const devs = new Set(bReadings.map((r) => r.device_id));
      const latestByDev = [...devs].map((d) =>
        bReadings.find((r) => r.device_id === d)!
      );
      return {
        building_id: bId,
        device_count: devs.size,
        reading_count: bReadings.length,
        latest_timestamp_ms: bReadings[0]?.timestamp_unix_ms ?? Date.now(),
        total_active_power_w: latestByDev.reduce(
          (s, r) => s + r.active_power,
          0
        ),
        total_energy_kwh: latestByDev.reduce((s, r) => s + r.energy, 0),
        avg_power_factor:
          latestByDev.reduce((s, r) => s + r.power_factor, 0) /
          Math.max(latestByDev.length, 1),
        is_streaming: true,
      };
    });
    sendJson(res, 200, summaries);
    return true;
  }

  const bldgSummaryMatch = /^\/api\/buildings\/([^/]+)\/summary$/.exec(path);
  if (bldgSummaryMatch && method === "GET") {
    if (!requireMockUser(ctx)) return true;
    const bId = decodeURIComponent(bldgSummaryMatch[1]);
    const list = state.readings.filter((r) => r.building_id === bId);
    sendJson(res, 200, buildTelemetrySummary(list, bId, 1.42));
    return true;
  }

  const cmdPostMatch = /^\/api\/buildings\/([^/]+)\/commands$/.exec(path);
  if (cmdPostMatch && method === "POST") {
    if (!requireMockUser(ctx)) return true;
    const bId = decodeURIComponent(cmdPostMatch[1]);
    const body = await readJsonBody(req);
    const cmdId = `cmd-${Date.now()}`;
    const cmd: BuildingCommandResponse = {
      command_id: cmdId,
      building_id: bId,
      command_type: String(body.command_type ?? "PING"),
      payload: (body.payload as Record<string, unknown>) ?? {},
      issued_at_unix_ms: Date.now(),
      status: "dispatched",
      ack_message: null,
      acked_at_unix_ms: null,
    };
    state.commands.set(cmdId, cmd);
    setTimeout(() => {
      const cur = state.commands.get(cmdId);
      if (cur) {
        state.commands.set(cmdId, {
          ...cur,
          status: "acked",
          ack_message: "Applied on mock Place 1 node",
          acked_at_unix_ms: Date.now(),
        });
      }
    }, 1500);
    sendJson(res, 200, cmd);
    return true;
  }

  const cmdGetMatch = /^\/api\/buildings\/([^/]+)\/commands\/([^/]+)$/.exec(
    path
  );
  if (cmdGetMatch && method === "GET") {
    if (!requireMockUser(ctx)) return true;
    const cmd = state.commands.get(decodeURIComponent(cmdGetMatch[2]));
    if (!cmd) {
      sendJson(res, 404, { detail: "Command not found" });
      return true;
    }
    sendJson(res, 200, cmd);
    return true;
  }

  // Devices & Telemetry
  if (path === "/api/devices" && method === "GET") {
    if (!requireMockUser(ctx)) return true;
    const bId =
      site === "place1" ? buildingId : url.searchParams.get("building_id");
    const filtered = bId
      ? state.readings.filter((r) => r.building_id === bId)
      : state.readings;
    const seen = new Set<string>();
    const devices: DeviceSummaryResponse[] = [];
    for (const r of filtered) {
      if (seen.has(r.device_id)) continue;
      seen.add(r.device_id);
      devices.push({
        device_id: r.device_id,
        building_id: r.building_id,
        device_type: r.device_type,
        last_seen_unix_ms: r.timestamp_unix_ms ?? Date.now(),
        latest_reading: r,
      });
    }
    sendJson(res, 200, devices);
    return true;
  }

  if (path === "/api/telemetry" && method === "GET") {
    if (!requireMockUser(ctx)) return true;
    const bId =
      site === "place1" ? buildingId : url.searchParams.get("building_id");
    const limit = Number(url.searchParams.get("limit") ?? 50);
    const filtered = bId
      ? state.readings.filter((r) => r.building_id === bId)
      : state.readings;
    sendJson(res, 200, filtered.slice(0, limit));
    return true;
  }

  if (path === "/api/telemetry/summary" && method === "GET") {
    if (!requireMockUser(ctx)) return true;
    const bId =
      site === "place1" ? buildingId : url.searchParams.get("building_id");
    const list = bId
      ? state.readings.filter((r) => r.building_id === bId)
      : state.readings;
    sendJson(res, 200, buildTelemetrySummary(list, bId ?? null, 0.85));
    return true;
  }

  return false;
};
