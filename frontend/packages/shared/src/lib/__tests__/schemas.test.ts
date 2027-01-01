import { describe, expect, it } from "vitest";

import {
  BuildingSummarySchema,
  LoginResponseSchema,
  ReadinessResponseSchema,
  ReadingPayloadSchema,
} from "../schemas";

describe("Zod API schemas", () => {
  it("validates a valid ReadingPayload", () => {
    const valid = {
      device_id: "ESP32-PZEM-01",
      building_id: "BLDG-01",
      device_type: "PZEM-004T",
      timestamp_unix_ms: 1798777000000,
      voltage: 230.5,
      current: 4.2,
      active_power: 920.0,
      energy: 12.345,
      frequency: 50.0,
      power_factor: 0.95,
    };
    expect(ReadingPayloadSchema.parse(valid)).toEqual(valid);
  });

  it("rejects ReadingPayload with missing required fields", () => {
    const invalid = { device_id: "ESP32-PZEM-01", voltage: "bad" };
    expect(ReadingPayloadSchema.safeParse(invalid).success).toBe(false);
  });

  it("validates BuildingSummaryResponse and ReadinessResponse", () => {
    expect(
      BuildingSummarySchema.parse({
        building_id: "BLDG-01",
        device_count: 2,
        reading_count: 100,
        latest_timestamp_ms: 1798777000000,
        total_active_power_w: 1500.5,
        total_energy_kwh: 42.1,
        avg_power_factor: 0.97,
        is_streaming: true,
      }).is_streaming
    ).toBe(true);

    expect(
      ReadinessResponseSchema.parse({
        status: "degraded",
        checks: { database: "ok", mqtt: "disconnected" },
      }).status
    ).toBe("degraded");
  });

  it("validates LoginResponse roles", () => {
    const res = LoginResponseSchema.safeParse({
      access_token: "jwt-token",
      token_type: "bearer",
      expires_in_s: 3600,
      user: {
        username: "mgr1",
        role: "building_manager",
        allowed_buildings: ["BLDG-01"],
      },
    });
    expect(res.success).toBe(true);
  });
});
