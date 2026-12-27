import type { ReactNode } from "react";

/**
 * Loading placeholders. `Skeleton` is a single shimmering block; the composed
 * primitives (`SkeletonKpiTile`, `SkeletonTable`, …) mirror real card/table/
 * chat anatomy so content doesn't shift when data lands. Every composite is
 * announced once via `role="status"`; the blocks themselves are aria-hidden.
 * Gate these on initial load only (`data === undefined` / `isPending`) — never
 * on `isFetching`, or polling refetches will flash skeletons over live data.
 */

function Status({ children }: { children: ReactNode }) {
  return (
    <div role="status" aria-label="Loading">
      <span className="sr-only">Loading…</span>
      {children}
    </div>
  );
}

export function Skeleton({ className = "" }: { className?: string }) {
  return (
    <div
      aria-hidden="true"
      className={`skeleton-shimmer rounded-lg bg-slate-100 dark:bg-slate-800 ${className}`}
    />
  );
}

export function SkeletonRows({ rows = 4, className = "h-8" }: { rows?: number; className?: string }) {
  return (
    <Status>
      <div className="flex flex-col gap-2">
        {Array.from({ length: rows }).map((_, i) => (
          <Skeleton key={i} className={className} />
        ))}
      </div>
    </Status>
  );
}

const TEXT_WIDTHS = ["w-full", "w-11/12", "w-4/5", "w-3/5", "w-2/3", "w-1/2"];

export function SkeletonText({ lines = 2, className = "h-3.5" }: { lines?: number; className?: string }) {
  return (
    <div aria-hidden="true" className="flex flex-col gap-2">
      {Array.from({ length: lines }).map((_, i) => (
        <Skeleton key={i} className={`${className} ${TEXT_WIDTHS[i % TEXT_WIDTHS.length]}`} />
      ))}
    </div>
  );
}

export function SkeletonCircle({ className = "h-8 w-8" }: { className?: string }) {
  return <Skeleton className={`rounded-full ${className}`} />;
}

/** Mirrors `KpiTile` (components/KpiTile.tsx): label+icon row, big value, hint. */
export function SkeletonKpiTile({ className = "" }: { className?: string }) {
  return (
    <div
      aria-hidden="true"
      className={`flex h-full flex-col rounded-[10px] border border-slate-200 bg-white px-5 py-[18px] dark:border-slate-800 dark:bg-slate-900 ${className}`}
    >
      <div className="flex items-start justify-between gap-2">
        <Skeleton className="h-3.5 w-24" />
        <Skeleton className="h-7 w-7 shrink-0 rounded-md" />
      </div>
      <Skeleton className="mt-3.5 h-7 w-20" />
      <Skeleton className="mt-2 h-3 w-28" />
    </div>
  );
}

/** Just the value slot, for tiles whose label/icon chrome is already on screen. */
export function SkeletonValue({ className = "h-5 w-16" }: { className?: string }) {
  return <Skeleton className={className} />;
}

export function SkeletonChart({ className = "h-48" }: { className?: string }) {
  return (
    <Status>
      <Skeleton className={`w-full ${className}`} />
    </Status>
  );
}

export function SkeletonField({ className = "h-9 w-52" }: { className?: string }) {
  return <Skeleton className={className} />;
}

export function SkeletonChip({ className = "h-6 w-20" }: { className?: string }) {
  return <Skeleton className={`rounded-full ${className}`} />;
}

/** Header row + `rows` body rows in a CSS grid matching `colWidths`. */
export function SkeletonTable({
  rows = 4,
  colWidths = "1fr 1fr 1fr",
  className = "",
}: {
  rows?: number;
  colWidths?: string;
  className?: string;
}) {
  const cols = colWidths.split(" ").length;
  return (
    <Status>
      <div aria-hidden="true" className={className}>
        <div className="grid gap-3 border-b border-slate-200 pb-2 dark:border-slate-800" style={{ gridTemplateColumns: colWidths }}>
          {Array.from({ length: cols }).map((_, i) => (
            <Skeleton key={i} className="h-3.5 w-16" />
          ))}
        </div>
        <div className="flex flex-col divide-y divide-slate-100 dark:divide-slate-800">
          {Array.from({ length: rows }).map((_, r) => (
            <div key={r} className="grid items-center gap-3 py-3" style={{ gridTemplateColumns: colWidths }}>
              {Array.from({ length: cols }).map((_, c) => (
                <Skeleton key={c} className={`h-4 ${TEXT_WIDTHS[(r + c) % TEXT_WIDTHS.length]}`} />
              ))}
            </div>
          ))}
        </div>
      </div>
    </Status>
  );
}

/** Icon + two-line text (+ optional right pill) — PR rows, findings, adapters. */
export function SkeletonListRow({ pill = true, icon = true }: { pill?: boolean; icon?: boolean }) {
  return (
    <div aria-hidden="true" className="flex items-center gap-3 py-2.5">
      {icon && <Skeleton className="h-8 w-8 shrink-0 rounded-md" />}
      <div className="flex min-w-0 flex-1 flex-col gap-1.5">
        <Skeleton className="h-3.5 w-3/5" />
        <Skeleton className="h-3 w-2/5" />
      </div>
      {pill && <Skeleton className="h-5 w-14 shrink-0 rounded-full" />}
    </div>
  );
}

/** Label left + toggle pill right — safeguards / automation rows. */
export function SkeletonToggleRow() {
  return (
    <div aria-hidden="true" className="flex items-center justify-between gap-3 py-2">
      <div className="flex flex-col gap-1.5">
        <Skeleton className="h-3.5 w-36" />
        <Skeleton className="h-3 w-52" />
      </div>
      <Skeleton className="h-5 w-9 shrink-0 rounded-full" />
    </div>
  );
}

/** Chevron + mono id + meta + pill — accordion list rows (trajectories, prompts). */
export function SkeletonAccordionRow() {
  return (
    <div aria-hidden="true" className="flex items-center gap-3 rounded-lg border border-slate-200 px-3.5 py-3 dark:border-slate-800">
      <Skeleton className="h-4 w-4 shrink-0 rounded" />
      <Skeleton className="h-3.5 w-28" />
      <Skeleton className="h-3.5 w-40" />
      <div className="ml-auto flex items-center gap-2">
        <Skeleton className="h-5 w-16 rounded-full" />
        <Skeleton className="h-3.5 w-12" />
      </div>
    </div>
  );
}

/** Chat bubble mirroring the user (right) / agent (left) message anatomy. */
export function SkeletonChatBubble({ side = "left" }: { side?: "left" | "right" }) {
  return (
    <div aria-hidden="true" className={`flex ${side === "right" ? "justify-end" : "justify-start"}`}>
      <div className={`flex flex-col gap-2 rounded-2xl border px-4 py-3 ${side === "right" ? "w-full max-w-[80%] border-transparent" : "w-full max-w-[85%] border-slate-200 dark:border-slate-800"}`}>
        <Skeleton className="h-3.5 w-4/5" />
        <Skeleton className="h-3.5 w-3/5" />
        <Skeleton className="h-3.5 w-2/5" />
      </div>
    </div>
  );
}

/** Indented rows for the file tree (depths cycle 0/1/2). */
export function SkeletonTreeRows({ rows = 8 }: { rows?: number }) {
  return (
    <Status>
      <div aria-hidden="true" className="flex flex-col gap-1.5">
        {Array.from({ length: rows }).map((_, i) => (
          <div key={i} className="flex items-center gap-2" style={{ paddingLeft: `${(i % 3) * 16}px` }}>
            <Skeleton className="h-4 w-4 shrink-0 rounded" />
            <Skeleton className={`h-3.5 ${TEXT_WIDTHS[i % TEXT_WIDTHS.length]}`} />
          </div>
        ))}
      </div>
    </Status>
  );
}

/** Editor-shaped line blocks for the Monaco/diff panes. */
export function SkeletonCodeLines({ lines = 12, className = "" }: { lines?: number; className?: string }) {
  return (
    <Status>
      <div aria-hidden="true" className={`flex flex-col gap-2.5 p-4 ${className}`}>
        {Array.from({ length: lines }).map((_, i) => (
          <Skeleton
            key={i}
            className={`h-3.5 ${TEXT_WIDTHS[i % TEXT_WIDTHS.length]}`}
          />
        ))}
      </div>
    </Status>
  );
}

/** Full app-shell placeholder shown while the session (`/api/auth/me`) validates. */
export function ShellSkeleton() {
  return (
    <Status>
      <div aria-hidden="true" className="flex h-screen w-full overflow-hidden bg-slate-100 dark:bg-slate-950">
        <aside className="flex w-[244px] shrink-0 flex-col border-r border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900">
          <div className="flex h-[60px] items-center gap-2.5 border-b border-slate-200 px-4 dark:border-slate-800">
            <Skeleton className="h-[30px] w-[30px] rounded-md" />
            <Skeleton className="h-4 w-20" />
          </div>
          <div className="flex flex-col gap-1.5 px-2.5 py-3.5">
            {Array.from({ length: 8 }).map((_, i) => (
              <Skeleton key={i} className="h-[34px] w-full rounded-lg" />
            ))}
          </div>
        </aside>
        <div className="flex min-w-0 flex-1 flex-col">
          <div className="flex h-[60px] items-center justify-between border-b border-slate-200 px-7 dark:border-slate-800">
            <Skeleton className="h-4 w-32" />
            <Skeleton className="h-9 w-52 rounded-md" />
          </div>
          <div className="flex flex-col gap-5 p-7">
            <div className="grid grid-cols-4 gap-5">
              {Array.from({ length: 4 }).map((_, i) => (
                <SkeletonKpiTile key={i} />
              ))}
            </div>
            <Skeleton className="h-64 w-full rounded-[10px]" />
            <Skeleton className="h-40 w-full rounded-[10px]" />
          </div>
        </div>
      </div>
    </Status>
  );
}
