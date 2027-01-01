import type { z } from "zod";
import type {
  AuthenticatedUserSchema,
  AuthStatusSchema,
  BuildingCommandResponseSchema,
  BuildingSummarySchema,
  CommandStatusSchema,
  DeviceSummarySchema,
  LoginResponseSchema,
  ReadinessResponseSchema,
  ReadingPayloadSchema,
  SiteTypeSchema,
  TelemetrySummarySchema,
  UserRoleSchema,
  UserSummarySchema,
} from "./schemas";

export type UserRole = z.infer<typeof UserRoleSchema>;
export type SiteType = z.infer<typeof SiteTypeSchema>;
export type AuthenticatedUser = z.infer<typeof AuthenticatedUserSchema>;
export type UserSummary = z.infer<typeof UserSummarySchema>;
export type LoginResponse = z.infer<typeof LoginResponseSchema>;
export type AuthStatusResponse = z.infer<typeof AuthStatusSchema>;
export type ReadingPayload = z.infer<typeof ReadingPayloadSchema>;
export type DeviceSummaryResponse = z.infer<typeof DeviceSummarySchema>;
export type BuildingSummaryResponse = z.infer<typeof BuildingSummarySchema>;
export type TelemetrySummaryResponse = z.infer<typeof TelemetrySummarySchema>;
export type CommandStatus = z.infer<typeof CommandStatusSchema>;
export type BuildingCommandResponse = z.infer<
  typeof BuildingCommandResponseSchema
>;
export type ReadinessResponse = z.infer<typeof ReadinessResponseSchema>;

export interface CreateUserRequest {
  username: string;
  password: string;
  role: UserRole;
  allowed_buildings: string[];
  is_active?: boolean;
}

export interface UpdateUserRequest {
  password?: string;
  role?: UserRole;
  allowed_buildings?: string[];
  is_active?: boolean;
}

export interface BuildingCommandRequest {
  command_type: string;
  payload: Record<string, unknown>;
}
