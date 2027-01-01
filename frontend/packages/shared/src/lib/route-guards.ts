import { redirect } from "react-router";

import { ApiError, fetchCurrentUser, getApiToken, setApiToken } from "./api";
import { queryClient } from "./query";
import type { AuthenticatedUser } from "./types";

/**
 * Pre-render React Router clientLoader guard.
 * Always requires an authenticated user token; redirects to /login if missing or invalid.
 */
export async function requireAuth(): Promise<AuthenticatedUser> {
  if (!getApiToken()) {
    throw redirect("/login");
  }

  try {
    return await queryClient.ensureQueryData({
      queryKey: ["auth", "me"],
      queryFn: fetchCurrentUser,
      staleTime: 30_000,
    });
  } catch (err) {
    if (err instanceof ApiError && (err.status === 401 || err.status === 403)) {
      setApiToken("");
      queryClient.removeQueries({ queryKey: ["auth", "me"] });
      throw redirect("/login");
    }
    throw err;
  }
}

export async function requireAdmin(): Promise<AuthenticatedUser> {
  const user = await requireAuth();
  if (user.role !== "admin") {
    throw new Response(
      `Role '${user.role}' is not permitted to access User Management.`,
      { status: 403, statusText: "Forbidden" }
    );
  }
  return user;
}
