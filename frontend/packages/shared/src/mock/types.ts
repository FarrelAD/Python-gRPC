import type { IncomingMessage, ServerResponse } from "node:http";

import type {
  AuthenticatedUser,
  BuildingCommandResponse,
  ReadingPayload,
  SiteType,
  UserSummary,
} from "../lib/types";

/** Seeded mock user record with plaintext password for dev login. */
export interface MockUser extends UserSummary {
  password: string;
}

/** Options for configuring the Vite mock API middleware plugin. */
export interface MockApiPluginOptions {
  site: SiteType;
  buildingId?: string;
  /**
   * When true (or when VITE_MOCK_PASSTHROUGH=true), unmatched /api/* and
   * /health/* routes call next() so Vite's proxy can forward them to a running
   * backend instead of returning 501.
   */
  passthroughUnmatched?: boolean;
}

/** Mutable in-memory store shared across mock route handlers. */
export interface MockState {
  users: Map<string, MockUser>;
  commands: Map<string, BuildingCommandResponse>;
  readings: ReadingPayload[];
}

/** Per-request context passed to each domain route handler. */
export interface MockRequestContext {
  req: IncomingMessage;
  res: ServerResponse;
  url: URL;
  path: string;
  method: string;
  site: SiteType;
  buildingId: string;
  state: MockState;
  currentUser: AuthenticatedUser | null;
}

/** Route handler returning true if it handled the request, false otherwise. */
export type MockRouteHandler = (
  ctx: MockRequestContext
) => Promise<boolean> | boolean;
