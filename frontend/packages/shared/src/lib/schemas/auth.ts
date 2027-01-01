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

export const ReadinessResponseSchema = z.object({
  status: z.enum(["ready", "degraded", "not_ready"]),
  checks: z.record(z.string(), z.string()),
});

export const ChangePasswordResponseSchema = z.object({
  updated: z.boolean(),
});
