import { z } from "zod";

import { DeleteUserResponseSchema, UserSummarySchema } from "../schemas";
import type {
  CreateUserRequest,
  UpdateUserRequest,
  UserSummary,
} from "../types";
import { requestJson } from "./client";

export function fetchAdminUsers(): Promise<UserSummary[]> {
  return requestJson("/api/admin/users", z.array(UserSummarySchema));
}

export function createAdminUser(body: CreateUserRequest): Promise<UserSummary> {
  return requestJson("/api/admin/users", UserSummarySchema, {
    method: "POST",
    body: JSON.stringify(body),
  });
}

export function updateAdminUser(
  username: string,
  body: UpdateUserRequest
): Promise<UserSummary> {
  return requestJson(
    `/api/admin/users/${encodeURIComponent(username)}`,
    UserSummarySchema,
    {
      method: "PATCH",
      body: JSON.stringify(body),
    }
  );
}

export function deleteAdminUser(
  username: string
): Promise<{ deleted: boolean }> {
  return requestJson(
    `/api/admin/users/${encodeURIComponent(username)}`,
    DeleteUserResponseSchema,
    { method: "DELETE" }
  );
}
