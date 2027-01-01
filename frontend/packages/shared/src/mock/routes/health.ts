import { sendJson } from "../helpers.ts";
import type { MockRouteHandler } from "../types";

/** Mock handlers for `/health/*` liveness and readiness probes. */
export const handleHealthRoutes: MockRouteHandler = (ctx) => {
  if (ctx.path === "/health/live" && ctx.method === "GET") {
    sendJson(ctx.res, 200, { status: "ok" });
    return true;
  }

  if (ctx.path === "/health/ready" && ctx.method === "GET") {
    sendJson(ctx.res, 200, {
      status: "ready",
      checks:
        ctx.site === "place1"
          ? {
              database: "ok",
              mqtt: "connected",
              grpc_forwarder: "connected",
            }
          : { database: "ok", grpc_server: "serving" },
    });
    return true;
  }

  return false;
};
