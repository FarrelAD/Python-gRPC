import type { Plugin } from "vite";

import { resolveMockAuth, sendJson } from "./helpers.ts";
import { handleAdminRoutes } from "./routes/admin.ts";
import { handleAuthRoutes } from "./routes/auth.ts";
import { handleHealthRoutes } from "./routes/health.ts";
import { handleTelemetryRoutes } from "./routes/telemetry.ts";
import { createMockState } from "./state.ts";
import type {
  MockApiPluginOptions,
  MockRequestContext,
  MockRouteHandler,
} from "./types";

export type { MockApiPluginOptions } from "./types";

const MOCK_HANDLERS: MockRouteHandler[] = [
  handleHealthRoutes,
  handleAuthRoutes,
  handleAdminRoutes,
  handleTelemetryRoutes,
];

/** Dispatch a mock API request across all registered domain handlers. */
export async function dispatchMockRequest(
  ctx: MockRequestContext,
  handlers: MockRouteHandler[] = MOCK_HANDLERS
): Promise<boolean> {
  for (const handler of handlers) {
    if (await handler(ctx)) {
      return true;
    }
  }
  return false;
}

/**
 * Vite dev-server plugin that intercepts `/api/*` and `/health/*` requests
 * with modular domain mock handlers when `VITE_MOCK_API=true`.
 */
export function mockApiPlugin({
  site,
  buildingId = "BLDG-01",
  passthroughUnmatched = process.env.VITE_MOCK_PASSTHROUGH === "true",
}: MockApiPluginOptions): Plugin {
  const state = createMockState(site, buildingId);

  return {
    name: "oyivolt-mock-api",
    configureServer(server) {
      server.middlewares.use(async (req, res, next) => {
        const rawUrl = req.url ?? "/";
        if (!rawUrl.startsWith("/api/") && !rawUrl.startsWith("/health/")) {
          return next();
        }

        const url = new URL(rawUrl, "http://localhost");
        const ctx: MockRequestContext = {
          req,
          res,
          url,
          path: url.pathname,
          method: req.method ?? "GET",
          site,
          buildingId,
          state,
          currentUser: resolveMockAuth(req, state, site, buildingId),
        };

        const handled = await dispatchMockRequest(ctx);
        if (handled) return;

        if (passthroughUnmatched) {
          return next();
        }

        return sendJson(res, 501, {
          detail: `Mock route not implemented: ${ctx.method} ${ctx.path}`,
        });
      });
    },
  };
}
