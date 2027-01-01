import type { UserRole, UserSummary } from "../../lib/types";
import { readJsonBody, requireMockAdmin, sendJson } from "../helpers.ts";
import type { MockRouteHandler, MockUser } from "../types";

/** Mock handlers for `/api/admin/users*` endpoints. */
export const handleAdminRoutes: MockRouteHandler = async (ctx) => {
  if (ctx.path === "/api/admin/users" && ctx.method === "GET") {
    if (!requireMockAdmin(ctx)) return true;
    const list: UserSummary[] = [...ctx.state.users.values()].map(
      ({ password: _p, ...rest }) => rest
    );
    sendJson(ctx.res, 200, list);
    return true;
  }

  if (ctx.path === "/api/admin/users" && ctx.method === "POST") {
    if (!requireMockAdmin(ctx)) return true;
    const body = await readJsonBody(ctx.req);
    const username = String(body.username ?? "").trim();
    if (!username || ctx.state.users.has(username)) {
      sendJson(ctx.res, 409, {
        detail: `User '${username}' already exists`,
      });
      return true;
    }

    const rec: MockUser = {
      username,
      password: String(body.password ?? "pass"),
      role: (body.role as UserRole) ?? "operator",
      allowed_buildings: Array.isArray(body.allowed_buildings)
        ? (body.allowed_buildings as string[])
        : ["*"],
      is_active: body.is_active !== false,
    };
    ctx.state.users.set(username, rec);
    const { password: _p, ...summary } = rec;
    sendJson(ctx.res, 201, summary);
    return true;
  }

  if (ctx.path.startsWith("/api/admin/users/")) {
    const admin = requireMockAdmin(ctx);
    if (!admin) return true;

    const target = decodeURIComponent(
      ctx.path.slice("/api/admin/users/".length)
    );

    if (ctx.method === "PATCH") {
      const existing = ctx.state.users.get(target);
      if (!existing) {
        sendJson(ctx.res, 404, { detail: "User not found" });
        return true;
      }
      const body = await readJsonBody(ctx.req);
      const updated: MockUser = {
        ...existing,
        is_active:
          typeof body.is_active === "boolean"
            ? body.is_active
            : existing.is_active,
        role: (body.role as UserRole) ?? existing.role,
      };
      ctx.state.users.set(target, updated);
      const { password: _p, ...summary } = updated;
      sendJson(ctx.res, 200, summary);
      return true;
    }

    if (ctx.method === "DELETE") {
      if (target === admin.username) {
        sendJson(ctx.res, 400, {
          detail: "Cannot delete current admin user",
        });
        return true;
      }
      const deleted = ctx.state.users.delete(target);
      if (!deleted) {
        sendJson(ctx.res, 404, { detail: "User not found" });
        return true;
      }
      sendJson(ctx.res, 200, { deleted: true });
      return true;
    }
  }

  return false;
};
