import { useState } from "react";
import type { FormEvent, ReactNode } from "react";
import { useNavigate } from "react-router-dom";
import { useQueryClient } from "@tanstack/react-query";
import { ApiError, apiPost, errorMessage } from "../api/client";
import { useAuthStatus, useConnectRepo, useGithubStatus, useMe } from "../api/queries";
import type { AuthMode, ChangeCredentialResponse, GithubStatus } from "../api/types";
import { Button } from "../components/Button";
import { Card } from "../components/Card";
import { PageHeader } from "../components/PageHeader";
import { Pill } from "../components/Pill";
import { Skeleton } from "../components/Skeleton";
import { QueryError } from "../components/ErrorState";
import { useToast } from "../components/Toast";
import { RecoveryKeyPanel } from "../components/onboarding/RecoveryKeyPanel";
import { SecretInput } from "../components/onboarding/SecretInput";
import { clearSession, setSession, useAuthUser, useToken } from "../lib/auth";
import { relativeTime } from "../lib/format";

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

function LocalSecurityCard() {
  const toast = useToast();
  const navigate = useNavigate();
  const qc = useQueryClient();
  const user = useAuthUser();
  const statusQuery = useAuthStatus();
  const activeMode: AuthMode = user?.authMode ?? statusQuery.data?.authMode ?? "password";

  const [newMode, setNewMode] = useState<AuthMode>(activeMode);
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [confirm, setConfirm] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const [recoveryPassword, setRecoveryPassword] = useState("");
  const [recoveryBusy, setRecoveryBusy] = useState(false);
  const [recoveryError, setRecoveryError] = useState<string | null>(null);
  const [newRecoveryKey, setNewRecoveryKey] = useState<string | null>(null);

  const [locking, setLocking] = useState(false);
  const [restarting, setRestarting] = useState(false);

  const submitChange = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    if (next !== confirm) {
      setError("New value and confirmation do not match.");
      return;
    }
    setBusy(true);
    try {
      const res = await apiPost<ChangeCredentialResponse>("/api/auth/change-password", {
        currentPassword: current,
        newPassword: next,
        mode: newMode,
      });
      setSession(res.token, res.user);
      qc.setQueryData(["me"], res.user);
      await qc.invalidateQueries({ queryKey: ["auth-status"] });
      setCurrent("");
      setNext("");
      setConfirm("");
      toast(`Local ${res.authMode === "pin" ? "PIN" : "password"} updated`, "success");
    } catch (err) {
      setError(
        err instanceof ApiError && err.code === "CURRENT_PASSWORD_INCORRECT"
          ? `Current ${activeMode === "pin" ? "PIN" : "password"} is incorrect.`
          : errorMessage(err),
      );
    } finally {
      setBusy(false);
    }
  };

  const regenerateKey = async (e: FormEvent) => {
    e.preventDefault();
    setRecoveryError(null);
    setRecoveryBusy(true);
    try {
      const res = await apiPost<{ recoveryKey: string }>("/api/auth/regenerate-recovery-key", {
        currentPassword: recoveryPassword,
      });
      setRecoveryPassword("");
      setNewRecoveryKey(res.recoveryKey);
      await qc.invalidateQueries({ queryKey: ["auth-status"] });
      toast("New recovery key generated", "success");
    } catch (err) {
      setRecoveryError(errorMessage(err));
    } finally {
      setRecoveryBusy(false);
    }
  };

  const lockNow = async () => {
    setLocking(true);
    try {
      await apiPost("/api/auth/logout", {});
    } catch {
      /* session is cleared client-side regardless */
    }
    clearSession();
    navigate("/unlock", { replace: true });
  };

  const restartOnboarding = async () => {
    setRestarting(true);
    try {
      await apiPost("/api/auth/restart-onboarding", {});
      await qc.invalidateQueries({ queryKey: ["auth-status"] });
      navigate("/onboarding");
    } catch (err) {
      toast(errorMessage(err), "error");
      setRestarting(false);
    }
  };

  return (
    <Card
      title="Local Security"
      subtitle="Protect access to this DevSLM workspace with a local password or PIN"
      icon="lock"
    >
      <div className="flex flex-col divide-y divide-line">
        <MetaRow
          label="Protection mode"
          value={
            <Pill
              label={activeMode === "pin" ? "Local PIN" : "Local password"}
              tone="success"
            />
          }
        />
        <MetaRow label="Storage" value="Salted bcrypt hash (local database)" />
        <MetaRow
          label="Recovery key"
          value={
            user?.recoveryKeyConfigured ?? statusQuery.data?.recoveryKeyConfigured
              ? "Configured"
              : "Not configured"
          }
        />
      </div>

      <div className="mt-4 flex flex-wrap items-center gap-2 border-t border-line pt-4">
        <Button
          type="button"
          variant="secondary"
          size="sm"
          icon="lock"
          loading={locking}
          disabled={locking}
          onClick={lockNow}
        >
          Lock DevSLM
        </Button>
        <Button
          type="button"
          variant="ghost"
          size="sm"
          icon="rotate-ccw"
          loading={restarting}
          disabled={restarting}
          onClick={restartOnboarding}
        >
          Restart setup wizard
        </Button>
      </div>

      <form onSubmit={submitChange} className="mt-4 flex flex-col gap-3 border-t border-line pt-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <p className="text-xs font-semibold uppercase tracking-[0.08em] text-slate-500">
            Change password or PIN
          </p>
          <div className="inline-flex rounded-lg border border-line bg-raised p-0.5">
            {(["password", "pin"] as AuthMode[]).map((m) => (
              <button
                key={m}
                type="button"
                onClick={() => {
                  setNewMode(m);
                  setNext("");
                  setConfirm("");
                  setError(null);
                }}
                className={`rounded-md px-2.5 py-1 text-[11px] font-medium transition-colors ${
                  newMode === m ? "bg-slate-700 text-fg" : "text-slate-400 hover:text-slate-200"
                }`}
              >
                {m === "pin" ? "PIN" : "Password"}
              </button>
            ))}
          </div>
        </div>

        {error && (
          <p className="rounded-lg border border-danger/25 bg-danger/[0.08] px-3 py-2 text-xs text-danger">
            {error}
          </p>
        )}
        <div className="grid gap-3 sm:grid-cols-3">
          <SecretInput
            id="settings-current-secret"
            label={`Current ${activeMode === "pin" ? "PIN" : "password"}`}
            mode={activeMode}
            size="md"
            autoComplete="current-password"
            value={current}
            onChange={setCurrent}
            disabled={busy}
          />
          <SecretInput
            id="settings-new-secret"
            label={`New ${newMode === "pin" ? "PIN" : "password"}`}
            mode={newMode}
            size="md"
            autoComplete="new-password"
            placeholder={newMode === "pin" ? "4–12 digits" : "8+ characters"}
            value={next}
            onChange={setNext}
            disabled={busy}
          />
          <SecretInput
            id="settings-confirm-secret"
            label={`Confirm new ${newMode === "pin" ? "PIN" : "password"}`}
            mode={newMode}
            size="md"
            autoComplete="new-password"
            value={confirm}
            onChange={setConfirm}
            disabled={busy}
          />
        </div>
        <div className="flex justify-end">
          <Button
            type="submit"
            variant="primary"
            size="sm"
            loading={busy}
            disabled={busy || !current || !next || !confirm}
          >
            Update {newMode === "pin" ? "PIN" : "password"}
          </Button>
        </div>
      </form>

      <div className="mt-4 flex flex-col gap-3 border-t border-line pt-4">
        <p className="text-xs font-semibold uppercase tracking-[0.08em] text-slate-500">
          Recovery key
        </p>
        {newRecoveryKey ? (
          <div className="flex flex-col gap-2">
            <RecoveryKeyPanel recoveryKey={newRecoveryKey} requireAck={false} compact />
            <div className="flex justify-end">
              <Button variant="ghost" size="xs" onClick={() => setNewRecoveryKey(null)}>
                Hide key
              </Button>
            </div>
          </div>
        ) : (
          <form onSubmit={regenerateKey} className="flex flex-col gap-3 sm:flex-row sm:items-end">
            <div className="flex-1">
              <SecretInput
                id="settings-recovery-password"
                label={`Verify current ${activeMode === "pin" ? "PIN" : "password"} to issue a new recovery key`}
                mode={activeMode}
                size="md"
                autoComplete="current-password"
                value={recoveryPassword}
                onChange={setRecoveryPassword}
                disabled={recoveryBusy}
                error={recoveryError}
              />
            </div>
            <Button
              type="submit"
              variant="secondary"
              size="md"
              icon="key"
              loading={recoveryBusy}
              disabled={recoveryBusy || !recoveryPassword}
            >
              Regenerate key
            </Button>
          </form>
        )}
      </div>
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
      await Promise.all([
        qc.invalidateQueries({ queryKey: ["github-status"] }),
        qc.invalidateQueries({ queryKey: ["system-status"] }),
        qc.invalidateQueries({ queryKey: ["repos"] }),
        qc.invalidateQueries({ queryKey: ["dashboard"] }),
      ]);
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
    <form onSubmit={submit} className="mt-4 flex flex-col gap-3 border-t border-line pt-4">
      <p className="text-xs font-semibold uppercase tracking-[0.08em] text-slate-500">
        {status.source === "env"
          ? "Save a token in DevSLM (overrides the server env token)"
          : "Connect GitHub"}
      </p>
      <p className="text-xs leading-relaxed text-slate-400">
        DevSLM validates the token against GitHub, encrypts it at rest, and uses it immediately — no
        server restart or env edit needed. GitHub stays completely optional and independent of your
        local lock.{" "}
        <a
          className="font-medium text-brand-300 hover:text-brand-200"
          href="https://github.com/settings/tokens/new?scopes=repo,workflow"
          target="_blank"
          rel="noreferrer"
        >
          Create a fine-grained or classic PAT
        </a>
        .
      </p>
      {error && (
        <p className="rounded-lg border border-danger/25 bg-danger/[0.08] px-3 py-2 text-xs text-danger">
          {error}
        </p>
      )}
      <Field label="Personal access token">
        <SecretInput
          id="settings-github-token"
          mode="token"
          size="md"
          autoComplete="off"
          value={token}
          onChange={setToken}
          placeholder="ghp_… or github_pat_…"
          disabled={busy}
        />
      </Field>
      <Field label="Webhook secret (optional)">
        <SecretInput
          id="settings-github-webhook"
          mode="token"
          size="md"
          autoComplete="off"
          value={webhookSecret}
          onChange={setWebhookSecret}
          placeholder={
            status.webhookSecretConfigured
              ? "Leave blank to keep the current secret"
              : "Used to verify incoming GitHub webhooks"
          }
          disabled={busy}
        />
      </Field>
      <div>
        <Button
          type="submit"
          variant="primary"
          size="sm"
          icon="link"
          loading={busy}
          disabled={busy || !token.trim()}
        >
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
      await Promise.all([
        qc.invalidateQueries({ queryKey: ["github-status"] }),
        qc.invalidateQueries({ queryKey: ["system-status"] }),
        qc.invalidateQueries({ queryKey: ["repos"] }),
        qc.invalidateQueries({ queryKey: ["dashboard"] }),
      ]);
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
    <Card
      title="GitHub"
      subtitle="Optional repository access for code review, tests, CI and security scans"
      icon="git-branch"
    >
      {statusQuery.isError ? (
        <QueryError
          error={statusQuery.error}
          onRetry={() => void statusQuery.refetch()}
          title="Couldn't load GitHub status"
        />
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
            <Pill
              label={status.connected ? "Connected" : "Not connected"}
              tone={status.connected ? "success" : "neutral"}
            />
            {status.login && <span className="text-sm text-slate-300">@{status.login}</span>}
          </div>
          <div className="mt-2 flex flex-col divide-y divide-line">
            <MetaRow
              label="Token source"
              value={
                status.source === "settings"
                  ? "Saved in DevSLM (encrypted)"
                  : status.source === "env"
                    ? "Server environment (GITHUB_TOKEN)"
                    : "None"
              }
            />
            {status.maskedToken && (
              <MetaRow
                label="Token"
                value={<span className="font-mono text-xs">{status.maskedToken}</span>}
              />
            )}
            {status.connectedAt && (
              <MetaRow label="Connected" value={relativeTime(status.connectedAt)} />
            )}
            {status.lastSyncAt && (
              <MetaRow label="Last repository sync" value={relativeTime(status.lastSyncAt)} />
            )}
            <MetaRow
              label="Webhook secret"
              value={
                status.webhookSecretConfigured
                  ? `Configured (${status.webhookSecretSource})`
                  : "Not configured"
              }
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
            <div className="mt-4 flex flex-wrap items-center gap-2 border-t border-line pt-4">
              <Button
                variant="secondary"
                size="sm"
                icon="refresh"
                loading={connectRepo.isPending}
                disabled={connectRepo.isPending}
                onClick={sync}
              >
                Sync repositories
              </Button>
              {status.source === "settings" &&
                (confirming ? (
                  <>
                    <span className="text-xs text-slate-400">Remove the saved token?</span>
                    <Button
                      variant="danger"
                      size="sm"
                      loading={busy}
                      disabled={busy}
                      onClick={disconnect}
                    >
                      Confirm disconnect
                    </Button>
                    <Button
                      variant="ghost"
                      size="sm"
                      disabled={busy}
                      onClick={() => setConfirming(false)}
                    >
                      Cancel
                    </Button>
                  </>
                ) : (
                  <Button
                    variant="ghost"
                    size="sm"
                    disabled={busy}
                    onClick={() => setConfirming(true)}
                  >
                    Disconnect
                  </Button>
                ))}
            </div>
          ) : (
            <p className="mt-3 text-xs leading-relaxed text-slate-400">
              No GitHub token is configured. DevSLM remains usable offline — connect a token below
              anytime to enable repository features.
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
  useMe(!!token);
  return (
    <div className="flex flex-col gap-6 lg:gap-8">
      <PageHeader
        title="Settings"
        description="Local security and repository connections for this DevSLM workspace."
      />
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12 lg:items-start">
        <div className="lg:col-span-7">
          <LocalSecurityCard />
        </div>
        <div className="lg:col-span-5">
          <GithubCard />
        </div>
      </div>
    </div>
  );
}
