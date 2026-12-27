import { useState } from "react";
import type { FormEvent, ReactNode } from "react";
import { useNavigate } from "react-router-dom";
import { useQueryClient } from "@tanstack/react-query";
import { ApiError, apiPost, errorMessage } from "../api/client";
import { useConnectRepo, useGithubStatus, useMe } from "../api/queries";
import type { GithubStatus } from "../api/types";
import { Button } from "../components/Button";
import { Card } from "../components/Card";
import { Pill } from "../components/Pill";
import { Skeleton } from "../components/Skeleton";
import { QueryError } from "../components/ErrorState";
import { useToast } from "../components/Toast";
import { clearSession, useAuthUser, useToken } from "../lib/auth";
import { relativeTime } from "../lib/format";

const inputCls =
  "h-9 w-full rounded-lg border px-3 text-sm focus:outline-none disabled:bg-raised border-slate-800 bg-slate-900 text-slate-100 placeholder:text-slate-500 focus:border-brand-400";

function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div>
      <label className="mb-1.5 block text-xs font-medium text-slate-300">{label}</label>
      {children}
    </div>
  );
}

function MetaRow({ label, value }: { label: string; value: ReactNode }) {
  return (
    <div className="flex items-center justify-between gap-4 py-2 text-sm">
      <span className="text-slate-400">{label}</span>
      <span className="min-w-0 truncate font-medium text-slate-200">{value}</span>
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

  const [signingOut, setSigningOut] = useState(false);
  const signOut = async () => {
    setSigningOut(true);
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
      <div className="flex flex-col divide-y divide-slate-800">
        <MetaRow label="Name" value={user?.name ?? "—"} />
        <MetaRow label="Email" value={user?.email ?? "—"} />
      </div>

      <form onSubmit={submit} className="mt-4 flex flex-col gap-3 border-t pt-4 border-slate-800">
        <p className="text-xs font-semibold uppercase tracking-[0.08em] text-slate-500">Change password</p>
        {error && (
          <p className="rounded-lg border border-danger/25 bg-danger/10 px-3 py-2 text-xs text-red-400">{error}</p>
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
          <Button type="button" variant="secondary" size="sm" icon="logout" loading={signingOut} disabled={signingOut} onClick={signOut}>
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
    <form onSubmit={submit} className="mt-4 flex flex-col gap-3 border-t pt-4 border-slate-800">
      <p className="text-xs font-semibold uppercase tracking-[0.08em] text-slate-500">
        {status.source === "env" ? "Save a token in DevSLM (overrides the server env token)" : "Connect GitHub"}
      </p>
      <p className="text-xs leading-relaxed text-slate-400">
        DevSLM validates the token against GitHub, encrypts it at rest, and uses it immediately — no
        server restart or env edit needed. It needs access to your repositories (and Actions/workflows
        for CI features).{" "}
        <a
          className="font-medium hover:text-brand-300 text-brand-300"
          href="https://github.com/settings/tokens/new?scopes=repo,workflow"
          target="_blank"
          rel="noreferrer"
        >
          Create a fine-grained or classic PAT
        </a>
        .
      </p>
      {error && (
        <p className="rounded-lg border border-danger/25 bg-danger/10 px-3 py-2 text-xs text-red-400">{error}</p>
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
  const statusQuery = useGithubStatus();
  const status = statusQuery.data;
  const isLoading = statusQuery.isPending;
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
      {statusQuery.isError ? (
        <QueryError error={statusQuery.error} onRetry={() => void statusQuery.refetch()} title="Couldn't load GitHub status" />
      ) : isLoading || !status ? (
        <div role="status" aria-label="Loading">
          <span className="sr-only">Loading GitHub status…</span>
          <div aria-hidden="true" className="flex flex-col gap-3">
            <div className="flex items-center gap-2">
              <Skeleton className="h-5 w-24 rounded-full" />
              <Skeleton className="h-4 w-28" />
            </div>
            <div className="flex flex-col gap-2.5">
              {Array.from({ length: 4 }).map((_, i) => (
                <div key={i} className="flex items-center justify-between">
                  <Skeleton className="h-3.5 w-32" />
                  <Skeleton className="h-3.5 w-40" />
                </div>
              ))}
            </div>
            <div className="flex gap-1.5">
              <Skeleton className="h-5 w-20 rounded-full" />
              <Skeleton className="h-5 w-24 rounded-full" />
            </div>
            <Skeleton className="h-8 w-36 rounded-md" />
          </div>
        </div>
      ) : (
        <>
          <div className="flex flex-wrap items-center gap-2">
            <Pill label={status.connected ? "Connected" : "Not connected"} tone={status.connected ? "success" : "danger"} />
            {status.login && <span className="text-sm text-slate-300">@{status.login}</span>}
          </div>
          <div className="mt-2 flex flex-col divide-y divide-slate-800">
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
            <div className="mt-4 flex flex-wrap items-center gap-2 border-t pt-4 border-slate-800">
              <Button variant="secondary" size="sm" icon="refresh" loading={connectRepo.isPending} disabled={connectRepo.isPending} onClick={sync}>
                Sync repositories
              </Button>
              {status.source === "settings" &&
                (confirming ? (
                  <>
                    <span className="text-xs text-slate-400">Remove the saved token?</span>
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
            <p className="mt-3 text-xs leading-relaxed text-slate-400">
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

export default function Settings() {
  const token = useToken();
  useMe(!!token); // refreshes the stored profile via App-level session handling
  return (
    <div className="mx-auto flex w-full max-w-3xl flex-col gap-4">
      <AccountCard />
      <GithubCard />
    </div>
  );
}
