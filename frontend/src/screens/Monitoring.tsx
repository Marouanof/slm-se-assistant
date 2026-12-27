import { useState } from "react";
import type { ReactNode } from "react";
import { Card } from "../components/Card";
import { EmptyState } from "../components/EmptyState";
import { Icon } from "../components/Icon";
import { KpiTile } from "../components/KpiTile";
import { Pill } from "../components/Pill";
import { Skeleton, SkeletonAccordionRow, SkeletonKpiTile, SkeletonTable } from "../components/Skeleton";
import { QueryError } from "../components/ErrorState";
import {
  useDatasets,
  useEvaluations,
  useOpsSummary,
  useOptimization,
  usePrompts,
  useRuntimeProfile,
  useTrajectories,
} from "../api/queries";
import { formatPercent } from "../lib/format";
import type { PromptGroup, TrajectoryRow, TrajectoryStep } from "../api/types";

const TH = "py-2 pr-3 text-left text-[10px] font-normal uppercase tracking-[0.16em] text-slate-500 dark:text-slate-400";
const TD = "py-2 pr-3 tabular-nums text-slate-700 dark:text-slate-300";

const num = (value: number | null | undefined, digits = 0): string =>
  value == null ? "—" : value.toLocaleString(undefined, { maximumFractionDigits: digits });

function Row({ children }: { children: ReactNode }) {
  return <tr className="border-t border-slate-100 dark:border-slate-800">{children}</tr>;
}

function SubHead({ children }: { children: ReactNode }) {
  return (
    <h3 className="mb-2 text-[10px] font-semibold uppercase tracking-[0.14em] text-slate-400 dark:text-slate-500">
      {children}
    </h3>
  );
}

function Stat({ label, value, hint }: { label: string; value: ReactNode; hint?: string }) {
  return (
    <div className="rounded-lg border border-slate-200 bg-white px-3.5 py-3 dark:border-slate-800 dark:bg-slate-900">
      <div className="text-[10px] font-medium uppercase tracking-[0.12em] text-slate-400 dark:text-slate-500">{label}</div>
      <div className="mt-1 text-lg font-semibold tabular-nums text-slate-900 dark:text-slate-100">{value}</div>
      {hint && <div className="mt-0.5 text-[11px] text-slate-400 dark:text-slate-500">{hint}</div>}
    </div>
  );
}

function SkeletonStatTile() {
  return (
    <div aria-hidden="true" className="rounded-lg border border-slate-200 bg-white px-3.5 py-3 dark:border-slate-800 dark:bg-slate-900">
      <Skeleton className="h-3 w-20" />
      <Skeleton className="mt-2 h-6 w-16" />
      <Skeleton className="mt-1.5 h-3 w-24" />
    </div>
  );
}

function StatSkeletonGrid({ count = 4 }: { count?: number }) {
  return (
    <div className="grid grid-cols-2 gap-3 sm:grid-cols-4" role="status" aria-label="Loading">
      <span className="sr-only">Loading…</span>
      {Array.from({ length: count }).map((_, i) => (
        <SkeletonStatTile key={i} />
      ))}
    </div>
  );
}

/** The live inference-gateway runtime profile (quantization, context, decoding). */
function RuntimePanel() {
  const { data, isLoading, isError, error, refetch } = useRuntimeProfile();
  if (isLoading) return <StatSkeletonGrid count={8} />;
  if (isError || !data) {
    return <QueryError error={error} onRetry={() => void refetch()} title="Runtime profile unavailable" />;
  }
  if (!data.available) {
    return <EmptyState title="Inference gateway unreachable" hint={data.note} icon="alert-triangle" />;
  }
  const items: Array<[string, ReactNode]> = [
    ["Default model", <span className="font-mono text-xs">{data.defaultModel}</span>],
    ["Quantization", data.quantization],
    ["Context window", `${num(data.numCtx)} tok`],
    ["Max new tokens", `${num(data.maxPredict)} tok`],
    ["Decoding", data.decoding],
    ["Threads", num(data.numThread)],
    ["Single-flight", data.singleFlight ? "on" : "off"],
    ["RAM guard", data.ramGuard ? "on" : "off"],
  ];
  return (
    <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
      {items.map(([label, value]) => (
        <Stat key={label} label={label} value={value} />
      ))}
    </div>
  );
}

function StepList({ steps }: { steps: TrajectoryStep[] }) {
  if (!steps.length) return <p className="text-[11px] text-slate-400 dark:text-slate-500">No steps recorded.</p>;
  return (
    <ol className="flex flex-col gap-1.5">
      {steps.map((s, i) => (
        <li
          key={`${s.node}-${s.tool ?? ""}-${i}`}
          className="flex flex-wrap items-center gap-x-3 gap-y-1 rounded-md border border-slate-100 bg-slate-50 px-2.5 py-1.5 text-[11px] dark:border-slate-800 dark:bg-slate-900/40"
        >
          <span className="font-mono font-semibold text-slate-700 dark:text-slate-200">{s.tool ?? s.node}</span>
          {s.tool && s.node !== "tool" && <Pill label={s.node} tone="slate" />}
          {s.ok === false && <Pill label="failed" tone="danger" />}
          {s.tokens != null && <span className="text-slate-500 dark:text-slate-400">{num(s.tokens)} tok</span>}
          {s.savedTokens ? (
            <span className="text-emerald-600 dark:text-emerald-400">−{num(s.savedTokens)} tok saved</span>
          ) : null}
          {s.latencyMs != null && <span className="text-slate-400 dark:text-slate-500">{num(s.latencyMs)} ms</span>}
          {s.summary && (
            <span className="w-full truncate text-slate-400 dark:text-slate-500" title={s.summary}>
              {s.summary}
            </span>
          )}
        </li>
      ))}
    </ol>
  );
}

function TrajectoryExplorer({ rows }: { rows: TrajectoryRow[] }) {
  const [open, setOpen] = useState<number | null>(rows[0]?.id ?? null);
  if (!rows.length) {
    return <EmptyState title="No agent runs yet" hint="Trajectories appear after a multi-agent workflow run." icon="bot" />;
  }
  return (
    <div className="flex flex-col gap-2">
      {rows.map((t) => {
        const isOpen = open === t.id;
        return (
          <div key={t.id} className="rounded-lg border border-slate-100 dark:border-slate-800">
            <button
              type="button"
              aria-expanded={isOpen}
              onClick={() => setOpen(isOpen ? null : t.id)}
              className="flex w-full items-center gap-2.5 px-3 py-2 text-left"
            >
              <Icon name={isOpen ? "chevron-down" : "chevron-right"} size={14} className="shrink-0 text-slate-400" />
              <span className="font-mono text-xs text-slate-700 dark:text-slate-200">{t.threadId.slice(0, 18)}</span>
              <span className="truncate text-xs text-slate-500 dark:text-slate-400">
                {t.repo || "—"}
                {t.pr ? ` #${t.pr}` : ""}
              </span>
              <span className="ml-auto flex shrink-0 items-center gap-2">
                <Pill
                  label={t.status}
                  tone={t.status === "error" || t.status === "stopped" ? "danger" : t.status === "done" ? "success" : "slate"}
                />
                <span className="text-[11px] text-slate-400 dark:text-slate-500">{num(t.tokens)} tok</span>
              </span>
            </button>
            {isOpen && (
              <div className="border-t border-slate-100 px-3 py-2.5 dark:border-slate-800">
                <StepList steps={t.steps} />
                {t.stoppedReason && (
                  <p className="mt-2 text-[11px] text-amber-700 dark:text-amber-400">stopped: {t.stoppedReason}</p>
                )}
              </div>
            )}
          </div>
        );
      })}
    </div>
  );
}

function PromptRegistry({ prompts }: { prompts: PromptGroup[] }) {
  const [open, setOpen] = useState<string | null>(null);
  if (!prompts.length) {
    return <EmptyState title="No prompts registered" hint="Agent system prompts are registered at startup." icon="file-code" />;
  }
  return (
    <div className="flex flex-col gap-2">
      {prompts.map((p) => {
        const latest = p.latest;
        const isOpen = open === p.name;
        return (
          <div key={p.name} className="rounded-lg border border-slate-100 dark:border-slate-800">
            <button
              type="button"
              aria-expanded={isOpen}
              onClick={() => setOpen(isOpen ? null : p.name)}
              className="flex w-full items-center gap-2.5 px-3 py-2 text-left"
            >
              <Icon name={isOpen ? "chevron-down" : "chevron-right"} size={14} className="shrink-0 text-slate-400" />
              <span className="font-mono text-xs text-slate-700 dark:text-slate-200">{p.name}</span>
              {latest && <Pill label={`v${latest.version}`} tone="success" />}
              {latest?.label && <Pill label={latest.label} tone="slate" />}
              <span className="ml-auto font-mono text-[10px] text-slate-400 dark:text-slate-500">{latest?.hash}</span>
            </button>
            {isOpen && latest && (
              <pre className="max-h-60 overflow-auto border-t border-slate-100 px-3 py-2.5 text-[11px] leading-relaxed text-slate-600 dark:border-slate-800 dark:text-slate-300">
                {latest.content}
              </pre>
            )}
          </div>
        );
      })}
    </div>
  );
}

export default function Monitoring() {
  const summary = useOpsSummary();
  const trajectories = useTrajectories(50);
  const prompts = usePrompts();
  const datasets = useDatasets();
  const evaluations = useEvaluations();
  const optimization = useOptimization();

  if (summary.isLoading) {
    return (
      <div className="flex flex-col gap-6" role="status" aria-label="Loading">
        <span className="sr-only">Loading monitoring…</span>
        <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
          {Array.from({ length: 4 }).map((_, i) => (
            <SkeletonKpiTile key={i} />
          ))}
        </div>
        <Card title="Inference runtime" subtitle="Live gateway profile: quantization, context window, decoding" icon="cpu">
          <StatSkeletonGrid count={8} />
        </Card>
        <div className="grid gap-6 lg:grid-cols-2">
          <Card title="Model versions" icon="layers">
            <SkeletonTable rows={4} colWidths="2fr 0.8fr 0.8fr 0.8fr 0.8fr 0.8fr 0.8fr" />
          </Card>
          <Card title="Token optimization" icon="zap">
            <StatSkeletonGrid />
          </Card>
        </div>
        <Card title="Agent trajectories" icon="bot">
          <div className="flex flex-col gap-2">
            {Array.from({ length: 4 }).map((_, i) => (
              <SkeletonAccordionRow key={i} />
            ))}
          </div>
        </Card>
      </div>
    );
  }

  if (summary.isError || !summary.data) {
    return (
      <Card title="Monitoring" icon="monitor">
        <QueryError error={summary.error} onRetry={() => void summary.refetch()} title="LLMOps metrics unavailable" />
      </Card>
    );
  }

  const s = summary.data;
  const opt = optimization.data;

  return (
    <div className="flex flex-col gap-6">
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <KpiTile label="Requests / 24h" value={num(s.requestsPerDay)} icon="chart" hint="inference calls traced" />
        <KpiTile label="Tokens / 24h" value={num(s.tokens)} icon="cpu" hint={`${num(s.inputTokens)} in · ${num(s.outputTokens)} out`} />
        <KpiTile label="Cost / 24h" value={`$${s.costUsd.toFixed(4)}`} icon="zap" accent="warn" hint="from traces" />
        <KpiTile
          label="Latency p95"
          value={`${num(s.p95LatencyMs)} ms`}
          icon="gauge"
          hint={`p50 ${num(s.p50LatencyMs)} ms · TTFT ${num(s.ttftP50Ms)} ms`}
        />
      </div>

      <Card title="Inference runtime" subtitle="Live gateway profile: quantization, context window, decoding" icon="cpu">
        <RuntimePanel />
      </Card>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card title="Model versions" subtitle="Inference traffic per served model (last 24h)" icon="layers">
          {s.models.length === 0 ? (
            <EmptyState title="No inference traffic yet" hint="Model rows appear once agents call the gateway." icon="cpu" />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead>
                  <tr>
                    <th className={TH}>model</th>
                    <th className={TH}>req</th>
                    <th className={TH}>in tok</th>
                    <th className={TH}>out tok</th>
                    <th className={TH}>p50</th>
                    <th className={TH}>p95</th>
                    <th className={TH}>cost</th>
                  </tr>
                </thead>
                <tbody>
                  {s.models.map((m) => (
                    <Row key={m.model}>
                      <td className={`${TD} font-mono text-xs`}>{m.model}</td>
                      <td className={TD}>{num(m.requests)}</td>
                      <td className={TD}>{num(m.inputTokens)}</td>
                      <td className={TD}>{num(m.outputTokens)}</td>
                      <td className={TD}>{num(m.p50LatencyMs)} ms</td>
                      <td className={TD}>{num(m.p95LatencyMs)} ms</td>
                      <td className={TD}>${m.costUsd.toFixed(4)}</td>
                    </Row>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>

        <Card title="Token optimization" subtitle="Measured context compression across workflow steps" icon="zap">
          {optimization.isPending ? (
            <StatSkeletonGrid />
          ) : optimization.isError ? (
            <QueryError error={optimization.error} onRetry={() => void optimization.refetch()} title="Couldn't load optimization stats" />
          ) : !opt || opt.trajectories === 0 ? (
            <EmptyState title="No workflow runs yet" hint="Context-compression savings are measured per agent run." icon="zap" />
          ) : (
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
              <Stat label="Tokens saved" value={num(opt.tokensSaved)} hint="from real runs" />
              <Stat label="Reduction" value={formatPercent(opt.reductionPct, 1)} hint="saved / original" />
              <Stat label="Compressed steps" value={num(opt.compressedSteps)} />
              <Stat label="Runs" value={num(opt.trajectories)} />
            </div>
          )}
        </Card>
      </div>

      <Card title="Agent trajectories" subtitle="Ordered node/tool steps, tokens and context savings per run" icon="bot">
        {trajectories.isPending ? (
          <div className="flex flex-col gap-2" role="status" aria-label="Loading">
            <span className="sr-only">Loading trajectories…</span>
            {Array.from({ length: 4 }).map((_, i) => (
              <SkeletonAccordionRow key={i} />
            ))}
          </div>
        ) : trajectories.isError ? (
          <QueryError error={trajectories.error} onRetry={() => void trajectories.refetch()} title="Couldn't load trajectories" />
        ) : (
          <TrajectoryExplorer rows={trajectories.data?.trajectories ?? []} />
        )}
      </Card>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card title="Prompt registry" subtitle="Immutable, content-hashed prompt versions" icon="file-code">
          {prompts.isPending ? (
            <div className="flex flex-col gap-2" role="status" aria-label="Loading">
              <span className="sr-only">Loading prompts…</span>
              {Array.from({ length: 4 }).map((_, i) => (
                <SkeletonAccordionRow key={i} />
              ))}
            </div>
          ) : prompts.isError ? (
            <QueryError error={prompts.error} onRetry={() => void prompts.refetch()} title="Couldn't load prompts" />
          ) : (
            <PromptRegistry prompts={prompts.data?.prompts ?? []} />
          )}
        </Card>

        <Card title="Dataset registry" subtitle="Versioned evaluation corpora" icon="layers">
          {datasets.isPending ? (
            <div className="flex flex-col gap-2.5" role="status" aria-label="Loading">
              <span className="sr-only">Loading datasets…</span>
              {Array.from({ length: 3 }).map((_, i) => (
                <div key={i} className="rounded-lg border border-slate-100 px-3 py-2.5 dark:border-slate-800">
                  <div aria-hidden="true" className="flex items-center gap-2">
                    <Skeleton className="h-3.5 w-32" />
                    <Skeleton className="h-5 w-14 rounded-full" />
                    <Skeleton className="ml-auto h-3.5 w-16" />
                  </div>
                  <Skeleton className="mt-2 h-3.5 w-2/3" />
                </div>
              ))}
            </div>
          ) : datasets.isError ? (
            <QueryError error={datasets.error} onRetry={() => void datasets.refetch()} title="Couldn't load datasets" />
          ) : (datasets.data?.datasets ?? []).length === 0 ? (
            <EmptyState title="No datasets registered" hint="Datasets are registered at startup." icon="layers" />
          ) : (
            <div className="flex flex-col gap-2.5">
              {(datasets.data?.datasets ?? []).map((d) => (
                <div key={d.name} className="rounded-lg border border-slate-100 px-3 py-2.5 dark:border-slate-800">
                  <div className="flex items-center gap-2">
                    <span className="font-mono text-xs font-semibold text-slate-700 dark:text-slate-200">{d.name}</span>
                    <Pill label={d.split} tone="slate" />
                    <span className="ml-auto text-[11px] text-slate-400 dark:text-slate-500">
                      {d.rows ? `${d.rows} rows` : "rows n/a"}
                    </span>
                  </div>
                  {d.tasks.length > 0 && (
                    <div className="mt-1.5 flex flex-wrap gap-1">
                      {d.tasks.map((t) => (
                        <span
                          key={t}
                          className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[10px] text-slate-500 dark:bg-slate-800 dark:text-slate-400"
                        >
                          {t}
                        </span>
                      ))}
                    </div>
                  )}
                  {d.description && <p className="mt-1.5 text-[11px] text-slate-400 dark:text-slate-500">{d.description}</p>}
                </div>
              ))}
            </div>
          )}
        </Card>
      </div>

      <Card title="Evaluation registry" subtitle="Runs indexed by dataset with per-model pass@1" icon="chart">
        {evaluations.isPending ? (
          <SkeletonTable rows={4} colWidths="2fr 1.6fr 0.8fr 1.4fr" />
        ) : evaluations.isError ? (
          <QueryError error={evaluations.error} onRetry={() => void evaluations.refetch()} title="Couldn't load evaluations" />
        ) : (evaluations.data?.datasets ?? []).length === 0 ? (
          <EmptyState title="No evaluation runs" hint="Run an evaluation to populate the registry." icon="chart" />
        ) : (
          <div className="flex flex-col gap-4">
            {(evaluations.data?.datasets ?? []).map((entry) => (
              <div key={entry.dataset ?? "unlabelled"}>
                <SubHead>{entry.dataset || "unlabelled"}</SubHead>
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-sm">
                    <thead>
                      <tr>
                        <th className={TH}>model</th>
                        <th className={TH}>tasks</th>
                        <th className={TH}>pass@1</th>
                        <th className={TH}>created</th>
                      </tr>
                    </thead>
                    <tbody>
                      {entry.runs.map((r) => (
                        <Row key={r.id}>
                          <td className={`${TD} font-mono text-xs`}>{r.model}</td>
                          <td className={`${TD} text-xs`}>{r.tasks.length ? r.tasks.join(", ") : "—"}</td>
                          <td className={TD}>{r.passAt1 == null ? "—" : formatPercent(r.passAt1, 1)}</td>
                          <td className={`${TD} text-xs text-slate-400 dark:text-slate-500`}>
                            {new Date(r.createdAt).toLocaleString()}
                          </td>
                        </Row>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            ))}
          </div>
        )}
      </Card>
    </div>
  );
}
