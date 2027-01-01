import type { IncomingMessage, ServerResponse } from "node:http";
import { Readable } from "node:stream";
import { describe, expect, it } from "vitest";
import { z } from "zod";

import { resolveMockAuth } from "../../mock/helpers";
import { createMockState } from "../../mock/state";
import type { MockRequestContext } from "../../mock/types";
import { dispatchMockRequest } from "../../mock/vite-mock-plugin";
import {
  BuildingCommandResponseSchema,
  BuildingSummarySchema,
  ChangePasswordResponseSchema,
  DeviceSummarySchema,
  LoginResponseSchema,
  ReadinessResponseSchema,
  ReadingPayloadSchema,
  TelemetrySummarySchema,
  UserSummarySchema,
} from "../schemas";

function createFakeReq(
  method: string,
  path: string,
  opts?: { body?: unknown; token?: string }
): IncomingMessage {
  const chunks =
    opts?.body !== undefined ? [Buffer.from(JSON.stringify(opts.body))] : [];
  const stream = Readable.from(chunks) as unknown as IncomingMessage;
  stream.method = method;
  stream.url = path;
  stream.headers = opts?.token ? { authorization: `Bearer ${opts.token}` } : {};
  return stream;
}

function createFakeRes(): {
  res: ServerResponse;
  getStatus: () => number;
  getJson: () => unknown;
} {
  let status = 200;
  let rawBody = "";

  const res = {
    writeHead(code: number) {
      status = code;
      return res;
    },
    end(chunk?: string | Buffer) {
      if (chunk) rawBody += chunk.toString();
      return res;
    },
  } as unknown as ServerResponse;

  return {
    res,
    getStatus: () => status,
    getJson: () => JSON.parse(rawBody) as unknown,
  };
}

async function runMock(
  site: "site" | "central",
  method: string,
  rawUrl: string,
  opts?: { body?: unknown; token?: string }
) {
  const state = createMockState(site, "BLDG-01");
  const req = createFakeReq(method, rawUrl, opts);
  const { res, getStatus, getJson } = createFakeRes();
  const url = new URL(rawUrl, "http://localhost");
  const ctx: MockRequestContext = {
    req,
    res,
    url,
    path: url.pathname,
    method,
    site,
    buildingId: "BLDG-01",
    state,
    currentUser: resolveMockAuth(req, state, site, "BLDG-01"),
  };
  const handled = await dispatchMockRequest(ctx);
  return { handled, status: getStatus(), body: handled ? getJson() : null };
}

describe("Modular Vite mock routes", () => {
  it("returns valid health readiness payload", async () => {
    const out = await runMock("site", "GET", "/health/ready");
    expect(out.handled).toBe(true);
    expect(out.status).toBe(200);
    expect(ReadinessResponseSchema.parse(out.body).status).toBe("ready");
  });

  it("logs in tech on place1 and validates LoginResponseSchema", async () => {
    const out = await runMock("site", "POST", "/api/auth/login", {
      body: { username: "tech", password: "tech" },
    });
    expect(out.handled).toBe(true);
    expect(out.status).toBe(200);
    const parsed = LoginResponseSchema.parse(out.body);
    expect(parsed.user.role).toBe("operator");
  });

  it("blocks tech from place2 login with 403", async () => {
    const out = await runMock("central", "POST", "/api/auth/login", {
      body: { username: "tech", password: "tech" },
    });
    expect(out.handled).toBe(true);
    expect(out.status).toBe(403);
  });

  it("serves admin users, buildings, devices, telemetry, and commands matching Zod schemas", async () => {
    const login = await runMock("central", "POST", "/api/auth/login", {
      body: { username: "admin", password: "admin" },
    });
    const token = LoginResponseSchema.parse(login.body).access_token;

    const users = await runMock("central", "GET", "/api/admin/users", {
      token,
    });
    expect(z.array(UserSummarySchema).parse(users.body).length).toBe(4);

    const bldgs = await runMock("central", "GET", "/api/buildings", { token });
    expect(z.array(BuildingSummarySchema).parse(bldgs.body).length).toBe(2);

    const devs = await runMock("central", "GET", "/api/devices", { token });
    expect(z.array(DeviceSummarySchema).parse(devs.body).length).toBe(3);

    const tel = await runMock("central", "GET", "/api/telemetry?limit=5", {
      token,
    });
    expect(z.array(ReadingPayloadSchema).parse(tel.body)).toHaveLength(5);

    const sum = await runMock("central", "GET", "/api/telemetry/summary", {
      token,
    });
    expect(TelemetrySummarySchema.parse(sum.body).count).toBeGreaterThan(0);

    const cmd = await runMock(
      "central",
      "POST",
      "/api/buildings/BLDG-01/commands",
      {
        token,
        body: { command_type: "PING", payload: {} },
      }
    );
    expect(BuildingCommandResponseSchema.parse(cmd.body).status).toBe(
      "dispatched"
    );
  });

  it("returns unhandled=false for unknown routes so router can passthrough or 501", async () => {
    const out = await runMock("site", "GET", "/api/unimplemented-endpoint");
    expect(out.handled).toBe(false);
  });

  it("handles POST /api/auth/change-password on place2 and rejects place1", async () => {
    const p1Login = await runMock("site", "POST", "/api/auth/login", {
      body: { username: "tech", password: "tech" },
    });
    const p1Token = LoginResponseSchema.parse(p1Login.body).access_token;
    const p1Change = await runMock(
      "site",
      "POST",
      "/api/auth/change-password",
      {
        token: p1Token,
        body: { current_password: "tech", new_password: "new-tech-password" },
      }
    );
    expect(p1Change.status).toBe(403);

    const p2Login = await runMock("central", "POST", "/api/auth/login", {
      body: { username: "company", password: "company" },
    });
    const p2Token = LoginResponseSchema.parse(p2Login.body).access_token;
    const ok = await runMock("central", "POST", "/api/auth/change-password", {
      token: p2Token,
      body: { current_password: "company", new_password: "new-company-pw" },
    });
    expect(ok.status).toBe(200);
    expect(ChangePasswordResponseSchema.parse(ok.body).updated).toBe(true);
  });
});
