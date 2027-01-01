import type {
  BuildingCommandResponse,
  ReadingPayload,
  SiteType,
} from "../lib/types";
import type { MockState, MockUser } from "./types";

/** Generate a deterministic-ish sinusoidal PZEM telemetry reading. */
export function generateReading(
  buildingId: string,
  deviceId: string,
  tsMs: number,
  seedOffset = 0
): ReadingPayload {
  const wave = Math.sin(tsMs / 4000 + seedOffset);
  const voltage = Number((230 + wave * 2.4).toFixed(1));
  const current = Number(
    (3.8 + Math.abs(wave) * 2.1 + seedOffset * 0.4).toFixed(2)
  );
  const pf = Number((0.95 + Math.abs(wave) * 0.04).toFixed(2));
  const activePower = Number((voltage * current * pf).toFixed(1));
  return {
    device_id: deviceId,
    building_id: buildingId,
    device_type: "PZEM-004T",
    timestamp_unix_ms: tsMs,
    voltage,
    current,
    active_power: activePower,
    energy: Number((18.4 + seedOffset * 5.2).toFixed(3)),
    frequency: Number((50 + wave * 0.05).toFixed(2)),
    power_factor: pf,
  };
}

function makeInitialReadings(
  site: SiteType,
  buildingId: string
): ReadingPayload[] {
  const now = Date.now();
  const list: ReadingPayload[] = [];
  const devices =
    site === "place1"
      ? [
          { b: buildingId, d: "ESP32-PZEM-01", s: 0 },
          { b: buildingId, d: "ESP32-PZEM-02", s: 1 },
        ]
      : [
          { b: "BLDG-01", d: "ESP32-PZEM-01", s: 0 },
          { b: "BLDG-01", d: "ESP32-PZEM-02", s: 1 },
          { b: "BLDG-02", d: "ESP32-PZEM-03", s: 2 },
        ];

  for (let i = 0; i < 12; i++) {
    const ts = now - i * 5000;
    for (const item of devices) {
      list.push(generateReading(item.b, item.d, ts, item.s + i * 0.2));
    }
  }
  return list;
}

/** Create an isolated in-memory mock state for a Vite dev server or unit test. */
export function createMockState(
  site: SiteType,
  buildingId = "BLDG-01"
): MockState {
  const users = new Map<string, MockUser>([
    [
      "admin",
      {
        username: "admin",
        password: "admin",
        role: "admin",
        allowed_buildings: ["*"],
        is_active: true,
      },
    ],
    [
      "company",
      {
        username: "company",
        password: "company",
        role: "company_manager",
        allowed_buildings: ["*"],
        is_active: true,
      },
    ],
    [
      "tech",
      {
        username: "tech",
        password: "tech",
        role: "operator",
        allowed_buildings: ["*"],
        is_active: true,
      },
    ],
    [
      "mgr1",
      {
        username: "mgr1",
        password: "mgr1",
        role: "building_manager",
        allowed_buildings: ["BLDG-01"],
        is_active: true,
      },
    ],
  ]);

  return {
    users,
    commands: new Map<string, BuildingCommandResponse>(),
    readings: makeInitialReadings(site, buildingId),
  };
}
