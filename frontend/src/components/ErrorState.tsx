import { useEffect, useRef, useState } from "react";
import { Modal } from "./Modal";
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
  const border =
    tone === "danger" ? "border-danger/40 bg-danger/5" : tone === "warn" ? "border-warn/40 bg-warn/5" : "border-neutral-200 bg-neutral-50";
  const dot = tone === "danger" ? "bg-danger" : tone === "warn" ? "bg-warn" : "bg-neutral-400";
  return (
    <div className={`flex items-start justify-between gap-3 rounded-xl border px-3 py-2 ${border}`}>
      <div className="flex items-start gap-2">
        <span className={`mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full ${dot}`} />
        <div>
          <p className="text-sm font-medium text-neutral-800">{title}</p>
          {detail && <p className="mt-0.5 text-xs text-neutral-500">{detail}</p>}
        </div>
      </div>
      {children && <div className="flex shrink-0 items-center gap-2">{children}</div>}
    </div>
  );
}

function Action({ label, onClick }: { label: string; onClick?: () => void }) {
  return (
    <button
      className="rounded-lg border border-neutral-200 bg-white px-2.5 py-1 text-[11px] font-semibold uppercase tracking-[0.12em] text-neutral-700 hover:bg-neutral-100"
      onClick={onClick}
    >
      {label}
    </button>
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
          <span className="text-xs tabular-nums text-neutral-500">
            {remaining > 0 ? `retrying in ${remaining}s` : "retrying…"}
          </span>
          <Action label="Retry now" onClick={onRetry} />
        </Banner>
      );

    case "MODEL_NOT_READY":
      return (
        <Banner tone="info" title="Model is warming up" detail="Loading weights — this can take 30–60s.">
          <span className="h-3.5 w-3.5 animate-spin rounded-full border-2 border-neutral-300 border-t-neutral-700" />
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
          <span className="text-xs tabular-nums text-neutral-500">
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
            <pre className="max-h-[50vh] overflow-auto rounded-lg border border-neutral-200 bg-neutral-50 p-3 text-xs">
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
