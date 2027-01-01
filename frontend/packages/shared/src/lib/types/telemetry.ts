import type { z } from "zod";
import type {
  BuildingCommandResponseSchema,
  BuildingSummarySchema,
  CommandStatusSchema,
  DeviceSummarySchema,
  ReadingPayloadSchema,
  TelemetrySummarySchema,
} from "../schemas/telemetry";

export type ReadingPayload = z.infer<typeof ReadingPayloadSchema>;
export type DeviceSummaryResponse = z.infer<typeof DeviceSummarySchema>;
export type BuildingSummaryResponse = z.infer<typeof BuildingSummarySchema>;
export type TelemetrySummaryResponse = z.infer<typeof TelemetrySummarySchema>;
export type CommandStatus = z.infer<typeof CommandStatusSchema>;
export type BuildingCommandResponse = z.infer<
  typeof BuildingCommandResponseSchema
>;

export interface BuildingCommandRequest {
  command_type: string;
  payload: Record<string, unknown>;
}
