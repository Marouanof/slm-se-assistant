import { useEffect, useRef, useState } from "react";
import { Modal } from "./Modal";
import { Icon } from "./Icon";
import { Button } from "./Button";
import type { IconName } from "./Icon";
import { ApiError } from "../api/client";

/**
 * A code-specific error surface for the 6 inference-contract error codes
 * (docs/contract.md). Each code renders its own distinct UI state — there is no
 * generic toast fallback.
 */

interface Props {
  error: ApiError;
  onRetry?: () => void;
  onNewThread?: () => void;
  /** Raw sandbox output, shown inside the SANDBOX_FAILED log modal. */
  log?: string;
}

function useCountdown(seconds: number, onZero?: () => void) {
  const [remaining, setRemaining] = useState(seconds);
  const zeroRef = useRef(onZero);
  zeroRef.current = onZero;
  useEffect(() => {
    if (seconds <= 0) {
      setRemaining(0);
      return;
    }
    setRemaining(seconds);
    const id = setInterval(() => {
      setRemaining((r) => {
        if (r <= 1) {
          clearInterval(id);
          zeroRef.current?.();
          return 0;
        }
        return r - 1;
      });
    }, 1000);
    return () => clearInterval(id);
  }, [seconds]);
  return remaining;
}

const TONES: Record<"warn" | "danger" | "info", { border: string; icon: IconName; iconCls: string }> = {
  danger: { border: "border-red-200 bg-red-50/70 dark:border-red-500/30 dark:bg-red-500/10", icon: "alert-octagon", iconCls: "text-danger" },
  warn: { border: "border-amber-200 bg-amber-50/70 dark:border-amber-500/30 dark:bg-amber-500/10", icon: "alert-triangle", iconCls: "text-warn" },
  info: { border: "border-slate-200 bg-slate-50 dark:border-slate-800 dark:bg-slate-950", icon: "info", iconCls: "text-slate-500 dark:text-slate-300" },
};

function Banner({
  tone,
  title,
  detail,
  children,
}: {
  tone: "warn" | "danger" | "info";
  title: string;
  detail?: string;
  children?: React.ReactNode;
}) {
  const t = TONES[tone];
  return (
    <div className={`flex items-start justify-between gap-3 rounded-xl border px-3.5 py-3 ${t.border}`}>
      <div className="flex items-start gap-2.5">
        <Icon name={t.icon} size={16} className={`mt-px shrink-0 ${t.iconCls}`} />
        <div>
          <p className="text-sm font-semibold text-slate-800 dark:text-slate-200">{title}</p>
          {detail && <p className="mt-0.5 text-xs text-slate-500 dark:text-slate-400">{detail}</p>}
        </div>
      </div>
      {children && <div className="flex shrink-0 items-center gap-2">{children}</div>}
    </div>
  );
}

function Action({ label, onClick }: { label: string; onClick?: () => void }) {
  return (
    <Button variant="secondary" size="sm" uppercase onClick={onClick}>
      {label}
    </Button>
  );
}

/**
 * Generic query-failure surface for screens whose fetches aren't model calls:
 * pairs with skeleton gates so a failed load never looks like perpetual loading.
 */
export function QueryError({ error, onRetry, title = "Couldn't load this section" }: { error: unknown; onRetry?: () => void; title?: string }) {
  const message =
    error instanceof ApiError ? error.message : error instanceof Error ? error.message : "Please try again.";
  return (
    <Banner tone="danger" title={title} detail={message}>
      {onRetry && <Action label="Retry" onClick={onRetry} />}
    </Banner>
  );
}

export function ErrorState({ error, onRetry, onNewThread, log }: Props) {
  const countdown = error.code === "MODEL_OVERLOADED" || error.code === "RATE_LIMITED";
  const seconds = Math.max(0, Math.ceil((error.retryAfterMs ?? 0) / 1000));
  const remaining = useCountdown(countdown ? seconds : 0, onRetry);
  const [logOpen, setLogOpen] = useState(false);

  switch (error.code) {
    case "MODEL_OVERLOADED":
      return (
        <Banner tone="warn" title="Model overloaded" detail={error.message}>
          <span className="text-xs tabular-nums text-slate-500 dark:text-slate-400">
            {remaining > 0 ? `retrying in ${remaining}s` : "retrying…"}
          </span>
          <Action label="Retry now" onClick={onRetry} />
        </Banner>
      );

    case "MODEL_NOT_READY":
      return (
        <Banner tone="info" title="Model is warming up" detail="Loading weights — this can take 30–60s.">
          <span className="h-3.5 w-3.5 animate-spin rounded-full border-2 border-slate-300 border-t-slate-900 dark:border-slate-700 dark:border-t-slate-100" />
          <Action label="Retry" onClick={onRetry} />
        </Banner>
      );

    case "CONTEXT_EXCEEDED":
      return (
        <Banner tone="danger" title="Context limit exceeded" detail={error.message}>
          <Action label="Start new thread" onClick={onNewThread} />
        </Banner>
      );

    case "RATE_LIMITED":
      return (
        <Banner tone="warn" title="Rate limited" detail="Too many requests to the inference server.">
          <span className="text-xs tabular-nums text-slate-500 dark:text-slate-400">
            {remaining > 0 ? `retry after ${remaining}s` : "ready"}
          </span>
          <Action label="Retry now" onClick={onRetry} />
        </Banner>
      );

    case "SANDBOX_FAILED":
      return (
        <>
          <Banner tone="danger" title="Sandbox failed" detail={error.message}>
            <Action label="View sandbox log" onClick={() => setLogOpen(true)} />
          </Banner>
          <Modal open={logOpen} title="Sandbox log" onClose={() => setLogOpen(false)} wide>
            <pre className="max-h-[50vh] overflow-auto rounded-xl border border-slate-200 bg-slate-50 p-3.5 text-xs leading-relaxed dark:border-slate-800 dark:bg-slate-950">
              {log || error.message || "no sandbox output captured"}
            </pre>
          </Modal>
        </>
      );

    default:
      return (
        <Banner tone="danger" title="Something went wrong" detail={error.message || error.code}>
          <Action label="Retry" onClick={onRetry} />
        </Banner>
      );
  }
}
