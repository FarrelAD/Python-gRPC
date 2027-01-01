import { describe, expect, it } from "vitest";

import { parseSseEventReading } from "../sse";

describe("parseSseEventReading", () => {
  it("parses valid SSE data event into ReadingPayload", () => {
    const raw = [
      "event: message",
      'data: {"device_id":"ESP32-01","building_id":"BLDG-01","device_type":"PZEM-004T","timestamp_unix_ms":1798777000000,"voltage":229.8,"current":1.5,"active_power":340.0,"energy":1.2,"frequency":50.0,"power_factor":0.98}',
    ].join("\n");

    const parsed = parseSseEventReading(raw);
    expect(parsed).not.toBeNull();
    expect(parsed?.device_id).toBe("ESP32-01");
    expect(parsed?.active_power).toBe(340.0);
  });

  it("ignores keepalive comments and invalid JSON/schema payloads", () => {
    expect(parseSseEventReading(": keepalive")).toBeNull();
    expect(parseSseEventReading("data: {not-json")).toBeNull();
    expect(parseSseEventReading('data: {"device_id":"x"}')).toBeNull();
  });
});
