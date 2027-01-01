import type {
  AuthenticatedUser,
  AuthStatusResponse,
  BuildingCommandRequest,
  BuildingCommandResponse,
  BuildingSummaryResponse,
  CreateUserRequest,
  DeviceSummaryResponse,
  LoginResponse,
  ReadinessResponse,
  ReadingPayload,
  TelemetrySummaryResponse,
  UpdateUserRequest,
  UserSummary,
} from "./types";

const TOKEN_STORAGE_KEY = "mbem_api_token";
const BASE_URL_STORAGE_KEY = "mbem_api_base_url";

export function getApiToken(): string {
  if (typeof window === "undefined") return "";
  return window.localStorage.getItem(TOKEN_STORAGE_KEY) ?? "";
}

export function setApiToken(token: string): void {
  if (typeof window === "undefined") return;
  const trimmed = token.trim();
  if (trimmed) {
    window.localStorage.setItem(TOKEN_STORAGE_KEY, trimmed);
  } else {
    window.localStorage.removeItem(TOKEN_STORAGE_KEY);
  }
}

export function getApiBaseUrl(): string {
  if (typeof window === "undefined") return "";
  return window.localStorage.getItem(BASE_URL_STORAGE_KEY) ?? "";
}

export function setApiBaseUrl(url: string): void {
  if (typeof window === "undefined") return;
  const trimmed = url.trim().replace(/\/+$/, "");
  if (trimmed) {
    window.localStorage.setItem(BASE_URL_STORAGE_KEY, trimmed);
  } else {
    window.localStorage.removeItem(BASE_URL_STORAGE_KEY);
  }
}

export function buildApiUrl(
  path: string,
  params?: Record<string, string | number | undefined | null>
): string {
  const base = getApiBaseUrl();
  const url = new URL(`${base}${path}`, window.location.origin);
  if (params) {
    for (const [key, value] of Object.entries(params)) {
      if (value !== undefined && value !== null && value !== "") {
        url.searchParams.set(key, String(value));
      }
    }
  }
  return base ? url.toString() : `${url.pathname}${url.search}`;
}

export function getAuthHeaders(): HeadersInit {
  const token = getApiToken();
  return token ? { Authorization: `Bearer ${token}` } : {};
}

export class ApiError extends Error {
  status: number;
  detail: string;

  constructor(status: number, detail: string) {
    super(`API ${status}: ${detail}`);
    this.status = status;
    this.detail = detail;
  }
}

async function requestJson<T>(
  path: string,
  init?: RequestInit & {
    params?: Record<string, string | number | undefined | null>;
  }
): Promise<T> {
  const { params, headers, ...rest } = init ?? {};
  const url = buildApiUrl(path, params);
  const res = await fetch(url, {
    ...rest,
    headers: {
      "Content-Type": "application/json",
      ...getAuthHeaders(),
      ...headers,
    },
  });

  if (!res.ok) {
    let detail = res.statusText;
    try {
      const body = (await res.json()) as { detail?: string };
      if (body.detail) detail = body.detail;
    } catch {
      // ignore non-JSON error body
    }
    throw new ApiError(res.status, detail);
  }

  return (await res.json()) as T;
}

export function fetchReadiness(): Promise<ReadinessResponse> {
  return requestJson<ReadinessResponse>("/health/ready");
}

export function fetchAuthStatus(): Promise<AuthStatusResponse> {
  return requestJson<AuthStatusResponse>("/api/auth/status");
}

export function loginWithCredentials(
  username: string,
  password: string
): Promise<LoginResponse> {
  return requestJson<LoginResponse>("/api/auth/login", {
    method: "POST",
    body: JSON.stringify({ username, password }),
  });
}

export function fetchCurrentUser(): Promise<AuthenticatedUser> {
  return requestJson<AuthenticatedUser>("/api/auth/me");
}

export function fetchAdminUsers(): Promise<UserSummary[]> {
  return requestJson<UserSummary[]>("/api/admin/users");
}

export function createAdminUser(body: CreateUserRequest): Promise<UserSummary> {
  return requestJson<UserSummary>("/api/admin/users", {
    method: "POST",
    body: JSON.stringify(body),
  });
}

export function updateAdminUser(
  username: string,
  body: UpdateUserRequest
): Promise<UserSummary> {
  return requestJson<UserSummary>(
    `/api/admin/users/${encodeURIComponent(username)}`,
    {
      method: "PATCH",
      body: JSON.stringify(body),
    }
  );
}

export function deleteAdminUser(
  username: string
): Promise<{ deleted: boolean }> {
  return requestJson<{ deleted: boolean }>(
    `/api/admin/users/${encodeURIComponent(username)}`,
    { method: "DELETE" }
  );
}

export function fetchBuildings(): Promise<BuildingSummaryResponse[]> {
  return requestJson<BuildingSummaryResponse[]>("/api/buildings");
}

export function fetchBuildingSummary(
  buildingId: string
): Promise<TelemetrySummaryResponse> {
  return requestJson<TelemetrySummaryResponse>(
    `/api/buildings/${encodeURIComponent(buildingId)}/summary`
  );
}

export function fetchDevices(
  buildingId?: string
): Promise<DeviceSummaryResponse[]> {
  return requestJson<DeviceSummaryResponse[]>("/api/devices", {
    params: { building_id: buildingId },
  });
}

export function fetchLatestReading(
  deviceId: string,
  buildingId?: string
): Promise<ReadingPayload> {
  return requestJson<ReadingPayload>(
    `/api/devices/${encodeURIComponent(deviceId)}/latest`,
    { params: { building_id: buildingId } }
  );
}

export function fetchTelemetry(params: {
  building_id?: string;
  device_id?: string;
  start_ms?: number;
  end_ms?: number;
  limit?: number;
  offset?: number;
}): Promise<ReadingPayload[]> {
  return requestJson<ReadingPayload[]>("/api/telemetry", { params });
}

export function fetchTelemetrySummary(params: {
  building_id?: string;
  device_id?: string;
  start_ms?: number;
  end_ms?: number;
}): Promise<TelemetrySummaryResponse> {
  return requestJson<TelemetrySummaryResponse>("/api/telemetry/summary", {
    params,
  });
}

export function dispatchBuildingCommand(
  buildingId: string,
  body: BuildingCommandRequest
): Promise<BuildingCommandResponse> {
  return requestJson<BuildingCommandResponse>(
    `/api/buildings/${encodeURIComponent(buildingId)}/commands`,
    {
      method: "POST",
      body: JSON.stringify(body),
    }
  );
}

export function fetchCommandStatus(
  buildingId: string,
  commandId: string
): Promise<BuildingCommandResponse> {
  return requestJson<BuildingCommandResponse>(
    `/api/buildings/${encodeURIComponent(buildingId)}/commands/${encodeURIComponent(commandId)}`
  );
}
