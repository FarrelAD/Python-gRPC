import { z } from "zod";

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
  const origin =
    typeof window !== "undefined" ? window.location.origin : "http://localhost";
  const url = new URL(`${base}${path}`, origin);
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

export async function requestJson<T>(
  path: string,
  schema: z.ZodType<T>,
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

  const raw: unknown = await res.json();
  const parsed = schema.safeParse(raw);
  if (!parsed.success) {
    throw new ApiError(
      502,
      `Invalid response payload for ${path}: ${parsed.error.issues[0]?.message ?? "schema mismatch"}`
    );
  }
  return parsed.data;
}
