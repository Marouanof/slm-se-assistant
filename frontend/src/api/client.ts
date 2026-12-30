import { clearSession, getToken } from "../lib/auth";

export const API_BASE: string =
  (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? "http://localhost:8000";

export function sseUrl(path: string): string {
  // EventSource cannot send headers; SSE endpoints also accept ?access_token=.
  const token = getToken();
  if (!token) return `${API_BASE}${path}`;
  const sep = path.includes("?") ? "&" : "?";
  return `${API_BASE}${path}${sep}access_token=${encodeURIComponent(token)}`;
}

function authHeaders(): Record<string, string> {
  const token = getToken();
  return token ? { Authorization: `Bearer ${token}` } : {};
}

/** An expired/invalid session locks the app immediately (except auth endpoints
    whose 401 means wrong password, PIN, or recovery key — not expiry). */
const PUBLIC_AUTH_PATHS = [
  "/api/auth/status",
  "/api/auth/setup",
  "/api/auth/unlock",
  "/api/auth/reset-with-recovery",
  "/api/auth/reset-local",
];

function handleUnauthorized(path: string): void {
  if (PUBLIC_AUTH_PATHS.some((p) => path.startsWith(p))) return;
  if (!getToken()) return;
  clearSession();
  if (window.location.pathname !== "/unlock" && window.location.pathname !== "/onboarding") {
    window.location.assign("/unlock");
  }
}

export class ApiError extends Error {
  code: string;
  status: number;
  retryAfterMs?: number;
  constructor(message: string, code: string, status: number, retryAfterMs?: number) {
    super(message);
    this.code = code;
    this.status = status;
    this.retryAfterMs = retryAfterMs;
  }
}

/**
 * Test hook: `?fail=<CODE>` in the page URL asks the gateway to return that
 * contract error, so each error UI can be exercised deterministically.
 */
export function devFail(): string | null {
  try {
    return new URLSearchParams(window.location.search).get("fail");
  } catch {
    return null;
  }
}

function parseError(payload: unknown, fallback: { code: string; message: string; status: number }): ApiError {
  let { code, message } = fallback;
  let retryAfterMs: number | undefined;
  const p = payload as { error?: { code?: string; message?: string; retryAfterMs?: number }; detail?: { error?: { code?: string; message?: string; retryAfterMs?: number } } } | null;
  const err = p?.error ?? p?.detail?.error;
  if (err) {
    code = err.code ?? code;
    message = err.message ?? message;
    retryAfterMs = err.retryAfterMs;
  }
  return new ApiError(message, code, fallback.status, retryAfterMs);
}

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    method,
    headers: { ...authHeaders(), ...(body ? { "Content-Type": "application/json" } : {}) },
    body: body ? JSON.stringify(body) : undefined,
  });
  if (res.status === 401) handleUnauthorized(path);
  if (!res.ok) {
    let payload: unknown;
    try {
      payload = await res.json();
    } catch {
      /* keep defaults */
    }
    throw parseError(payload, { code: "INTERNAL", message: res.statusText, status: res.status });
  }
  const text = await res.text();
  return text ? (JSON.parse(text) as T) : (undefined as T);
}

export const apiGet = <T>(path: string) => request<T>("GET", path);
export const apiPost = <T>(path: string, body?: unknown) => request<T>("POST", path, body);
export const apiPut = <T>(path: string, body?: unknown) => request<T>("PUT", path, body);
export const apiDelete = <T>(path: string) => request<T>("DELETE", path);

/** Human-readable message for any thrown error, preferring the API contract error. */
export function errorMessage(err: unknown): string {
  if (err instanceof ApiError) return err.message;
  if (err instanceof Error) return err.message;
  return String(err);
}

/**
 * POST a body and consume a text/event-stream response. Used for endpoints that
 * stream but need a request body (chat, workflow runs) — EventSource cannot POST.
 */
export async function streamPost(
  path: string,
  body: unknown,
  onEvent: (data: unknown) => void,
  signal?: AbortSignal,
): Promise<void> {
  const res = await fetch(`${API_BASE}${path}`, {
    method: "POST",
    headers: { ...authHeaders(), "Content-Type": "application/json" },
    body: JSON.stringify(body),
    signal,
  });
  if (res.status === 401) handleUnauthorized(path);
  if (!res.ok) {
    let payload: unknown;
    try {
      payload = await res.json();
    } catch {
      /* keep defaults */
    }
    throw parseError(payload, { code: "INTERNAL", message: res.statusText, status: res.status });
  }
  if (!res.body) return;
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  try {
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split("\n");
      buffer = lines.pop() ?? "";
      for (const line of lines) {
        if (!line.startsWith("data:")) continue;
        const payload = line.slice(5).trim();
        if (payload === "[DONE]") {
          onEvent("[DONE]");
          continue;
        }
        let parsed: unknown;
        try {
          parsed = JSON.parse(payload);
        } catch {
          onEvent(payload);
          continue;
        }
        // A mid-stream contract error (e.g. MODEL_OVERLOADED) arrives as a frame.
        const err = (parsed as { error?: { code?: string; message?: string; retryAfterMs?: number } }).error;
        if (err?.code) {
          await reader.cancel();
          throw parseError(parsed, { code: err.code, message: err.message ?? "stream error", status: 0 });
        }
        onEvent(parsed);
      }
    }
  } finally {
    try {
      reader.releaseLock();
    } catch {
      /* stream already released */
    }
  }
}
