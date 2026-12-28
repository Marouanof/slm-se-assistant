import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { useQueryClient } from "@tanstack/react-query";
import { ApiError, apiPost, errorMessage } from "../api/client";
import { useAuthStatus } from "../api/queries";
import type { AuthMode, UnlockResponse } from "../api/types";
import { Button } from "../components/Button";
import { Icon } from "../components/Icon";
import { LogoMark } from "../components/Logo";
import { OnboardingLayout } from "../components/onboarding/OnboardingLayout";
import { RecoveryKeyPanel } from "../components/onboarding/RecoveryKeyPanel";
import { SecretInput } from "../components/onboarding/SecretInput";
import { clearSession, setSession } from "../lib/auth";

interface RecoveryResetResponse {
  token: string;
  user: UnlockResponse["user"];
  authMode: AuthMode;
  recoveryKey: string;
  onboardingCompleted: boolean;
}

type View = "unlock" | "recover" | "reset-local";

export default function Unlock() {
  const navigate = useNavigate();
  const qc = useQueryClient();
  const statusQuery = useAuthStatus();
  const authMode: AuthMode = statusQuery.data?.authMode ?? "password";
  const hasRecoveryKey = statusQuery.data?.recoveryKeyConfigured ?? true;

  const [view, setView] = useState<View>("unlock");

  // Unlock form
  const [secret, setSecret] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [shakeKey, setShakeKey] = useState(0);
  const [lockoutSec, setLockoutSec] = useState(0);

  // Recovery key reset form
  const [recoveryInput, setRecoveryInput] = useState("");
  const [newMode, setNewMode] = useState<AuthMode>(authMode);
  const [newSecret, setNewSecret] = useState("");
  const [confirmSecret, setConfirmSecret] = useState("");
  const [replacementKey, setReplacementKey] = useState<string | null>(null);
  const [pendingOnboarding, setPendingOnboarding] = useState(false);

  // Destructive local reset confirmation
  const [resetPhrase, setResetPhrase] = useState("");

  useEffect(() => {
    setNewMode(authMode);
  }, [authMode]);

  useEffect(() => {
    if (lockoutSec <= 0) return;
    const timer = window.setInterval(() => {
      setLockoutSec((s) => (s > 1 ? s - 1 : 0));
    }, 1000);
    return () => window.clearInterval(timer);
  }, [lockoutSec]);

  const handleUnlock = async (e: FormEvent) => {
    e.preventDefault();
    if (lockoutSec > 0 || !secret) return;
    setError(null);
    setBusy(true);
    try {
      const res = await apiPost<UnlockResponse>("/api/auth/unlock", { secret });
      setSession(res.token, res.user);
      qc.setQueryData(["me"], res.user);
      qc.setQueryData(["auth-status"], {
        setupRequired: false,
        onboardingCompleted: res.onboardingCompleted,
        authMode: res.authMode,
        recoveryKeyConfigured: statusQuery.data?.recoveryKeyConfigured ?? true,
      });
      navigate(res.onboardingCompleted ? "/dashboard" : "/onboarding", { replace: true });
    } catch (err) {
      clearSession();
      setShakeKey((k) => k + 1);
      if (err instanceof ApiError && err.code === "TOO_MANY_ATTEMPTS") {
        const secs = Math.max(1, Math.ceil((err.retryAfterMs ?? 30_000) / 1000));
        setLockoutSec(secs);
        setError(err.message);
      } else if (err instanceof ApiError && err.code === "SETUP_REQUIRED") {
        await qc.invalidateQueries({ queryKey: ["auth-status"] });
        navigate("/onboarding", { replace: true });
      } else {
        setError(
          err instanceof ApiError && err.code === "BAD_CREDENTIALS"
            ? `Incorrect ${authMode === "pin" ? "PIN" : "password"}. Try again.`
            : errorMessage(err),
        );
      }
      setSecret("");
    } finally {
      setBusy(false);
    }
  };

  const handleRecoveryReset = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    if (newSecret !== confirmSecret) {
      setError("Confirmation does not match.");
      return;
    }
    setBusy(true);
    try {
      const res = await apiPost<RecoveryResetResponse>("/api/auth/reset-with-recovery", {
        recoveryKey: recoveryInput.trim(),
        mode: newMode,
        newSecret,
        confirmSecret,
      });
      setSession(res.token, res.user);
      qc.setQueryData(["me"], res.user);
      qc.setQueryData(["auth-status"], {
        setupRequired: false,
        onboardingCompleted: res.onboardingCompleted,
        authMode: res.authMode,
        recoveryKeyConfigured: true,
      });
      setPendingOnboarding(!res.onboardingCompleted);
      setReplacementKey(res.recoveryKey);
    } catch (err) {
      setShakeKey((k) => k + 1);
      if (err instanceof ApiError && err.code === "TOO_MANY_ATTEMPTS") {
        setLockoutSec(Math.max(1, Math.ceil((err.retryAfterMs ?? 30_000) / 1000)));
      }
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  const handleLocalReset = async (e: FormEvent) => {
    e.preventDefault();
    if (resetPhrase.trim() !== "RESET") {
      setError('Type "RESET" exactly to confirm.');
      return;
    }
    setError(null);
    setBusy(true);
    try {
      await apiPost("/api/auth/reset-local", { confirm: "RESET" });
      clearSession();
      qc.clear();
      navigate("/onboarding", { replace: true });
    } catch (err) {
      setError(errorMessage(err));
      setBusy(false);
    }
  };

  if (replacementKey) {
    return (
      <OnboardingLayout maxWidth="max-w-[440px]">
        <div className="step-enter">
          <RecoveryKeyPanel
            recoveryKey={replacementKey}
            title="New recovery key issued"
            subtitle="Your local lock has been updated. Your previous recovery key is now invalid — save this replacement key."
            continueLabel={pendingOnboarding ? "Continue setup" : "Launch DevSLM"}
            onContinue={() =>
              navigate(pendingOnboarding ? "/onboarding" : "/dashboard", { replace: true })
            }
          />
        </div>
      </OnboardingLayout>
    );
  }

  return (
    <OnboardingLayout
      maxWidth="max-w-[420px]"
      onBack={
        view !== "unlock"
          ? () => {
              setView("unlock");
              setError(null);
            }
          : undefined
      }
      backLabel="Back to unlock"
      footer={
        <span className="inline-flex items-center gap-1.5 tracking-[0.01em]">
          <Icon name="shield-check" size={11} className="text-slate-500" />
          Offline unlock · Independent of GitHub connectivity
        </span>
      }
    >
      {view === "unlock" && (
        <div className="step-enter flex flex-col items-center text-center">
          <div className="onboarding-logo-glow mb-7">
            <LogoMark size={62} />
          </div>

          <h1 className="text-[28px] font-semibold tracking-[-0.03em] text-fg">
            Unlock Dev<span className="text-slate-500">SLM</span>
          </h1>
          <p className="mt-2 text-sm text-slate-400">
            Enter your local {authMode === "pin" ? "PIN" : "password"} to continue.
          </p>

          <form
            key={shakeKey}
            onSubmit={handleUnlock}
            className={`mt-7 flex w-full flex-col gap-3.5 rounded-2xl border border-white/[0.09] bg-white/[0.025] p-5 text-left backdrop-blur-xl ${
              shakeKey > 0 ? "animate-shake" : ""
            }`}
          >
            {error && (
              <p
                className="flex items-center gap-2 rounded-xl border border-danger/25 bg-danger/10 px-3 py-2 text-xs text-danger"
                role="alert"
              >
                <Icon name="alert-triangle" size={13} className="shrink-0" />
                <span>{lockoutSec > 0 ? `Too many attempts. Retry in ${lockoutSec}s.` : error}</span>
              </p>
            )}

            <SecretInput
              id="unlock-secret"
              label={authMode === "pin" ? "Local PIN" : "Local password"}
              mode={authMode}
              autoFocus
              autoComplete="current-password"
              value={secret}
              onChange={setSecret}
              placeholder={authMode === "pin" ? "Enter your PIN" : "Enter your password"}
              disabled={busy || lockoutSec > 0}
            />

            <Button
              type="submit"
              variant="primary"
              size="md"
              iconRight="arrow-right"
              loading={busy}
              disabled={busy || !secret || lockoutSec > 0}
              className="mt-1 h-11 w-full rounded-[12px]"
            >
              {lockoutSec > 0 ? `Locked (${lockoutSec}s)` : busy ? "Unlocking…" : "Unlock"}
            </Button>
          </form>

          <button
            type="button"
            onClick={() => {
              setView(hasRecoveryKey ? "recover" : "reset-local");
              setError(null);
            }}
            className="mt-5 text-xs text-slate-500 transition-colors hover:text-slate-300"
          >
            Forgot {authMode === "pin" ? "PIN" : "password"}?
          </button>
        </div>
      )}

      {view === "recover" && (
        <div className="step-enter flex flex-col items-center text-center">
          <div className="mb-4 flex h-12 w-12 items-center justify-center rounded-2xl border border-ayellow/25 bg-ayellow/10 text-ayellow">
            <Icon name="key" size={21} />
          </div>
          <h2 className="text-[24px] font-semibold tracking-[-0.025em] text-fg">
            Reset with recovery key
          </h2>
          <p className="mt-2 max-w-[360px] text-xs leading-relaxed text-slate-400">
            Enter the one-time recovery key saved during setup to set a new local password or PIN
            while keeping your GitHub connection intact.
          </p>

          <form
            key={shakeKey}
            onSubmit={handleRecoveryReset}
            className={`mt-6 flex w-full flex-col gap-3.5 rounded-2xl border border-white/[0.09] bg-white/[0.025] p-5 text-left backdrop-blur-xl ${
              shakeKey > 0 ? "animate-shake" : ""
            }`}
          >
            {error && (
              <p
                className="flex items-center gap-2 rounded-xl border border-danger/25 bg-danger/10 px-3 py-2 text-xs text-danger"
                role="alert"
              >
                <Icon name="alert-triangle" size={13} className="shrink-0" />
                <span>{error}</span>
              </p>
            )}

            <div>
              <label
                htmlFor="recovery-key-input"
                className="mb-1.5 block text-xs font-medium text-slate-300"
              >
                Recovery key
              </label>
              <input
                id="recovery-key-input"
                type="text"
                autoFocus
                autoComplete="off"
                value={recoveryInput}
                onChange={(e) => setRecoveryInput(e.target.value)}
                placeholder="DSLM-XXXX-XXXX-XXXX-XXXX"
                disabled={busy || lockoutSec > 0}
                className="h-10 w-full rounded-[12px] border border-white/[0.11] bg-white/[0.035] px-3.5 font-mono text-xs uppercase tracking-[0.1em] text-fg placeholder:text-slate-600 focus:border-alav/60 focus:outline-none focus:ring-2 focus:ring-alav/20"
              />
            </div>

            <div className="grid grid-cols-2 gap-1 rounded-[10px] border border-white/[0.09] bg-white/[0.03] p-1">
              {(["password", "pin"] as AuthMode[]).map((m) => (
                <button
                  key={m}
                  type="button"
                  onClick={() => {
                    setNewMode(m);
                    setNewSecret("");
                    setConfirmSecret("");
                  }}
                  className={`h-8 rounded-[7px] text-xs font-medium transition-colors ${
                    newMode === m
                      ? "bg-white/[0.11] text-fg"
                      : "text-slate-400 hover:text-slate-200"
                  }`}
                >
                  New {m === "pin" ? "PIN" : "Password"}
                </button>
              ))}
            </div>

            <SecretInput
              id="recover-new"
              label={`New ${newMode === "pin" ? "PIN" : "password"}`}
              hint={newMode === "pin" ? "4–12 digits" : "8+ chars"}
              mode={newMode}
              size="md"
              autoComplete="new-password"
              value={newSecret}
              onChange={setNewSecret}
              disabled={busy || lockoutSec > 0}
            />

            <SecretInput
              id="recover-confirm"
              label="Confirm"
              mode={newMode}
              size="md"
              autoComplete="new-password"
              value={confirmSecret}
              onChange={setConfirmSecret}
              disabled={busy || lockoutSec > 0}
              error={
                confirmSecret.length > 0 && newSecret !== confirmSecret
                  ? "Values do not match."
                  : null
              }
            />

            <Button
              type="submit"
              variant="primary"
              size="md"
              loading={busy}
              disabled={
                busy ||
                lockoutSec > 0 ||
                !recoveryInput.trim() ||
                !newSecret ||
                newSecret !== confirmSecret
              }
              className="mt-1 h-11 w-full rounded-[12px]"
            >
              Reset local {newMode === "pin" ? "PIN" : "password"}
            </Button>
          </form>

          <button
            type="button"
            onClick={() => {
              setView("reset-local");
              setError(null);
            }}
            className="mt-5 text-xs text-slate-500 transition-colors hover:text-danger"
          >
            Lost your recovery key too? Reset local security
          </button>
        </div>
      )}

      {view === "reset-local" && (
        <div className="step-enter flex flex-col items-center text-center">
          <div className="mb-4 flex h-12 w-12 items-center justify-center rounded-2xl border border-danger/30 bg-danger/10 text-danger">
            <Icon name="rotate-ccw" size={21} />
          </div>
          <h2 className="text-[24px] font-semibold tracking-[-0.025em] text-fg">
            Reset local security
          </h2>
          <p className="mt-2 max-w-[380px] text-xs leading-relaxed text-slate-400">
            Because DevSLM runs strictly offline with no cloud account, resetting without your
            password or recovery key has strict limits:
          </p>

          <ul className="mt-4 flex w-full flex-col gap-2 rounded-2xl border border-danger/20 bg-danger/[0.06] p-4 text-left text-xs leading-relaxed text-slate-300">
            <li className="flex items-start gap-2">
              <Icon name="alert-triangle" size={13} className="mt-0.5 shrink-0 text-danger" />
              <span>Your current local password/PIN and recovery key will be erased.</span>
            </li>
            <li className="flex items-start gap-2">
              <Icon name="alert-triangle" size={13} className="mt-0.5 shrink-0 text-danger" />
              <span>
                Any encrypted GitHub token saved in DevSLM will be removed to prevent unauthorized
                access.
              </span>
            </li>
            <li className="flex items-start gap-2">
              <Icon name="info" size={13} className="mt-0.5 shrink-0 text-slate-400" />
              <span>You will restart first-launch onboarding to create a new local lock.</span>
            </li>
          </ul>

          <form
            onSubmit={handleLocalReset}
            className="mt-5 flex w-full flex-col gap-3 rounded-2xl border border-white/[0.09] bg-white/[0.025] p-5 text-left backdrop-blur-xl"
          >
            {error && (
              <p className="rounded-xl border border-danger/25 bg-danger/10 px-3 py-2 text-xs text-danger">
                {error}
              </p>
            )}
            <label htmlFor="reset-phrase" className="text-xs font-medium text-slate-300">
              Type <span className="font-mono text-danger">RESET</span> to confirm
            </label>
            <input
              id="reset-phrase"
              type="text"
              autoFocus
              autoComplete="off"
              value={resetPhrase}
              onChange={(e) => setResetPhrase(e.target.value)}
              placeholder="RESET"
              disabled={busy}
              className="h-10 w-full rounded-[12px] border border-white/[0.11] bg-white/[0.035] px-3.5 font-mono text-sm tracking-[0.08em] text-fg placeholder:text-slate-600 focus:border-danger/60 focus:outline-none focus:ring-2 focus:ring-danger/20"
            />
            <Button
              type="submit"
              variant="danger"
              size="md"
              loading={busy}
              disabled={busy || resetPhrase.trim() !== "RESET"}
              className="mt-1 h-11 w-full rounded-[12px]"
            >
              Reset & Restart Onboarding
            </Button>
          </form>

          {hasRecoveryKey && (
            <button
              type="button"
              onClick={() => {
                setView("recover");
                setError(null);
              }}
              className="mt-4 text-xs text-slate-500 transition-colors hover:text-slate-300"
            >
              Use a recovery key instead
            </button>
          )}
        </div>
      )}
    </OnboardingLayout>
  );
}

