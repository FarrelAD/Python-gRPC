import type { z } from "zod";
import type { UserSummarySchema } from "../schemas/admin";
import type { UserRole } from "./auth";

export type UserSummary = z.infer<typeof UserSummarySchema>;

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
