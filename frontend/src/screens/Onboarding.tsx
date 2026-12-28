import { useEffect, useMemo, useState } from "react";
import type { FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { useQueryClient } from "@tanstack/react-query";
import { ApiError, apiPost, errorMessage } from "../api/client";
import { useAuthStatus, useGithubStatus } from "../api/queries";
import type {
  AuthMode,
  AuthSetupResponse,
  ChangeCredentialResponse,
  GithubStatus,
} from "../api/types";
import { Button } from "../components/Button";
import { Icon } from "../components/Icon";
import { LogoMark } from "../components/Logo";
import { Pill } from "../components/Pill";
import { OnboardingLayout } from "../components/onboarding/OnboardingLayout";
import type { OnboardingStepMeta } from "../components/onboarding/OnboardingLayout";
import { RecoveryKeyPanel } from "../components/onboarding/RecoveryKeyPanel";
import { SecretInput } from "../components/onboarding/SecretInput";
import { setSession, useToken } from "../lib/auth";

const STEPS: OnboardingStepMeta[] = [
  { id: "welcome", label: "Welcome" },
  { id: "security", label: "Local Security" },
  { id: "github", label: "GitHub" },
  { id: "complete", label: "Ready" },
];

function passwordStrength(value: string): { score: number; label: string; color: string } {
  if (!value) return { score: 0, label: "", color: "bg-white/10" };
  let score = 0;
  if (value.length >= 8) score += 1;
  if (value.length >= 12) score += 1;
  if (/[A-Z]/.test(value) && /[a-z]/.test(value)) score += 1;
  if (/\d/.test(value) || /[^A-Za-z0-9]/.test(value)) score += 1;
  const clamped = Math.min(4, Math.max(1, score));
  if (clamped <= 1) return { score: 1, label: "Weak", color: "bg-danger" };
  if (clamped === 2) return { score: 2, label: "Fair", color: "bg-warn" };
  if (clamped === 3) return { score: 3, label: "Strong", color: "bg-amint" };
  return { score: 4, label: "Very strong", color: "bg-success" };
}

function RuleCheck({ ok, label }: { ok: boolean; label: string }) {
  return (
    <div
      className={`flex items-center gap-1.5 text-[11px] transition-colors ${
        ok ? "text-amint" : "text-slate-500"
      }`}
    >
      <span
        className={`flex h-3.5 w-3.5 items-center justify-center rounded-full border transition-colors ${
          ok
            ? "border-amint/50 bg-amint/15 text-amint"
            : "border-white/15 bg-transparent text-transparent"
        }`}
      >
        <Icon name="check" size={9} strokeWidth={3} />
      </span>
      <span>{label}</span>
    </div>
  );
}

function ModeToggle({
  mode,
  onChange,
  disabled,
}: {
  mode: AuthMode;
  onChange: (next: AuthMode) => void;
  disabled?: boolean;
}) {
  return (
    <div
      role="radiogroup"
      aria-label="Protection type"
      className="relative grid grid-cols-2 rounded-[12px] border border-white/[0.1] bg-white/[0.03] p-1"
    >
      <button
        type="button"
        role="radio"
        aria-checked={mode === "password"}
        disabled={disabled}
        onClick={() => onChange("password")}
        className={`flex h-9 items-center justify-center gap-1.5 rounded-[9px] text-xs font-medium transition-all ${
          mode === "password"
            ? "bg-white/[0.11] text-fg shadow-[inset_0_1px_0_rgba(255,255,255,0.12)]"
            : "text-slate-400 hover:text-slate-200"
        }`}
      >
        <Icon name="lock" size={13} />
        Password
      </button>
      <button
        type="button"
        role="radio"
        aria-checked={mode === "pin"}
        disabled={disabled}
        onClick={() => onChange("pin")}
        className={`flex h-9 items-center justify-center gap-1.5 rounded-[9px] text-xs font-medium transition-all ${
          mode === "pin"
            ? "bg-white/[0.11] text-fg shadow-[inset_0_1px_0_rgba(255,255,255,0.12)]"
            : "text-slate-400 hover:text-slate-200"
        }`}
      >
        <Icon name="shield-check" size={13} />
        PIN
      </button>
    </div>
  );
}

function WelcomeStep({ onStart }: { onStart: () => void }) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Enter" && !e.metaKey && !e.ctrlKey && !e.altKey) {
        onStart();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onStart]);

  return (
    <div className="step-enter flex flex-col items-center text-center">
      <div className="onboarding-logo-glow stagger-1 mb-9">
        <LogoMark size={78} />
      </div>

      <h1 className="stagger-2 text-[36px] font-semibold leading-[1.1] tracking-[-0.035em] text-fg sm:text-[42px]">
        Welcome to Dev<span className="text-slate-500">SLM</span>
      </h1>

      <p className="stagger-3 mt-4 max-w-[390px] text-[15px] leading-[1.6] text-slate-400">
        Your private, local-first AI engineering workspace. Code reviews, agents, and security scans
        run right on your machine — no cloud account required.
      </p>

      <div className="stagger-3 mt-7 flex flex-wrap items-center justify-center gap-2">
        {[
          { icon: "cpu" as const, label: "Runs locally" },
          { icon: "shield-check" as const, label: "Offline ready" },
          { icon: "lock" as const, label: "Encrypted secrets" },
        ].map((item) => (
          <span
            key={item.label}
            className="inline-flex items-center gap-1.5 rounded-full border border-white/[0.08] bg-white/[0.025] px-3 py-1 text-[11px] font-medium text-slate-300 backdrop-blur-sm"
          >
            <Icon name={item.icon} size={12} className="text-alav" />
            {item.label}
          </span>
        ))}
      </div>

      <div className="stagger-4 mt-10 flex flex-col items-center gap-3">
        <Button
          type="button"
          variant="primary"
          size="md"
          iconRight="arrow-right"
          onClick={onStart}
          className="h-12 min-w-[200px] rounded-[13px] px-7 text-[15px] shadow-[0_0_32px_rgba(201,208,236,0.22)] hover:shadow-[0_0_40px_rgba(201,208,236,0.34)]"
        >
          Get Started
        </Button>
        <span className="inline-flex items-center gap-1.5 text-[11px] text-slate-500">
          Press
          <kbd className="rounded border border-white/[0.12] bg-white/[0.05] px-1.5 py-0.5 font-mono text-[10px] text-slate-300">
            Enter
          </kbd>
          to begin
        </span>
      </div>
    </div>
  );
}

function SecurityStep({
  alreadyConfigured,
  configuredMode,
  recoveryKey,
  onSetupSuccess,
  onContinue,
  onUpdatedMode,
}: {
  alreadyConfigured: boolean;
  configuredMode: AuthMode;
  recoveryKey: string | null;
  onSetupSuccess: (res: AuthSetupResponse) => void;
  onContinue: () => void;
  onUpdatedMode: (mode: AuthMode) => void;
}) {
  const [mode, setMode] = useState<AuthMode>("password");
  const [secret, setSecret] = useState("");
  const [confirm, setConfirm] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  // Replay mode (already configured & authenticated): allow optional update.
  const [showUpdate, setShowUpdate] = useState(false);
  const [currentSecret, setCurrentSecret] = useState("");
  const [updatedOk, setUpdatedOk] = useState(false);

  const strength = useMemo(() => passwordStrength(secret), [secret]);
  const lengthValid =
    mode === "pin" ? secret.length >= 4 && secret.length <= 12 : secret.length >= 8;
  const maxBytesValid =
    mode === "pin" ? true : new TextEncoder().encode(secret).length <= 72;
  const confirmValid = secret.length > 0 && secret === confirm;
  const canSubmit = lengthValid && maxBytesValid && confirmValid && !busy;

  const switchMode = (next: AuthMode) => {
    setMode(next);
    setSecret("");
    setConfirm("");
    setError(null);
  };

  // Fresh setup completed -> show mandatory one-time recovery key screen.
  if (recoveryKey) {
    return (
      <div className="step-enter">
        <RecoveryKeyPanel recoveryKey={recoveryKey} onContinue={onContinue} />
      </div>
    );
  }

  // Explicitly restarted onboarding while already protected.
  if (alreadyConfigured) {
    const handleUpdate = async (e: FormEvent) => {
      e.preventDefault();
      setError(null);
      if (!confirmValid) {
        setError("Confirmation does not match.");
        return;
      }
      setBusy(true);
      try {
        const res = await apiPost<ChangeCredentialResponse>("/api/auth/change-password", {
          currentPassword: currentSecret,
          newPassword: secret,
          mode,
        });
        setSession(res.token, res.user);
        onUpdatedMode(res.authMode);
        setCurrentSecret("");
        setSecret("");
        setConfirm("");
        setShowUpdate(false);
        setUpdatedOk(true);
      } catch (err) {
        setError(errorMessage(err));
      } finally {
        setBusy(false);
      }
    };

    return (
      <div className="step-enter flex flex-col items-center text-center">
        <div className="mb-5 flex h-12 w-12 items-center justify-center rounded-2xl border border-amint/25 bg-amint/10 text-amint shadow-[0_0_24px_rgba(207,221,204,0.14)]">
          <Icon name="shield-check" size={22} />
        </div>
        <h2 className="text-[28px] font-semibold tracking-[-0.03em] text-fg">
          Local security is active
        </h2>
        <p className="mt-2 max-w-[380px] text-sm leading-relaxed text-slate-400">
          This workspace is already protected by a local{" "}
          <span className="font-medium text-slate-200">{configuredMode.toUpperCase()}</span>. You
          can keep it as is or update it before continuing.
        </p>

        {updatedOk && (
          <div className="mt-4 inline-flex items-center gap-1.5 rounded-full border border-success/25 bg-success/10 px-3 py-1 text-xs text-success">
            <Icon name="check" size={12} />
            Local protection updated
          </div>
        )}

        {showUpdate ? (
          <form
            onSubmit={handleUpdate}
            className="mt-6 flex w-full flex-col gap-3.5 rounded-2xl border border-white/[0.1] bg-white/[0.025] p-5 text-left backdrop-blur-xl"
          >
            <ModeToggle mode={mode} onChange={switchMode} disabled={busy} />
            {error && (
              <p
                className="rounded-xl border border-danger/25 bg-danger/10 px-3 py-2 text-xs text-danger"
                role="alert"
              >
                {error}
              </p>
            )}
            <SecretInput
              id="replay-current"
              label={`Current ${configuredMode === "pin" ? "PIN" : "password"}`}
              mode={configuredMode}
              value={currentSecret}
              onChange={setCurrentSecret}
              autoComplete="current-password"
              size="md"
              disabled={busy}
            />
            <SecretInput
              id="replay-new"
              label={`New ${mode === "pin" ? "PIN" : "password"}`}
              mode={mode}
              value={secret}
              onChange={setSecret}
              autoComplete="new-password"
              placeholder={mode === "pin" ? "4–12 digits" : "At least 8 characters"}
              size="md"
              disabled={busy}
            />
            <SecretInput
              id="replay-confirm"
              label={`Confirm new ${mode === "pin" ? "PIN" : "password"}`}
              mode={mode}
              value={confirm}
              onChange={setConfirm}
              autoComplete="new-password"
              size="md"
              disabled={busy}
              error={confirm.length > 0 && secret !== confirm ? "Values do not match." : null}
            />
            <div className="mt-1 flex items-center justify-end gap-2">
              <Button
                type="button"
                variant="ghost"
                size="sm"
                disabled={busy}
                onClick={() => {
                  setShowUpdate(false);
                  setError(null);
                }}
              >
                Cancel
              </Button>
              <Button
                type="submit"
                variant="primary"
                size="sm"
                loading={busy}
                disabled={!canSubmit || !currentSecret}
              >
                Update
              </Button>
            </div>
          </form>
        ) : (
          <div className="mt-7 flex w-full flex-col gap-3">
            <Button
              type="button"
              variant="primary"
              size="md"
              iconRight="arrow-right"
              className="h-11 w-full rounded-[12px]"
              onClick={onContinue}
            >
              Keep & Continue
            </Button>
            <Button
              type="button"
              variant="ghost"
              size="md"
              icon="lock"
              className="h-10 w-full rounded-[12px]"
              onClick={() => setShowUpdate(true)}
            >
              Change password or PIN
            </Button>
          </div>
        )}
      </div>
    );
  }

  // First launch — strictly mandatory, NO skip option.
  const handleSetup = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    if (!lengthValid) {
      setError(
        mode === "pin"
          ? "PIN must be between 4 and 12 digits."
          : "Password must be at least 8 characters.",
      );
      return;
    }
    if (!maxBytesValid) {
      setError("Password must be at most 72 bytes.");
      return;
    }
    if (!confirmValid) {
      setError("Confirmation does not match.");
      return;
    }

    setBusy(true);
    try {
      const res = await apiPost<AuthSetupResponse>("/api/auth/setup", {
        mode,
        secret,
        confirmSecret: confirm,
      });
      onSetupSuccess(res);
    } catch (err) {
      if (err instanceof ApiError && err.code === "ALREADY_CONFIGURED") {
        setError("Local security is already configured. Please unlock DevSLM instead.");
      } else {
        setError(errorMessage(err));
      }
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="step-enter flex flex-col items-center text-center">
      <div className="mb-5 flex h-12 w-12 items-center justify-center rounded-2xl border border-alav/25 bg-alav/10 text-alav shadow-[0_0_24px_rgba(201,208,236,0.16)]">
        <Icon name="lock" size={22} />
      </div>

      <h2 className="text-[28px] font-semibold tracking-[-0.03em] text-fg">
        Secure your workspace
      </h2>
      <p className="mt-2 max-w-[380px] text-sm leading-relaxed text-slate-400">
        Create a local password or PIN to lock DevSLM on this machine. This step is required and
        never uses a remote account.
      </p>

      <form
        onSubmit={handleSetup}
        className="mt-7 flex w-full flex-col gap-4 rounded-2xl border border-white/[0.09] bg-white/[0.025] p-5 text-left backdrop-blur-xl"
      >
        <ModeToggle mode={mode} onChange={switchMode} disabled={busy} />

        {error && (
          <p
            className="flex items-center gap-2 rounded-xl border border-danger/25 bg-danger/10 px-3 py-2 text-xs text-danger"
            role="alert"
          >
            <Icon name="alert-triangle" size={13} className="shrink-0" />
            <span>{error}</span>
          </p>
        )}

        <div className="flex flex-col gap-3.5">
          <SecretInput
            id="setup-secret"
            label={mode === "pin" ? "Create local PIN" : "Create local password"}
            hint={mode === "pin" ? "4–12 digits" : "8+ characters"}
            mode={mode}
            autoFocus
            autoComplete="new-password"
            value={secret}
            onChange={setSecret}
            placeholder={mode === "pin" ? "Enter 4–12 digit PIN" : "Enter a strong password"}
            disabled={busy}
          />

          {mode === "password" && secret.length > 0 && (
            <div className="flex items-center gap-2.5 px-0.5">
              <div className="grid flex-1 grid-cols-4 gap-1">
                {[1, 2, 3, 4].map((idx) => (
                  <span
                    key={idx}
                    className={`h-1 rounded-full transition-all duration-300 ${
                      idx <= strength.score ? strength.color : "bg-white/[0.09]"
                    }`}
                  />
                ))}
              </div>
              <span className="w-20 text-right text-[11px] font-medium text-slate-400">
                {strength.label}
              </span>
            </div>
          )}

          <SecretInput
            id="setup-confirm"
            label={mode === "pin" ? "Confirm PIN" : "Confirm password"}
            mode={mode}
            autoComplete="new-password"
            value={confirm}
            onChange={setConfirm}
            placeholder={mode === "pin" ? "Re-enter PIN" : "Re-enter password"}
            disabled={busy}
            error={
              confirm.length > 0 && secret !== confirm
                ? mode === "pin"
                  ? "PINs do not match."
                  : "Passwords do not match."
                : null
            }
          />
        </div>

        <div className="flex flex-wrap gap-x-4 gap-y-1.5 border-t border-white/[0.07] pt-3">
          <RuleCheck
            ok={lengthValid}
            label={mode === "pin" ? "4–12 digits" : "At least 8 characters"}
          />
          {mode === "password" && !maxBytesValid && (
            <span className="text-[11px] text-danger">Max 72 bytes</span>
          )}
          <RuleCheck ok={confirmValid} label="Confirmation matches" />
        </div>

        <Button
          type="submit"
          variant="primary"
          size="md"
          loading={busy}
          disabled={!canSubmit}
          iconRight="arrow-right"
          className="mt-1 h-11 w-full rounded-[12px]"
        >
          {busy ? "Securing workspace…" : "Create & Continue"}
        </Button>
      </form>

      <p className="mt-4 max-w-[380px] text-[11px] leading-relaxed text-slate-500">
        Stored with salted <span className="font-mono text-slate-400">bcrypt</span> hashing in your
        local database. You&apos;ll receive a one-time recovery key next.
      </p>
    </div>
  );
}

function GithubStep({
  onContinue,
  onSkip,
  onConnectedChange,
}: {
  onContinue: () => void;
  onSkip: () => void;
  onConnectedChange: (status: GithubStatus) => void;
}) {
  const qc = useQueryClient();
  const statusQuery = useGithubStatus();
  const status = statusQuery.data;

  const [token, setToken] = useState("");
  const [webhookSecret, setWebhookSecret] = useState("");
  const [showWebhook, setShowWebhook] = useState(false);
  const [busy, setBusy] = useState(false);
  const [disconnecting, setDisconnecting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (status) onConnectedChange(status);
  }, [status, onConnectedChange]);

  const handleConnect = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    const trimmed = token.trim();
    if (!trimmed) {
      setError("Paste a GitHub personal access token to connect.");
      return;
    }
    setBusy(true);
    try {
      const updated = await apiPost<GithubStatus>("/api/settings/github/connect", {
        token: trimmed,
        webhookSecret: webhookSecret.trim() || undefined,
      });
      setToken("");
      setWebhookSecret("");
      qc.setQueryData(["github-status"], updated);
      await qc.invalidateQueries({ queryKey: ["repos"] });
      onConnectedChange(updated);
    } catch (err) {
      setError(
        err instanceof ApiError && err.code === "GITHUB_TOKEN_INVALID"
          ? "GitHub rejected this token. Verify it was copied completely and hasn't expired."
          : err instanceof ApiError && err.code === "GITHUB_UNREACHABLE"
            ? "Could not reach GitHub right now. You can skip for now and connect later in Settings."
            : errorMessage(err),
      );
    } finally {
      setBusy(false);
    }
  };

  const handleDisconnect = async () => {
    setDisconnecting(true);
    setError(null);
    try {
      const updated = await apiPost<GithubStatus>("/api/settings/github/disconnect", {});
      qc.setQueryData(["github-status"], updated);
      await qc.invalidateQueries({ queryKey: ["repos"] });
      onConnectedChange(updated);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setDisconnecting(false);
    }
  };

  const isConnected = !!status?.connected;

  return (
    <div className="step-enter flex flex-col items-center text-center">
      <div className="mb-5 flex h-12 w-12 items-center justify-center rounded-2xl border border-white/[0.14] bg-white/[0.05] text-fg shadow-[0_0_24px_rgba(255,255,255,0.06)]">
        <Icon name="github" size={24} />
      </div>

      <div className="flex items-center gap-2">
        <h2 className="text-[28px] font-semibold tracking-[-0.03em] text-fg">Connect GitHub</h2>
        <span className="rounded-full border border-white/[0.1] bg-white/[0.04] px-2 py-0.5 text-[10px] font-medium uppercase tracking-[0.06em] text-slate-400">
          Optional
        </span>
      </div>
      <p className="mt-2 max-w-[400px] text-sm leading-relaxed text-slate-400">
        Connect a Personal Access Token to enable repository analysis, PR reviews, and CI sync.
        DevSLM works fully offline without GitHub.
      </p>

      {isConnected && status ? (
        <div className="mt-7 w-full rounded-2xl border border-success/25 bg-success/[0.06] p-5 text-left backdrop-blur-xl">
          <div className="flex items-center justify-between gap-3">
            <div className="flex items-center gap-3">
              <div className="animate-pop-in flex h-10 w-10 items-center justify-center rounded-xl bg-success/15 text-success">
                <Icon name="check" size={18} strokeWidth={2.5} />
              </div>
              <div>
                <p className="text-sm font-semibold text-fg">
                  {status.login ? `@${status.login}` : "GitHub connected"}
                </p>
                <p className="text-xs text-slate-400">
                  {status.source === "settings"
                    ? "Encrypted & stored locally"
                    : "Loaded from server environment"}
                </p>
              </div>
            </div>
            {status.maskedToken && (
              <span className="rounded-lg border border-white/[0.09] bg-black/40 px-2.5 py-1 font-mono text-[11px] text-slate-300">
                {status.maskedToken}
              </span>
            )}
          </div>

          {status.scopes.length > 0 && (
            <div className="mt-3.5 flex flex-wrap gap-1.5">
              {status.scopes.map((scope) => (
                <Pill key={scope} label={scope} />
              ))}
            </div>
          )}

          <div className="mt-5 flex items-center justify-between gap-3">
            {status.source === "settings" ? (
              <Button
                type="button"
                variant="ghost"
                size="sm"
                loading={disconnecting}
                disabled={disconnecting}
                onClick={handleDisconnect}
              >
                Disconnect
              </Button>
            ) : (
              <span className="text-[11px] text-slate-500">Manage anytime in Settings</span>
            )}
            <Button
              type="button"
              variant="primary"
              size="md"
              iconRight="arrow-right"
              className="h-10 rounded-[11px] px-5"
              onClick={onContinue}
            >
              Continue
            </Button>
          </div>
        </div>
      ) : (
        <form
          onSubmit={handleConnect}
          className="mt-7 flex w-full flex-col gap-3.5 rounded-2xl border border-white/[0.09] bg-white/[0.025] p-5 text-left backdrop-blur-xl"
        >
          {error && (
            <p
              className="flex items-start gap-2 rounded-xl border border-danger/25 bg-danger/10 px-3 py-2 text-xs leading-relaxed text-danger"
              role="alert"
            >
              <Icon name="alert-triangle" size={13} className="mt-0.5 shrink-0" />
              <span>{error}</span>
            </p>
          )}

          <SecretInput
            id="onboarding-github-pat"
            label="Personal Access Token"
            mode="token"
            autoComplete="off"
            value={token}
            onChange={setToken}
            placeholder="ghp_… or github_pat_…"
            disabled={busy}
            size="md"
          />

          <div className="flex items-center justify-between text-[11px]">
            <a
              href="https://github.com/settings/tokens/new?scopes=repo,workflow"
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1 font-medium text-alav transition-colors hover:text-brand-200"
            >
              Create token on GitHub
              <Icon name="arrow-up-right" size={11} />
            </a>
            <button
              type="button"
              onClick={() => setShowWebhook((v) => !v)}
              className="text-slate-500 transition-colors hover:text-slate-300"
            >
              {showWebhook ? "Hide webhook secret" : "+ Webhook secret"}
            </button>
          </div>

          {showWebhook && (
            <SecretInput
              id="onboarding-webhook-secret"
              label="Webhook secret"
              hint="optional"
              mode="token"
              autoComplete="off"
              value={webhookSecret}
              onChange={setWebhookSecret}
              placeholder="Used to verify incoming GitHub webhooks"
              disabled={busy}
              size="md"
            />
          )}

          <div className="mt-1 flex flex-col gap-2">
            <Button
              type="submit"
              variant="primary"
              size="md"
              icon="link"
              loading={busy}
              disabled={busy || !token.trim()}
              className="h-11 w-full rounded-[12px]"
            >
              {busy ? "Verifying with GitHub…" : "Connect & Verify"}
            </Button>
            <Button
              type="button"
              variant="ghost"
              size="md"
              disabled={busy}
              onClick={onSkip}
              className="h-10 w-full rounded-[12px] text-slate-400 hover:text-fg"
            >
              Skip for now
            </Button>
          </div>
        </form>
      )}

      <p className="mt-4 max-w-[380px] text-[11px] leading-relaxed text-slate-500">
        Tokens are validated with GitHub and Fernet-encrypted at rest. You can connect or
        disconnect anytime in Settings.
      </p>
    </div>
  );
}

function CompletionStep({
  authMode,
  recoverySaved,
  githubStatus,
  launching,
  error,
  onLaunch,
}: {
  authMode: AuthMode;
  recoverySaved: boolean;
  githubStatus: GithubStatus | null;
  launching: boolean;
  error: string | null;
  onLaunch: () => void;
}) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Enter" && !e.metaKey && !e.ctrlKey && !e.altKey && !launching) {
        onLaunch();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onLaunch, launching]);

  const rows = [
    {
      icon: "lock" as const,
      label: "Local security",
      value: authMode === "pin" ? "PIN active" : "Password active",
      tone: "text-amint",
    },
    {
      icon: "key" as const,
      label: "Recovery key",
      value: recoverySaved ? "Saved" : "Configured",
      tone: "text-ayellow",
    },
    {
      icon: "github" as const,
      label: "GitHub",
      value: githubStatus?.connected
        ? githubStatus.login
          ? `Connected (@${githubStatus.login})`
          : "Connected"
        : "Skipped · add in Settings",
      tone: githubStatus?.connected ? "text-success" : "text-slate-400",
    },
  ];

  return (
    <div className="step-enter flex flex-col items-center text-center">
      <div className="onboarding-logo-glow animate-pop-in mb-7 flex h-[68px] w-[68px] items-center justify-center rounded-2xl border border-amint/30 bg-gradient-to-br from-ayellow/15 via-amint/15 to-alav/20 text-amint shadow-[0_0_32px_rgba(207,221,204,0.18)]">
        <Icon name="check" size={32} strokeWidth={2.4} />
      </div>

      <h2 className="stagger-1 text-[32px] font-semibold tracking-[-0.03em] text-fg">
        You&apos;re all set
      </h2>
      <p className="stagger-2 mt-2.5 max-w-[380px] text-[15px] leading-relaxed text-slate-400">
        DevSLM is configured locally and ready to launch. Your workspace stays locked whenever you
        return.
      </p>

      <div className="stagger-3 mt-7 w-full divide-y divide-white/[0.07] rounded-2xl border border-white/[0.09] bg-white/[0.025] px-4 backdrop-blur-xl">
        {rows.map((row) => (
          <div key={row.label} className="flex items-center justify-between gap-4 py-3.5 text-sm">
            <span className="inline-flex items-center gap-2 text-slate-400">
              <Icon name={row.icon} size={14} className="text-slate-500" />
              {row.label}
            </span>
            <span className={`font-medium ${row.tone}`}>{row.value}</span>
          </div>
        ))}
      </div>

      {error && (
        <p className="mt-4 w-full rounded-xl border border-danger/25 bg-danger/10 px-3 py-2 text-xs text-danger">
          {error}
        </p>
      )}

      <Button
        type="button"
        variant="primary"
        size="md"
        iconRight="arrow-right"
        loading={launching}
        disabled={launching}
        onClick={onLaunch}
        className="stagger-4 mt-7 h-12 w-full rounded-[13px] text-[15px] shadow-[0_0_32px_rgba(201,208,236,0.22)] hover:shadow-[0_0_40px_rgba(201,208,236,0.34)]"
      >
        {launching ? "Launching…" : "Launch DevSLM"}
      </Button>
    </div>
  );
}

export default function Onboarding() {
  const navigate = useNavigate();
  const qc = useQueryClient();
  const token = useToken();
  const statusQuery = useAuthStatus();
  const authStatus = statusQuery.data;

  const [step, setStep] = useState<number>(0);
  const [setupJustDone, setSetupJustDone] = useState(false);
  const [recoveryKey, setRecoveryKey] = useState<string | null>(null);
  const [configuredMode, setConfiguredMode] = useState<AuthMode>("password");
  const [githubStatus, setGithubStatus] = useState<GithubStatus | null>(null);
  const [launching, setLaunching] = useState(false);
  const [launchError, setLaunchError] = useState<string | null>(null);

  const alreadyConfigured = !!authStatus && !authStatus.setupRequired && !setupJustDone;

  useEffect(() => {
    if (authStatus?.authMode) {
      setConfiguredMode(authStatus.authMode);
    }
  }, [authStatus?.authMode]);

  // If the user closed the tab after setting password/PIN but before finishing
  // onboarding, jump straight to GitHub once they unlock.
  useEffect(() => {
    if (alreadyConfigured && token && step === 0) {
      // Let them start cleanly on Welcome if they explicitly restarted,
      // or smoothly proceed through the steps.
    }
  }, [alreadyConfigured, token, step]);

  const handleSetupSuccess = (res: AuthSetupResponse) => {
    setSetupJustDone(true);
    setConfiguredMode(res.authMode);
    setRecoveryKey(res.recoveryKey);
    setSession(res.token, res.user);
    qc.setQueryData(["auth-status"], {
      setupRequired: false,
      onboardingCompleted: false,
      authMode: res.authMode,
      recoveryKeyConfigured: true,
    });
    qc.setQueryData(["me"], res.user);
  };

  const handleLaunch = async () => {
    setLaunchError(null);
    setLaunching(true);
    try {
      await apiPost("/api/auth/complete-onboarding", {});
      qc.setQueryData(["auth-status"], (prev: typeof authStatus) =>
        prev
          ? { ...prev, setupRequired: false, onboardingCompleted: true }
          : {
              setupRequired: false,
              onboardingCompleted: true,
              authMode: configuredMode,
              recoveryKeyConfigured: true,
            },
      );
      await qc.invalidateQueries({ queryKey: ["me"] });
      navigate("/dashboard", { replace: true });
    } catch (err) {
      setLaunchError(errorMessage(err));
      setLaunching(false);
    }
  };

  const canGoBack = step > 0 && !(step === 1 && recoveryKey !== null) && !(step === 2 && setupJustDone);
  const goBack = () => {
    if (step === 2 && setupJustDone) return;
    setStep((s) => Math.max(0, s - 1));
  };

  return (
    <OnboardingLayout
      steps={STEPS}
      currentStep={step}
      onBack={canGoBack ? goBack : undefined}
      topRight={
        step === 0 ? (
          <span className="font-mono text-[11px] text-slate-500">v0.1</span>
        ) : (
          <span className="text-[11px] font-medium text-slate-500">
            Step {step + 1} of {STEPS.length}
          </span>
        )
      }
      maxWidth={step === 0 ? "max-w-[520px]" : "max-w-[440px]"}
    >
      {step === 0 && <WelcomeStep onStart={() => setStep(1)} />}

      {step === 1 && (
        <SecurityStep
          alreadyConfigured={alreadyConfigured}
          configuredMode={configuredMode}
          recoveryKey={recoveryKey}
          onSetupSuccess={handleSetupSuccess}
          onUpdatedMode={setConfiguredMode}
          onContinue={() => setStep(2)}
        />
      )}

      {step === 2 && (
        <GithubStep
          onConnectedChange={setGithubStatus}
          onContinue={() => setStep(3)}
          onSkip={() => setStep(3)}
        />
      )}

      {step === 3 && (
        <CompletionStep
          authMode={configuredMode}
          recoverySaved={recoveryKey !== null}
          githubStatus={githubStatus}
          launching={launching}
          error={launchError}
          onLaunch={handleLaunch}
        />
      )}
    </OnboardingLayout>
  );
}

