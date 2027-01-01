import type { IncomingMessage, ServerResponse } from "node:http";

import type { AuthenticatedUser, SiteType } from "../lib/types";
import type { MockState } from "./types";

/** Write a JSON response with no-store caching headers. */
export function sendJson(
  res: ServerResponse,
  status: number,
  body: unknown
): void {
  res.writeHead(status, {
    "Content-Type": "application/json",
    "Cache-Control": "no-store",
  });
  res.end(JSON.stringify(body));
}

/** Read and parse a JSON request body, returning {} on empty or invalid JSON. */
export function readJsonBody(
  req: IncomingMessage
): Promise<Record<string, unknown>> {
  return new Promise((resolve) => {
    const chunks: Buffer[] = [];
    req.on("data", (c: Buffer) => chunks.push(c));
    req.on("end", () => {
      try {
        const raw = Buffer.concat(chunks).toString("utf-8");
        resolve(raw ? (JSON.parse(raw) as Record<string, unknown>) : {});
      } catch {
        resolve({});
      }
    });
  });
}

/** Check whether a mock user is allowed to access the configured site/building. */
export function canAccessMockSite(
  user: AuthenticatedUser,
  site: SiteType,
  buildingId?: string
): boolean {
  if (site === "central") {
    return user.role === "admin" || user.role === "company_manager";
  }
  if (user.role === "admin" || user.role === "company_manager") return true;
  if (user.allowed_buildings.includes("*")) return true;
  return buildingId ? user.allowed_buildings.includes(buildingId) : false;
}

/** Resolve the authenticated user from a `Bearer mock.<base64url>` header. */
export function resolveMockAuth(
  req: IncomingMessage,
  state: MockState,
  site: SiteType,
  buildingId: string
): AuthenticatedUser | null {
  const auth = req.headers.authorization;
  if (!auth?.startsWith("Bearer mock.")) return null;
  try {
    const username = Buffer.from(auth.slice(12), "base64url").toString("utf-8");
    const rec = state.users.get(username);
    if (!rec || !rec.is_active) return null;
    const user: AuthenticatedUser = {
      username: rec.username,
      role: rec.role,
      allowed_buildings: rec.allowed_buildings,
    };
    return canAccessMockSite(user, site, buildingId) ? user : null;
  } catch {
    return null;
  }
}

/** Require an authenticated user, writing a 401 response if missing. */
export function requireMockUser(req: {
  currentUser: AuthenticatedUser | null;
  res: ServerResponse;
}): AuthenticatedUser | null {
  if (!req.currentUser) {
    sendJson(req.res, 401, {
      detail: "Invalid or missing API authentication token",
    });
    return null;
  }
  return req.currentUser;
}

/** Require admin role, writing 401 or 403 if unauthorized. */
export function requireMockAdmin(req: {
  currentUser: AuthenticatedUser | null;
  res: ServerResponse;
}): AuthenticatedUser | null {
  const user = requireMockUser(req);
  if (!user) return null;
  if (user.role !== "admin") {
    sendJson(req.res, 403, { detail: "Admin role required" });
    return null;
  }
  return user;
}
