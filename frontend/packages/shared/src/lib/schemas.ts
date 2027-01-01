import { z } from "zod";

export const UserRoleSchema = z.enum([
  "admin",
  "company_manager",
  "building_manager",
  "operator",
]);

export const SiteTypeSchema = z.enum(["place1", "place2"]);

export const AuthenticatedUserSchema = z.object({
  username: z.string(),
  role: UserRoleSchema,
  allowed_buildings: z.array(z.string()),
});

export const UserSummarySchema = z.object({
  username: z.string(),
  role: UserRoleSchema,
  allowed_buildings: z.array(z.string()),
  is_active: z.boolean(),
});

export const LoginResponseSchema = z.object({
  access_token: z.string(),
  token_type: z.string(),
  expires_in_s: z.number(),
  user: AuthenticatedUserSchema,
});

export const AuthStatusSchema = z.object({
  auth_required: z.boolean(),
  site: SiteTypeSchema,
  building_id: z.string().nullable(),
});

export const ReadingPayloadSchema = z.object({
  device_id: z.string(),
  building_id: z.string(),
  device_type: z.string(),
  timestamp_unix_ms: z.number().nullable(),
  voltage: z.number(),
  current: z.number(),
  active_power: z.number(),
  energy: z.number(),
  frequency: z.number(),
  power_factor: z.number(),
});

export const DeviceSummarySchema = z.object({
  device_id: z.string(),
  building_id: z.string(),
  device_type: z.string(),
  last_seen_unix_ms: z.number(),
  latest_reading: ReadingPayloadSchema,
});

export const BuildingSummarySchema = z.object({
  building_id: z.string(),
  device_count: z.number(),
  reading_count: z.number(),
  latest_timestamp_ms: z.number(),
  total_active_power_w: z.number(),
  total_energy_kwh: z.number(),
  avg_power_factor: z.number(),
  is_streaming: z.boolean(),
});

export const TelemetrySummarySchema = z.object({
  building_id: z.string().nullable(),
  device_id: z.string().nullable(),
  count: z.number(),
  avg_voltage: z.number(),
  avg_current: z.number(),
  avg_active_power: z.number(),
  max_active_power: z.number(),
  energy_delta_kwh: z.number(),
});

export const CommandStatusSchema = z.enum([
  "dispatched",
  "acked",
  "rejected",
  "building_offline",
]);

export const BuildingCommandResponseSchema = z.object({
  command_id: z.string(),
  building_id: z.string(),
  command_type: z.string(),
  payload: z.record(z.string(), z.unknown()),
  issued_at_unix_ms: z.number(),
  status: CommandStatusSchema,
  ack_message: z.string().nullable(),
  acked_at_unix_ms: z.number().nullable(),
});

export const ReadinessResponseSchema = z.object({
  status: z.enum(["ready", "degraded", "not_ready"]),
  checks: z.record(z.string(), z.string()),
});

export const DeleteUserResponseSchema = z.object({
  deleted: z.boolean(),
});
