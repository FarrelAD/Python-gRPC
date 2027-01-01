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

  if (ctx.path === "/api/auth/change-password" && ctx.method === "POST") {
    const user = requireMockUser(ctx);
    if (!user) return true;
    if (ctx.site === "place1") {
      sendJson(ctx.res, 403, {
        detail: "Password changes must be performed on the Central portal",
      });
      return true;
    }

    const body = await readJsonBody(ctx.req);
    const currentPassword = String(body.current_password ?? "");
    const newPassword = String(body.new_password ?? "");
    const rec = ctx.state.users.get(user.username);
    if (!rec || !rec.is_active) {
      sendJson(ctx.res, 404, { detail: "User account not found" });
      return true;
    }
    if (rec.password !== currentPassword) {
      sendJson(ctx.res, 401, { detail: "Current password is incorrect" });
      return true;
    }
    if (newPassword.length < 4) {
      sendJson(ctx.res, 422, {
        detail: "New password must be at least 4 characters",
      });
      return true;
    }

    ctx.state.users.set(user.username, { ...rec, password: newPassword });
    sendJson(ctx.res, 200, { updated: true });
    return true;
  }

  return false;
};
