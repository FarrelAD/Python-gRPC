import type { z } from "zod";
import type {
  AuthenticatedUserSchema,
  AuthStatusSchema,
  ChangePasswordResponseSchema,
  LoginResponseSchema,
  ReadinessResponseSchema,
  SiteTypeSchema,
  UserRoleSchema,
} from "../schemas/auth";

export type UserRole = z.infer<typeof UserRoleSchema>;
export type SiteType = z.infer<typeof SiteTypeSchema>;
export type AuthenticatedUser = z.infer<typeof AuthenticatedUserSchema>;
export type LoginResponse = z.infer<typeof LoginResponseSchema>;
export type AuthStatusResponse = z.infer<typeof AuthStatusSchema>;
export type ReadinessResponse = z.infer<typeof ReadinessResponseSchema>;
export type ChangePasswordResponse = z.infer<
  typeof ChangePasswordResponseSchema
>;
