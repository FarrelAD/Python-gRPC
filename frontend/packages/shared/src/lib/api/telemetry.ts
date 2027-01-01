import { z } from "zod";

import {
  BuildingCommandResponseSchema,
  BuildingSummarySchema,
  DeviceSummarySchema,
  ReadingPayloadSchema,
  TelemetrySummarySchema,
} from "../schemas";
import type {
  BuildingCommandRequest,
  BuildingCommandResponse,
  BuildingSummaryResponse,
  DeviceSummaryResponse,
  ReadingPayload,
  TelemetrySummaryResponse,
} from "../types";
import { requestJson } from "./client";

export function fetchBuildings(): Promise<BuildingSummaryResponse[]> {
  return requestJson("/api/buildings", z.array(BuildingSummarySchema));
}

export function fetchBuildingSummary(
  buildingId: string
): Promise<TelemetrySummaryResponse> {
  return requestJson(
    `/api/buildings/${encodeURIComponent(buildingId)}/summary`,
    TelemetrySummarySchema
  );
}

export function fetchDevices(
  buildingId?: string
): Promise<DeviceSummaryResponse[]> {
  return requestJson("/api/devices", z.array(DeviceSummarySchema), {
    params: { building_id: buildingId },
  });
}

export function fetchLatestReading(
  deviceId: string,
  buildingId?: string
): Promise<ReadingPayload> {
  return requestJson(
    `/api/devices/${encodeURIComponent(deviceId)}/latest`,
    ReadingPayloadSchema,
    { params: { building_id: buildingId } }
  );
}

export function fetchTelemetry(params: {
  building_id?: string;
  device_id?: string;
  start_ms?: number;
  end_ms?: number;
  limit?: number;
  offset?: number;
}): Promise<ReadingPayload[]> {
  return requestJson("/api/telemetry", z.array(ReadingPayloadSchema), {
    params,
  });
}

export function fetchTelemetrySummary(params: {
  building_id?: string;
  device_id?: string;
  start_ms?: number;
  end_ms?: number;
}): Promise<TelemetrySummaryResponse> {
  return requestJson("/api/telemetry/summary", TelemetrySummarySchema, {
    params,
  });
}

export function dispatchBuildingCommand(
  buildingId: string,
  body: BuildingCommandRequest
): Promise<BuildingCommandResponse> {
  return requestJson(
    `/api/buildings/${encodeURIComponent(buildingId)}/commands`,
    BuildingCommandResponseSchema,
    {
      method: "POST",
      body: JSON.stringify(body),
    }
  );
}

export function fetchCommandStatus(
  buildingId: string,
  commandId: string
): Promise<BuildingCommandResponse> {
  return requestJson(
    `/api/buildings/${encodeURIComponent(buildingId)}/commands/${encodeURIComponent(commandId)}`,
    BuildingCommandResponseSchema
  );
}
