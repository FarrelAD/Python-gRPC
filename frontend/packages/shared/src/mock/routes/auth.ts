import type { AuthenticatedUser } from "../../lib/types";
import {
  canAccessMockSite,
  readJsonBody,
  requireMockUser,
  sendJson,
} from "../helpers.ts";
import type { MockRouteHandler } from "../types";

/** Mock handlers for `/api/auth/*` endpoints. */
export const handleAuthRoutes: MockRouteHandler = async (ctx) => {
  if (ctx.path === "/api/auth/status" && ctx.method === "GET") {
    sendJson(ctx.res, 200, {
      auth_required: true,
      site: ctx.site,
      building_id: ctx.site === "place1" ? ctx.buildingId : null,
    });
    return true;
  }

  if (ctx.path === "/api/auth/login" && ctx.method === "POST") {
    const body = await readJsonBody(ctx.req);
    const username = String(body.username ?? "").trim();
    const password = String(body.password ?? "");
    const rec = ctx.state.users.get(username);
    if (!rec || !rec.is_active || rec.password !== password) {
      sendJson(ctx.res, 401, { detail: "Invalid username or password" });
      return true;
    }

    const user: AuthenticatedUser = {
      username: rec.username,
      role: rec.role,
      allowed_buildings: rec.allowed_buildings,
    };
    if (!canAccessMockSite(user, ctx.site, ctx.buildingId)) {
      sendJson(ctx.res, 403, {
        detail: `Account role '${user.role}' is not authorized to access this site`,
      });
      return true;
    }

    const token = `mock.${Buffer.from(user.username).toString("base64url")}`;
    sendJson(ctx.res, 200, {
      access_token: token,
      token_type: "bearer",
      expires_in_s: 3600,
      user,
    });
    return true;
  }

  if (ctx.path === "/api/auth/me" && ctx.method === "GET") {
    const user = requireMockUser(ctx);
    if (!user) return true;
    sendJson(ctx.res, 200, user);
    return true;
  }

  return false;
};
