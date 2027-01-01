import { z } from "zod";

import { UserRoleSchema } from "./auth";

export const UserSummarySchema = z.object({
  username: z.string(),
  role: UserRoleSchema,
  allowed_buildings: z.array(z.string()),
  is_active: z.boolean(),
});

export const DeleteUserResponseSchema = z.object({
  deleted: z.boolean(),
});
