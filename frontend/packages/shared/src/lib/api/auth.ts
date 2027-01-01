import {
  AuthenticatedUserSchema,
  AuthStatusSchema,
  ChangePasswordResponseSchema,
  LoginResponseSchema,
  ReadinessResponseSchema,
} from "../schemas";
import type {
  AuthenticatedUser,
  AuthStatusResponse,
  ChangePasswordResponse,
  LoginResponse,
  ReadinessResponse,
} from "../types";
import { requestJson } from "./client";

export function fetchReadiness(): Promise<ReadinessResponse> {
  return requestJson("/health/ready", ReadinessResponseSchema);
}

export function fetchAuthStatus(): Promise<AuthStatusResponse> {
  return requestJson("/api/auth/status", AuthStatusSchema);
}

export function loginWithCredentials(
  username: string,
  password: string
): Promise<LoginResponse> {
  return requestJson("/api/auth/login", LoginResponseSchema, {
    method: "POST",
    body: JSON.stringify({ username, password }),
  });
}

export function fetchCurrentUser(): Promise<AuthenticatedUser> {
  return requestJson("/api/auth/me", AuthenticatedUserSchema);
}

export function changeOwnPassword(
  currentPassword: string,
  newPassword: string
): Promise<ChangePasswordResponse> {
  return requestJson(
    "/api/auth/change-password",
    ChangePasswordResponseSchema,
    {
      method: "POST",
      body: JSON.stringify({
        current_password: currentPassword,
        new_password: newPassword,
      }),
    }
  );
}
