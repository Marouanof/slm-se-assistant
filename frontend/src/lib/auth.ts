import { useSyncExternalStore } from "react";

/**
 * Single-admin JWT session. The token and user profile persist in
 * `localStorage`; `client.ts` attaches the token to every API call and
 * clears the session on any 401. A tiny external store (same pattern as
 * lib/theme.ts) keeps the Topbar avatar and route guard in sync.
 */
export interface AuthUser {
  id: number;
  email: string;
  name: string;
}

const TOKEN_KEY = "devslm-token";
const USER_KEY = "devslm-user";
const EVENT = "devslm-auth-changed";

const listeners = new Set<() => void>();

function emit(): void {
  listeners.forEach((l) => l());
  window.dispatchEvent(new Event(EVENT));
}

function subscribe(cb: () => void): () => void {
  listeners.add(cb);
  window.addEventListener(EVENT, cb);
  window.addEventListener("storage", cb);
  return () => {
    listeners.delete(cb);
    window.removeEventListener(EVENT, cb);
    window.removeEventListener("storage", cb);
  };
}

export function getToken(): string | null {
  try {
    return localStorage.getItem(TOKEN_KEY);
  } catch {
    return null;
  }
}

let cachedRaw: string | null = null;
let cachedUser: AuthUser | null = null;

export function getUser(): AuthUser | null {
  try {
    const raw = localStorage.getItem(USER_KEY);
    if (raw !== cachedRaw) {
      cachedRaw = raw;
      cachedUser = raw ? (JSON.parse(raw) as AuthUser) : null;
    }
    return cachedUser;
  } catch {
    return null;
  }
}

export function setSession(token: string, user: AuthUser): void {
  try {
    localStorage.setItem(TOKEN_KEY, token);
    localStorage.setItem(USER_KEY, JSON.stringify(user));
  } catch {
    /* localStorage unavailable */
  }
  emit();
}

export function clearSession(): void {
  try {
    localStorage.removeItem(TOKEN_KEY);
    localStorage.removeItem(USER_KEY);
  } catch {
    /* localStorage unavailable */
  }
  emit();
}

/** Reactive token (null when logged out). */
export function useToken(): string | null {
  return useSyncExternalStore(subscribe, getToken);
}

/** Reactive user profile (null until login / /me resolves). */
export function useAuthUser(): AuthUser | null {
  return useSyncExternalStore(subscribe, getUser);
}

export function initialsOf(user: AuthUser | null): string {
  if (!user) return "?";
  const source = user.name?.trim() || user.email || "?";
  const parts = source.split(/[\s@.]+/).filter(Boolean);
  return (parts[0]?.[0] ?? "?").toUpperCase() + ((parts[1]?.[0] ?? "").toUpperCase());
}
