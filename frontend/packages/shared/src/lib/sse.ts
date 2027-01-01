import { buildApiUrl, getAuthHeaders } from "./api";
import { ReadingPayloadSchema } from "./schemas";
import type { ReadingPayload } from "./types";

export type StreamStatus = "connecting" | "live" | "reconnecting" | "error";

export interface SubscribeLiveOptions {
  buildingId?: string;
  deviceId?: string;
  onReading: (reading: ReadingPayload) => void;
  onStatusChange?: (status: StreamStatus, message?: string) => void;
}

/**
 * Parse a single raw SSE event block and validate its JSON payload with Zod.
 */
export function parseSseEventReading(rawEvent: string): ReadingPayload | null {
  const dataLines = rawEvent
    .split(/\r?\n/)
    .filter((line) => line.startsWith("data:"))
    .map((line) => line.slice(5).trimStart());

  if (dataLines.length === 0) return null;
  try {
    const raw: unknown = JSON.parse(dataLines.join("\n"));
    const parsed = ReadingPayloadSchema.safeParse(raw);
    return parsed.success ? parsed.data : null;
  } catch {
    return null;
  }
}

/**
 * Fetch-based SSE client so Bearer auth headers work identically to REST calls
 * (browser native EventSource cannot send custom Authorization headers).
 */
export function subscribeLiveTelemetry({
  buildingId,
  deviceId = "*",
  onReading,
  onStatusChange,
}: SubscribeLiveOptions): () => void {
  const controller = new AbortController();
  let attempt = 0;

  const connect = async () => {
    while (!controller.signal.aborted) {
      onStatusChange?.(attempt === 0 ? "connecting" : "reconnecting");
      const url = buildApiUrl("/api/telemetry/live", {
        device_id: deviceId,
        building_id: buildingId,
      });

      try {
        const res = await fetch(url, {
          headers: {
            Accept: "text/event-stream",
            ...getAuthHeaders(),
          },
          signal: controller.signal,
          cache: "no-store",
        });

        if (!res.ok || !res.body) {
          throw new Error(`SSE HTTP ${res.status}`);
        }

        attempt = 0;
        onStatusChange?.("live");

        const reader = res.body.getReader();
        const decoder = new TextDecoder();
        let buffer = "";

        while (!controller.signal.aborted) {
          const { done, value } = await reader.read();
          if (done) break;

          buffer += decoder.decode(value, { stream: true });
          const events = buffer.split(/\r?\n\r?\n/);
          buffer = events.pop() ?? "";

          for (const rawEvent of events) {
            const reading = parseSseEventReading(rawEvent);
            if (reading) onReading(reading);
          }
        }
      } catch (err) {
        if (controller.signal.aborted) return;
        attempt += 1;
        const msg = err instanceof Error ? err.message : "Stream disconnected";
        onStatusChange?.("error", msg);
      }

      if (controller.signal.aborted) return;
      const delayMs = Math.min(1000 * 2 ** Math.min(attempt, 4), 15000);
      await new Promise((resolve) => setTimeout(resolve, delayMs));
    }
  };

  void connect();

  return () => {
    controller.abort();
  };
}
