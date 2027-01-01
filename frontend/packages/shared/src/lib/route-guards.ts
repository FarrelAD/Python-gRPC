import { redirect } from "react-router";

import {
  fetchAuthStatus,
  fetchCurrentUser,
  getApiToken,
  setApiToken,
} from "./api";
import { queryClient } from "./query";
import type { AuthenticatedUser } from "./types";

/**
 * Pre-render React Router clientLoader guard.
 * Redirects to /login before the route mounts if authentication is required.
 */
export async function requireAuth(): Promise<AuthenticatedUser | null> {
  try {
    const status = await queryClient.ensureQueryData({
      queryKey: ["auth", "status"],
      queryFn: fetchAuthStatus,
      staleTime: 30_000,
    });

    if (!status.auth_required) {
      return await queryClient.ensureQueryData({
        queryKey: ["auth", "me"],
        queryFn: fetchCurrentUser,
        staleTime: 30_000,
      });
    }

    if (!getApiToken()) {
      throw redirect("/login");
    }

    try {
      return await queryClient.ensureQueryData({
        queryKey: ["auth", "me"],
        queryFn: fetchCurrentUser,
        staleTime: 30_000,
      });
    } catch {
      setApiToken("");
      queryClient.removeQueries({ queryKey: ["auth", "me"] });
      throw redirect("/login");
    }
  } catch (err) {
    if (err instanceof Response) throw err;
    // Backend unreachable: allow route to render its offline/error state
    return null;
  }
}

export async function requireAdmin(): Promise<AuthenticatedUser | null> {
  const user = await requireAuth();
  if (user && user.role !== "admin") {
    throw new Response(
      `Role '${user.role}' is not permitted to access User Management.`,
      { status: 403, statusText: "Forbidden" }
    );
  }
  return user;
}
