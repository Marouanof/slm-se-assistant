import { useSyncExternalStore } from "react";

/**
 * Theme preference: "system" follows the OS, "light"/"dark" are explicit user
 * overrides. The preference is persisted in `localStorage` (key `theme`) and the
 * `dark` class is applied to `<html>` (see the no-flash script in index.html).
 * A tiny external store keeps every consumer in sync and reacts to OS changes.
 */
export type ThemePref = "light" | "dark" | "system";
export type ResolvedTheme = "light" | "dark";

const KEY = "theme";
const listeners = new Set<() => void>();

function systemPrefersDark(): boolean {
  return typeof window !== "undefined" && window.matchMedia("(prefers-color-scheme: dark)").matches;
}

function readPref(): ThemePref {
  try {
    const v = localStorage.getItem(KEY);
    if (v === "light" || v === "dark" || v === "system") return v;
  } catch {
    /* localStorage unavailable */
  }
  return "system";
}

function resolve(pref: ThemePref): ResolvedTheme {
  return pref === "dark" || (pref === "system" && systemPrefersDark()) ? "dark" : "light";
}

function applyDom(resolved: ResolvedTheme): void {
  if (typeof document !== "undefined") {
    document.documentElement.classList.toggle("dark", resolved === "dark");
  }
}

let pref: ThemePref = readPref();
let resolved: ResolvedTheme = resolve(pref);
applyDom(resolved);

function emit(): void {
  listeners.forEach((l) => l());
}

function setPref(next: ThemePref): void {
  pref = next;
  resolved = resolve(next);
  try {
    localStorage.setItem(KEY, next);
  } catch {
    /* localStorage unavailable */
  }
  applyDom(resolved);
  emit();
}

if (typeof window !== "undefined") {
  // Keep the UI in sync with the OS while the preference is "system".
  window.matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => {
    if (pref !== "system") return;
    resolved = resolve(pref);
    applyDom(resolved);
    emit();
  });
}

function subscribe(cb: () => void): () => void {
  listeners.add(cb);
  return () => {
    listeners.delete(cb);
  };
}

export function useTheme() {
  const prefValue = useSyncExternalStore(subscribe, () => pref);
  const resolvedValue = useSyncExternalStore(subscribe, () => resolved);
  return {
    pref: prefValue,
    resolved: resolvedValue,
    setPref,
    toggle: () => setPref(resolved === "dark" ? "light" : "dark"),
  };
}
