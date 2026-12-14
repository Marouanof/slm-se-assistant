import { useState } from "react";
import type { FormEvent, ReactNode } from "react";
import { useNavigate } from "react-router-dom";
import { useQueryClient } from "@tanstack/react-query";
import { ApiError, apiPost, errorMessage } from "../api/client";
import { useConnectRepo, useGithubStatus, useMe, useSystemStatus } from "../api/queries";
import type { GithubStatus } from "../api/types";
import { Button } from "../components/Button";
import { Card } from "../components/Card";
import { Icon } from "../components/Icon";
import { Pill } from "../components/Pill";
import { SkeletonRows } from "../components/Skeleton";
import { useToast } from "../components/Toast";
import { clearSession, useAuthUser, useToken } from "../lib/auth";
import { relativeTime } from "../lib/format";
import { useTheme } from "../lib/theme";
import type { ThemePref } from "../lib/theme";

const inputCls =
  "h-9 w-full rounded-lg border border-slate-200 bg-white px-3 text-sm text-slate-900 placeholder:text-slate-400 focus:border-brand-600 focus:outline-none disabled:bg-slate-100 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-100 dark:placeholder:text-slate-500 dark:focus:border-brand-400";

function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div>
      <label className="mb-1.5 block text-xs font-medium text-slate-700 dark:text-slate-300">{label}</label>
      {children}
    </div>
  );
}

function MetaRow({ label, value }: { label: string; value: ReactNode }) {
  return (
    <div className="flex items-center justify-between gap-4 py-2 text-sm">
      <span className="text-slate-500 dark:text-slate-400">{label}</span>
      <span className="min-w-0 truncate font-medium text-slate-800 dark:text-slate-200">{value}</span>
    </div>
  );
}

function AccountCard() {
  const toast = useToast();
  const navigate = useNavigate();
  const user = useAuthUser();
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [confirm, setConfirm] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    if (next !== confirm) {
      setError("New password and confirmation do not match.");
      return;
    }
    setBusy(true);
    try {
      await apiPost("/api/auth/change-password", { currentPassword: current, newPassword: next });
      setCurrent("");
      setNext("");
      setConfirm("");
      toast("Password changed", "success");
    } catch (err) {
      setError(
        err instanceof ApiError && err.code === "CURRENT_PASSWORD_INCORRECT"
          ? "Current password is incorrect."
          : err instanceof ApiError && err.code === "PASSWORD_TOO_SHORT"
            ? "New password must be at least 8 characters."
            : errorMessage(err),
      );
    } finally {
      setBusy(false);
    }
  };

  const signOut = async () => {
    try {
      await apiPost("/api/auth/logout", {});
    } catch {
      /* session is cleared client-side regardless */
    }
    clearSession();
    navigate("/login", { replace: true });
  };

  return (
    <Card title="Account" subtitle="The single admin account for this DevSLM instance" icon="lock">
      <div className="flex flex-col divide-y divide-slate-100 dark:divide-slate-800">
        <MetaRow label="Name" value={user?.name ?? "—"} />
        <MetaRow label="Email" value={user?.email ?? "—"} />
      </div>

      <form onSubmit={submit} className="mt-4 flex flex-col gap-3 border-t border-slate-100 pt-4 dark:border-slate-800">
        <p className="text-xs font-semibold uppercase tracking-[0.08em] text-slate-400 dark:text-slate-500">Change password</p>
        {error && (
          <p className="rounded-lg border border-danger/25 bg-danger/10 px-3 py-2 text-xs text-danger dark:text-red-400">{error}</p>
        )}
        <div className="grid gap-3 sm:grid-cols-3">
          <Field label="Current password">
            <input type="password" autoComplete="current-password" required value={current} onChange={(e) => setCurrent(e.target.value)} className={inputCls} disabled={busy} />
          </Field>
          <Field label="New password">
            <input type="password" autoComplete="new-password" required value={next} onChange={(e) => setNext(e.target.value)} className={inputCls} disabled={busy} placeholder="8+ characters" />
          </Field>
          <Field label="Confirm new password">
            <input type="password" autoComplete="new-password" required value={confirm} onChange={(e) => setConfirm(e.target.value)} className={inputCls} disabled={busy} />
          </Field>
        </div>
        <div className="flex items-center justify-between gap-2">
          <Button type="button" variant="secondary" size="sm" icon="logout" onClick={signOut}>
            Sign out
          </Button>
          <Button type="submit" variant="primary" size="sm" loading={busy} disabled={busy || !current || !next || !confirm}>
            Change password
          </Button>
        </div>
      </form>
    </Card>
  );
}

function GithubConnectForm({ status }: { status: GithubStatus }) {
  const toast = useToast();
  const qc = useQueryClient();
  const [token, setToken] = useState("");
  const [webhookSecret, setWebhookSecret] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      await apiPost<GithubStatus>("/api/settings/github/connect", {
        token: token.trim(),
        webhookSecret: webhookSecret.trim() || undefined,
      });
      setToken("");
      setWebhookSecret("");
      toast("GitHub connected", "success");
      await qc.invalidateQueries({ queryKey: ["github-status"] });
      await qc.invalidateQueries({ queryKey: ["repos"] });
    } catch (err) {
      setError(
        err instanceof ApiError && err.code === "GITHUB_TOKEN_INVALID"
          ? "GitHub rejected this token. Make sure it was copied fully, has not expired, and can access your repositories."
          : err instanceof ApiError && err.code === "GITHUB_TOKEN_REQUIRED"
            ? "Paste a GitHub personal access token first."
            : errorMessage(err),
      );
    } finally {
      setBusy(false);
    }
  };

  return (
    <form onSubmit={submit} className="mt-4 flex flex-col gap-3 border-t border-slate-100 pt-4 dark:border-slate-800">
      <p className="text-xs font-semibold uppercase tracking-[0.08em] text-slate-400 dark:text-slate-500">
        {status.source === "env" ? "Save a token in DevSLM (overrides the server env token)" : "Connect GitHub"}
      </p>
      <p className="text-xs leading-relaxed text-slate-500 dark:text-slate-400">
        DevSLM validates the token against GitHub, encrypts it at rest, and uses it immediately — no
        server restart or env edit needed. It needs access to your repositories (and Actions/workflows
        for CI features).{" "}
        <a
          className="font-medium text-brand-700 hover:text-brand-800 dark:text-brand-300"
          href="https://github.com/settings/tokens/new?scopes=repo,workflow"
          target="_blank"
          rel="noreferrer"
        >
          Create a fine-grained or classic PAT
        </a>
        .
      </p>
      {error && (
        <p className="rounded-lg border border-danger/25 bg-danger/10 px-3 py-2 text-xs text-danger dark:text-red-400">{error}</p>
      )}
      <Field label="Personal access token">
        <input
          type="password"
          autoComplete="off"
          value={token}
          onChange={(e) => setToken(e.target.value)}
          className={`${inputCls} font-mono text-xs`}
          placeholder="ghp_… or github_pat_…"
          disabled={busy}
        />
      </Field>
      <Field label="Webhook secret (optional)">
        <input
          type="password"
          autoComplete="off"
          value={webhookSecret}
          onChange={(e) => setWebhookSecret(e.target.value)}
          className={`${inputCls} font-mono text-xs`}
          placeholder={status.webhookSecretConfigured ? "Leave blank to keep the current secret" : "Used to verify incoming GitHub webhooks"}
          disabled={busy}
        />
      </Field>
      <div>
        <Button type="submit" variant="primary" size="sm" icon="link" loading={busy} disabled={busy || !token.trim()}>
          Connect GitHub
        </Button>
      </div>
    </form>
  );
}

function GithubCard() {
  const toast = useToast();
  const qc = useQueryClient();
  const { data: status, isLoading } = useGithubStatus();
  const connectRepo = useConnectRepo();
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);

  const disconnect = async () => {
    setBusy(true);
    try {
      await apiPost<GithubStatus>("/api/settings/github/disconnect", {});
      setConfirming(false);
      toast("Saved GitHub token removed", "success");
      await qc.invalidateQueries({ queryKey: ["github-status"] });
      await qc.invalidateQueries({ queryKey: ["repos"] });
    } catch (err) {
      toast(errorMessage(err), "error");
    } finally {
      setBusy(false);
    }
  };

  const sync = async () => {
    try {
      const res = await connectRepo.mutateAsync();
      toast(`Synced ${res.repos} repositories`, "success");
      await qc.invalidateQueries({ queryKey: ["github-status"] });
    } catch (err) {
      toast(errorMessage(err), "error");
    }
  };

  return (
    <Card title="GitHub" subtitle="Repository access for code review, tests, CI and security scans" icon="git-branch">
      {isLoading || !status ? (
        <SkeletonRows rows={3} />
      ) : (
        <>
          <div className="flex flex-wrap items-center gap-2">
            <Pill label={status.connected ? "Connected" : "Not connected"} tone={status.connected ? "success" : "danger"} />
            {status.login && <span className="text-sm text-slate-600 dark:text-slate-300">@{status.login}</span>}
          </div>
          <div className="mt-2 flex flex-col divide-y divide-slate-100 dark:divide-slate-800">
            <MetaRow label="Token source" value={status.source === "settings" ? "Saved in DevSLM (encrypted)" : status.source === "env" ? "Server environment (GITHUB_TOKEN)" : "None"} />
            {status.maskedToken && <MetaRow label="Token" value={<span className="font-mono text-xs">{status.maskedToken}</span>} />}
            {status.connectedAt && <MetaRow label="Connected" value={relativeTime(status.connectedAt)} />}
            {status.lastSyncAt && <MetaRow label="Last repository sync" value={relativeTime(status.lastSyncAt)} />}
            <MetaRow
              label="Webhook secret"
              value={status.webhookSecretConfigured ? `Configured (${status.webhookSecretSource})` : "Not configured"}
            />
          </div>
          {status.scopes.length > 0 && (
            <div className="mt-2 flex flex-wrap gap-1.5">
              {status.scopes.map((s) => (
                <Pill key={s} label={s} />
              ))}
            </div>
          )}

          {status.connected ? (
            <div className="mt-4 flex flex-wrap items-center gap-2 border-t border-slate-100 pt-4 dark:border-slate-800">
              <Button variant="secondary" size="sm" icon="refresh" loading={connectRepo.isPending} disabled={connectRepo.isPending} onClick={sync}>
                Sync repositories
              </Button>
              {status.source === "settings" &&
                (confirming ? (
                  <>
                    <span className="text-xs text-slate-500 dark:text-slate-400">Remove the saved token?</span>
                    <Button variant="danger" size="sm" loading={busy} disabled={busy} onClick={disconnect}>
                      Confirm disconnect
                    </Button>
                    <Button variant="ghost" size="sm" disabled={busy} onClick={() => setConfirming(false)}>
                      Cancel
                    </Button>
                  </>
                ) : (
                  <Button variant="ghost" size="sm" disabled={busy} onClick={() => setConfirming(true)}>
                    Disconnect
                  </Button>
                ))}
            </div>
          ) : (
            <p className="mt-3 text-xs leading-relaxed text-slate-500 dark:text-slate-400">
              No GitHub token is configured, so repository features are unavailable. Connect one below —
              it takes effect immediately.
            </p>
          )}

          {(!status.connected || status.source === "env") && <GithubConnectForm status={status} />}
        </>
      )}
    </Card>
  );
}

const THEME_OPTIONS: { value: ThemePref; label: string; icon: "sun" | "moon" | "monitor" }[] = [
  { value: "light", label: "Light", icon: "sun" },
  { value: "dark", label: "Dark", icon: "moon" },
  { value: "system", label: "System", icon: "monitor" },
];

function AppearanceCard() {
  const { pref, setPref } = useTheme();
  return (
    <Card title="Appearance" subtitle="Theme applies instantly and follows your saved preference" icon="monitor">
      <div className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-slate-50 p-1 dark:border-slate-800 dark:bg-slate-950">
        {THEME_OPTIONS.map((opt) => (
          <button
            key={opt.value}
            type="button"
            onClick={() => setPref(opt.value)}
            aria-pressed={pref === opt.value}
            className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-medium transition-colors ${
              pref === opt.value
                ? "bg-slate-900 text-white dark:bg-slate-100 dark:text-slate-900"
                : "text-slate-600 hover:text-slate-900 dark:text-slate-400 dark:hover:text-slate-100"
            }`}
          >
            <Icon name={opt.icon} size={14} />
            {opt.label}
          </button>
        ))}
      </div>
    </Card>
  );
}

function SystemCard() {
  const { data, isLoading } = useSystemStatus();
  return (
    <Card title="System" subtitle="Live inference gateway and integration status" icon="gauge">
      {isLoading || !data ? (
        <SkeletonRows rows={3} />
      ) : (
        <>
          <div className="flex flex-col divide-y divide-slate-100 dark:divide-slate-800">
            <MetaRow
              label="Inference gateway"
              value={
                <span className="inline-flex items-center gap-2">
                  <span className={`h-2 w-2 rounded-full ${data.inference.reachable ? "bg-success" : "bg-danger"}`} />
                  {data.inference.reachable ? "Reachable" : "Unreachable"}
                </span>
              }
            />
            <MetaRow label="Default model" value={<span className="font-mono text-xs">{data.inference.defaultModel}</span>} />
            <MetaRow
              label="GitHub"
              value={data.github.connected ? `Connected (${data.github.source})` : "Not connected"}
            />
          </div>
          {data.inference.models.length > 0 && (
            <div className="mt-3 flex flex-wrap gap-1.5">
              {data.inference.models.map((m) => (
                <Pill key={m} label={m} />
              ))}
            </div>
          )}
        </>
      )}
    </Card>
  );
}

export default function Settings() {
  const token = useToken();
  useMe(!!token); // refreshes the stored profile via App-level session handling
  return (
    <div className="mx-auto flex w-full max-w-3xl flex-col gap-4">
      <AccountCard />
      <GithubCard />
      <AppearanceCard />
      <SystemCard />
    </div>
  );
}
