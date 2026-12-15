import { useEffect, useMemo, useState } from "react";
import type { ReactNode } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { Button } from "../components/Button";
import { Card } from "../components/Card";
import { EmptyState } from "../components/EmptyState";
import { Modal } from "../components/Modal";
import { Select } from "../components/Select";
import { SkeletonRows } from "../components/Skeleton";
import { useToast } from "../components/Toast";
import { useBenchmark, useBenchmarkDatasets, useEvalRuns, useModels } from "../api/queries";
import { API_BASE, apiPost, errorMessage } from "../api/client";
import { formatPercent, relativeTime } from "../lib/format";
import type {
  AblationArm,
  AblationEntry,
  AblationKind,
  AblationRunResponse,
  BenchmarkLiveRun,
  ModelInfo,
} from "../api/types";

const TASKS = [
  "code_generation",
  "code_refactoring",
  "unit_test_generation",
  "bug_detection",
  "code_completion",
  "code_explanation",
] as const;

const PRIMARY_KEYS: Record<string, string[]> = {
  code_generation: ["passAt1", "compileSuccess"],
  code_refactoring: ["passAt1", "compileSuccess"],
  unit_test_generation: ["validSuiteRate", "validAndKillAllRate", "syntaxOkRate"],
  bug_detection: ["f1", "accuracy"],
  code_completion: ["exactMatch", "editSimilarity"],
  code_explanation: ["rougeL"],
};

const PERCENT = new Set([
  "passAt1", "compileSuccess", "changedRate", "precision", "recall", "f1", "accuracy",
  "parseRate", "exactMatch", "validSuiteRate", "validAndKillAllRate", "mutationKillRate",
  "syntaxOkRate", "headingsOkRate",
]);

function fmt(key: string, value: number | null | undefined): string {
  if (value == null) return "—";
  return PERCENT.has(key) ? formatPercent(value, 1) : value.toFixed(2);
}

// Run-level metrics added by the full-metric-set update (brief §4).
const RUN_METRICS: { key: string; label: string }[] = [
  { key: "passAtK", label: "pass@k" },
  { key: "passAtKK", label: "k" },
  { key: "hallucinationRate", label: "hallucination" },
  { key: "parseFailureRate", label: "parse-fail" },
  { key: "costUsd", label: "cost" },
  { key: "energyJ", label: "energy" },
  { key: "energySource", label: "energy src" },
  { key: "rssPeakMb", label: "peak RSS" },
];

function runMetricValue(key: string, value: unknown): string {
  if (typeof value !== "number") return String(value);
  if (key === "passAtK" || key === "hallucinationRate" || key === "parseFailureRate") {
    return formatPercent(value, 1);
  }
  if (key === "costUsd") return `$${value.toFixed(4)}`;
  if (key === "energyJ") return `${value.toFixed(2)} J`;
  if (key === "rssPeakMb") return `${value.toFixed(0)} MB`;
  return String(value);
}

/** First preferred metric present in `quality`. */
function primaryKey(task: string, quality: Record<string, number | null>): string | null {
  for (const key of PRIMARY_KEYS[task] ?? []) {
    if (quality[key] != null) return key;
  }
  return null;
}

interface Column {
  id: string;
  label: string;
  sub: string;
  tasks: Map<string, { quality: Record<string, number | null>; n: number }>;
}

export default function Evaluation() {
  const toast = useToast();
  const queryClient = useQueryClient();
  const { data: runsData, isLoading } = useEvalRuns();
  const { data: benchmark } = useBenchmark();
  const { data: datasets } = useBenchmarkDatasets();
  const { data: modelsData } = useModels();

  const [limit, setLimit] = useState("5");
  const [selectedTasks, setSelectedTasks] = useState<string[]>([...TASKS]);
  const [running, setRunning] = useState(false);
  const [detail, setDetail] = useState<BenchmarkLiveRun | null>(null);

  const liveRuns = useMemo(
    () =>
      (runsData?.runs ?? []).filter((r) =>
        (r.dataset ?? "").startsWith("benchmark"),
      ) as unknown as BenchmarkLiveRun[],
    [runsData],
  );

  const columns = useMemo<Column[]>(() => {
    const cols: Column[] = (benchmark?.models ?? []).map((m) => ({
      id: m.id,
      label: m.label,
      sub: "offline",
      tasks: new Map(m.tasks.map((t) => [t.task, { quality: t.quality, n: t.n }])),
    }));
    const latestByModel = new Map<string, BenchmarkLiveRun>();
    for (const run of liveRuns) {
      if (!latestByModel.has(run.model)) latestByModel.set(run.model, run);
    }
    for (const run of latestByModel.values()) {
      cols.push({
        id: `live:${run.id}`,
        label: run.model,
        sub: `live · ${run.id}`,
        tasks: new Map(
          Object.entries(run.metrics.tasks ?? {}).map(([task, agg]) => [
            task,
            { quality: agg.quality, n: agg.n },
          ]),
        ),
      });
    }
    return cols;
  }, [benchmark, liveRuns]);

  // The most recent persisted ablation run (dataset="ablation") — its
  // `ablations` column holds the arm-by-arm comparison, so it shows without a re-run.
  const latestAblation = useMemo<AblationRunResponse | null>(() => {
    const run = (runsData?.runs ?? []).find((r) => r.dataset === "ablation");
    if (!run) return null;
    const bundle = run.ablations as unknown as { ablations?: Record<string, AblationEntry> };
    return bundle?.ablations ? { run, ablations: bundle.ablations } : null;
  }, [runsData]);

  const toggleTask = (task: string) =>
    setSelectedTasks((prev) =>
      TASKS.filter((t) => (prev.includes(t) ? t !== task : t === task)),
    );

  async function runBenchmark() {
    setRunning(true);
    try {
      // No model selection: the backend benchmarks every currently served model.
      const res = await apiPost<{ runs: { run: BenchmarkLiveRun }[] }>("/api/evaluation/benchmark/run", {
        tasks: selectedTasks,
        limitPerTask: Number(limit),
      });
      const items = res.runs.reduce((sum, r) => sum + (r.run.metrics.totalItems ?? 0), 0);
      toast(
        `Benchmark complete · ${res.runs.length} model${res.runs.length === 1 ? "" : "s"} · ${items} items`,
        "success",
      );
      void queryClient.invalidateQueries({ queryKey: ["eval-runs"] });
    } catch (err) {
      toast(errorMessage(err), "error");
    } finally {
      setRunning(false);
    }
  }

  async function exportReport() {
    try {
      const res = await fetch(`${API_BASE}/api/evaluation/export`, { method: "POST" });
      if (!res.ok) throw new Error(`export failed (${res.status})`);
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "devslm-evaluation-report.md";
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      toast(errorMessage(err), "error");
    }
  }

  if (isLoading || !runsData) {
    return (
      <div className="flex flex-col gap-5">
        <SkeletonRows rows={3} />
        <SkeletonRows rows={5} />
      </div>
    );
  }

  const datasetsReady = datasets?.available ?? false;

  return (
    <div className="flex flex-col gap-5">
      {/* Run */}
      <Card
        title="Benchmark"
        subtitle={
          datasetsReady
            ? `${datasets?.totalTestRows ?? 670} tasks · 6 datasets`
            : "benchmark datasets not configured on the server"
        }
        icon="play"
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <Select className="w-28" value={limit} onChange={(e) => setLimit(e.target.value)}>
              {[1, 5, 10, 25, 50].map((n) => (
                <option key={n} value={n}>
                  {n}/task
                </option>
              ))}
            </Select>
            <Button
              size="sm"
              variant="primary"
              uppercase
              icon="play"
              disabled={running || !datasetsReady || !selectedTasks.length}
              loading={running}
              onClick={runBenchmark}
            >
              {running ? "Running…" : "Run all models"}
            </Button>
          </div>
        }
      >
        <div className="flex flex-wrap gap-1.5">
          {TASKS.map((task) => {
            const active = selectedTasks.includes(task);
            return (
              <button
                key={task}
                aria-pressed={active}
                onClick={() => toggleTask(task)}
                className={`rounded-lg px-2.5 py-1 font-mono text-[11px] font-semibold ${
                  active
                    ? "bg-slate-900 text-white dark:bg-slate-100 dark:text-slate-900"
                    : "bg-slate-100 text-slate-600 hover:bg-slate-200 dark:bg-slate-800 dark:text-slate-300 dark:hover:bg-slate-700"
                }`}
              >
                {task}
              </button>
            );
          })}
        </div>
        <p className="mt-3 text-[11px] text-slate-400 dark:text-slate-500">
          Runs every served model
          {modelsData?.models?.length
            ? `: ${modelsData.models.map((m) => m.id).join(", ")}`
            : ""}
          , scored against the private references. Sequential — keep the limit small.
        </p>
      </Card>

      {/* Ablations */}
      <AblationPanel models={modelsData?.models ?? []} latest={latestAblation} />

      {/* Comparison */}
      <Card
        title="Comparison"
        subtitle="Primary score per task"
        icon="chart"
        actions={
          <Button size="xs" variant="secondary" uppercase icon="arrow-up-right" onClick={exportReport}>
            Export
          </Button>
        }
      >
        {!columns.length ? (
          <EmptyState title="No models to compare" hint="No offline results packaged and no live runs yet." icon="chart" />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="text-[10px] uppercase tracking-[0.16em] text-slate-500 dark:text-slate-400">
                  <th className="py-2 pr-2">Task</th>
                  {columns.map((c) => (
                    <th key={c.id} className="py-2 pr-2">
                      <span className="text-xs font-semibold normal-case tracking-normal text-slate-700 dark:text-slate-200">
                        {c.label}
                      </span>{" "}
                      <span className="font-normal normal-case tracking-normal text-slate-400">{c.sub}</span>
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {TASKS.map((task) => {
                  // Row metric: first preference present in any column.
                  let rowKey: string | null = null;
                  for (const key of PRIMARY_KEYS[task] ?? []) {
                    if (columns.some((c) => c.tasks.get(task)?.quality?.[key] != null)) {
                      rowKey = key;
                      break;
                    }
                  }
                  let best: number | null = null;
                  if (rowKey) {
                    for (const c of columns) {
                      const v = c.tasks.get(task)?.quality?.[rowKey];
                      if (v != null && (best == null || v > best)) best = v;
                    }
                  }
                  return (
                    <tr key={task} className="border-t border-slate-100 dark:border-slate-800">
                      <td className="py-2 pr-2">
                        <span className="font-mono text-xs text-slate-700 dark:text-slate-200">{task}</span>
                        {rowKey && (
                          <span className="ml-2 text-[10px] uppercase tracking-wide text-slate-400">
                            {rowKey}
                          </span>
                        )}
                      </td>
                      {columns.map((c) => {
                        const entry = c.tasks.get(task);
                        const key = entry ? primaryKey(task, entry.quality) : null;
                        if (!entry || !key) {
                          return (
                            <td key={c.id} className="py-2 pr-2 text-slate-300 dark:text-slate-600">
                              —
                            </td>
                          );
                        }
                        const isBest = key === rowKey && best != null && entry.quality[key] === best;
                        return (
                          <td
                            key={c.id}
                            className={`py-2 pr-2 tabular-nums ${
                              isBest ? "font-bold text-emerald-600 dark:text-emerald-400" : ""
                            }`}
                            title={`n=${entry.n}`}
                          >
                            {fmt(key, entry.quality[key])}
                            <span className="ml-1 text-[10px] text-slate-400">n={entry.n}</span>
                          </td>
                        );
                      })}
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
        <p className="mt-3 text-[11px] text-slate-400 dark:text-slate-500">
          Offline columns are the Kaggle study (each Qwen model ran 3 of 6 tasks); live columns
          are your latest run per model. Bold = best on that row.
        </p>
      </Card>

      {/* Live runs */}
      <Card title="Live runs" subtitle={`${liveRuns.length}`} icon="layers">
        {!liveRuns.length ? (
          <EmptyState title="No live runs yet" hint="Run a benchmark above to see results here." icon="play" />
        ) : (
          <table className="w-full text-left text-sm">
            <thead>
              <tr className="text-[10px] uppercase tracking-[0.16em] text-slate-500 dark:text-slate-400">
                <th className="py-2 pr-2">Run</th>
                <th className="py-2 pr-2">Model</th>
                <th className="py-2 pr-2">Items</th>
                <th className="py-2">When</th>
              </tr>
            </thead>
            <tbody>
              {liveRuns.map((r) => (
                <tr
                  key={r.id}
                  className="cursor-pointer border-t border-slate-100 text-slate-700 hover:bg-slate-50 dark:border-slate-800 dark:text-slate-300 dark:hover:bg-slate-800/60"
                  onClick={() => setDetail(r)}
                >
                  <td className="py-2 pr-2 font-medium text-slate-900 dark:text-slate-100">{r.id}</td>
                  <td className="py-2 pr-2 font-mono text-xs">{r.model}</td>
                  <td className="py-2 pr-2 tabular-nums">{r.metrics.totalItems ?? "—"}</td>
                  <td className="py-2 text-xs">{relativeTime(r.createdAt)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Card>

      {/* Run detail */}
      <Modal
        open={detail != null}
        wide
        title={detail ? `${detail.id} · ${detail.model}` : ""}
        onClose={() => setDetail(null)}
      >
        {detail && (
          <div className="mb-3 grid grid-cols-2 gap-x-4 gap-y-1 sm:grid-cols-4">
            {RUN_METRICS.map(({ key, label }) => {
              const value = (detail.metrics as Record<string, unknown>)[key];
              if (value == null) return null;
              return (
                <div
                  key={key}
                  className="flex items-center justify-between gap-2 border-b border-slate-100 py-1 dark:border-slate-800"
                >
                  <span className="text-[11px] text-slate-500 dark:text-slate-400">{label}</span>
                  <span className="tabular-nums text-xs text-slate-800 dark:text-slate-200">
                    {runMetricValue(key, value)}
                  </span>
                </div>
              );
            })}
          </div>
        )}
        <table className="w-full text-left text-sm">
          <thead>
            <tr className="text-[10px] uppercase tracking-[0.16em] text-slate-500 dark:text-slate-400">
              <th className="py-2 pr-2">Task</th>
              <th className="py-2 pr-2">n</th>
              <th className="py-2">Score</th>
            </tr>
          </thead>
          <tbody>
            {Object.values(detail?.metrics.tasks ?? {}).map((t) => (
              <tr key={t.task} className="border-t border-slate-100 dark:border-slate-800">
                <td className="py-2 pr-2 font-mono text-xs">{t.task}</td>
                <td className="py-2 pr-2 tabular-nums">{t.n}</td>
                <td className="py-2 text-xs tabular-nums">
                  {Object.entries(t.quality)
                    .filter(([, v]) => v != null)
                    .map(([k, v]) => `${k} ${fmt(k, v)}`)
                    .join(" · ") || "—"}
                </td>
              </tr>
            ))}
          </tbody>
        </table>

        <ul className="mt-3 flex max-h-72 flex-col gap-1 overflow-auto text-xs">
          {(detail?.ablations?.items ?? []).map((item, i) => (
            <li key={`${item.id}-${i}`} className="flex items-center gap-2 py-1">
              <span className="font-mono">{item.id}</span>
              {item.passed != null && (
                <span className={item.passed ? "text-emerald-600" : "text-red-500"}>
                  {item.passed ? "pass" : "fail"}
                </span>
              )}
              {item.validSuite != null && (
                <span className={item.validSuite ? "text-emerald-600" : "text-red-500"}>
                  {item.validSuite ? "valid" : "invalid"}
                </span>
              )}
              {item.error != null && <span className="text-red-500">{String(item.error)}</span>}
              {item.output ? (
                <details className="ml-auto">
                  <summary className="cursor-pointer text-slate-400">output</summary>
                  <pre className="mt-1 max-h-36 max-w-xl overflow-auto whitespace-pre-wrap break-words rounded bg-slate-50 p-2 font-mono text-[11px] dark:bg-slate-900">
                    {item.output}
                  </pre>
                </details>
              ) : null}
            </li>
          ))}
        </ul>
      </Modal>
    </div>
  );
}

// --- ablation studies (brief §4) -------------------------------------------------------
//
// Five controlled comparisons, each flipping exactly one factor over the shared
// benchmark harness. The backend persists every comparison, so the most recent
// run is shown here even before you trigger a new one.

const ABLATION_SPECS: { kind: AblationKind; short: string }[] = [
  { kind: "base_vs_sft", short: "base vs FT" },
  { kind: "quantization", short: "FP16 vs INT8/INT4" },
  { kind: "prompt", short: "prompt" },
  { kind: "context", short: "context" },
  { kind: "agent", short: "single vs multi-agent" },
];

const ABLATION_METRICS: {
  key: keyof AblationArm["summary"];
  label: string;
  pct?: boolean;
  unit?: string;
  higherBetter: boolean;
}[] = [
  { key: "passAt1", label: "pass@1", pct: true, higherBetter: true },
  { key: "hallucinationRate", label: "hallucination", pct: true, higherBetter: false },
  { key: "latencyS", label: "latency", unit: "s", higherBetter: false },
  { key: "ttftS", label: "TTFT", unit: "s", higherBetter: false },
  { key: "tokensPerSec", label: "tokens/s", higherBetter: true },
  { key: "costUsd", label: "cost", unit: "$", higherBetter: false },
  { key: "energyJ", label: "energy", unit: "J", higherBetter: false },
];

function fmtMetric(value: number | null | undefined, pct?: boolean, unit?: string): string {
  if (value == null) return "—";
  return pct ? formatPercent(value, 1) : `${value.toFixed(2)}${unit ?? ""}`;
}

/** Green when the change moves the metric the good way, red otherwise. */
function deltaClass(delta: number, higherBetter: boolean): string {
  if (delta === 0) return "text-slate-400";
  const improved = higherBetter ? delta > 0 : delta < 0;
  return improved ? "text-emerald-600 dark:text-emerald-400" : "text-red-500 dark:text-red-400";
}

function fmtDelta(delta: number, pct?: boolean, unit?: string): string {
  const sign = delta > 0 ? "+" : "";
  return pct ? `${sign}${(delta * 100).toFixed(1)}pp` : `${sign}${delta.toFixed(2)}${unit ?? ""}`;
}

function AblationResult({ entry }: { entry: AblationEntry }) {
  const arms = entry.arms;
  const first = arms[0];
  const last = arms[arms.length - 1];
  const tasks = Array.from(new Set(arms.flatMap((a) => Object.keys(a.tasks ?? {}))));

  return (
    <div className="rounded-lg border border-slate-200 dark:border-slate-800">
      <div className="flex items-center gap-2 border-b border-slate-200/70 px-3 py-2 dark:border-slate-800">
        <span className="text-xs font-semibold text-slate-800 dark:text-slate-100">{entry.label}</span>
        <span className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[10px] text-slate-500 dark:bg-slate-800 dark:text-slate-400">
          {entry.kind}
        </span>
      </div>

      {entry.note && (
        <p className="px-3 py-2 text-[11px] text-amber-700 dark:text-amber-400">{entry.note}</p>
      )}

      {arms.length >= 2 ? (
        <div className="overflow-x-auto p-3">
          <table className="w-full text-left text-sm">
            <thead>
              <tr className="text-[10px] uppercase tracking-[0.16em] text-slate-500 dark:text-slate-400">
                <th className="py-2 pr-3">Metric</th>
                {arms.map((a) => (
                  <th key={a.label} className="py-2 pr-3 text-right">
                    {a.label}
                  </th>
                ))}
                <th className="py-2 text-right">Δ last−first</th>
              </tr>
            </thead>
            <tbody>
              {ABLATION_METRICS.map((m) => {
                const a = first?.summary[m.key] ?? null;
                const b = last?.summary[m.key] ?? null;
                const delta = a != null && b != null ? b - a : null;
                return (
                  <tr key={m.key} className="border-t border-slate-100 dark:border-slate-800">
                    <td className="py-1.5 pr-3 text-xs text-slate-600 dark:text-slate-300">{m.label}</td>
                    {arms.map((arm) => (
                      <td
                        key={arm.label}
                        className="py-1.5 pr-3 text-right tabular-nums text-slate-800 dark:text-slate-200"
                      >
                        {fmtMetric(arm.summary[m.key], m.pct, m.unit)}
                      </td>
                    ))}
                    <td
                      className={`py-1.5 text-right text-xs tabular-nums ${
                        delta != null ? deltaClass(delta, m.higherBetter) : "text-slate-400"
                      }`}
                    >
                      {delta == null ? "—" : fmtDelta(delta, m.pct, m.unit)}
                    </td>
                  </tr>
                );
              })}

              {tasks.length > 0 && (
                <tr className="border-t-2 border-slate-200 dark:border-slate-700">
                  <td
                    colSpan={arms.length + 2}
                    className="pb-1 pt-3 text-[10px] uppercase tracking-[0.16em] text-slate-500 dark:text-slate-400"
                  >
                    Per-task
                  </td>
                </tr>
              )}
              {tasks.map((task) => {
                let rowKey: string | null = null;
                for (const key of PRIMARY_KEYS[task] ?? []) {
                  if (arms.some((a) => a.tasks[task]?.quality?.[key] != null)) {
                    rowKey = key;
                    break;
                  }
                }
                const val = (a: AblationArm) => (rowKey ? a.tasks[task]?.quality?.[rowKey] ?? null : null);
                const av = first ? val(first) : null;
                const bv = last ? val(last) : null;
                const delta = av != null && bv != null ? bv - av : null;
                return (
                  <tr key={task} className="border-t border-slate-100 dark:border-slate-800">
                    <td className="py-1.5 pr-3">
                      <span className="font-mono text-xs text-slate-700 dark:text-slate-200">{task}</span>
                      {rowKey && (
                        <span className="ml-2 text-[10px] uppercase tracking-wide text-slate-400">{rowKey}</span>
                      )}
                    </td>
                    {arms.map((arm) => (
                      <td
                        key={arm.label}
                        className="py-1.5 pr-3 text-right tabular-nums text-slate-800 dark:text-slate-200"
                      >
                        {rowKey ? fmt(rowKey, val(arm)) : "—"}
                      </td>
                    ))}
                    <td
                      className={`py-1.5 text-right text-xs tabular-nums ${
                        delta != null ? deltaClass(delta, true) : "text-slate-400"
                      }`}
                    >
                      {delta == null
                        ? "—"
                        : fmtDelta(delta, rowKey ? PERCENT.has(rowKey) : false)}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      ) : (
        !entry.note && (
          <p className="px-3 py-2 text-[11px] text-slate-400">Only one arm — nothing to compare.</p>
        )
      )}
    </div>
  );
}

function AblationPanel({ models, latest }: { models: ModelInfo[]; latest: AblationRunResponse | null }) {
  const toast = useToast();
  const queryClient = useQueryClient();
  const [kinds, setKinds] = useState<AblationKind[]>(ABLATION_SPECS.map((s) => s.kind));
  const [baseModel, setBaseModel] = useState("");
  const [sftModel, setSftModel] = useState("");
  const [quants, setQuants] = useState({ fp16: "", int8: "", int4: "" });
  const [limit, setLimit] = useState("3");
  const [samples, setSamples] = useState("3");
  const [running, setRunning] = useState(false);
  const [result, setResult] = useState<AblationRunResponse | null>(null);

  useEffect(() => {
    if (!models.length) return;
    setBaseModel((prev) => prev || models[0].id);
    setSftModel((prev) => prev || (models[1]?.id ?? models[0].id));
    setQuants((prev) => ({
      fp16: prev.fp16 || models[0].id,
      int8: prev.int8 || (models[1]?.id ?? ""),
      int4: prev.int4 || (models[2]?.id ?? ""),
    }));
  }, [models]);

  const toggle = (kind: AblationKind) =>
    setKinds((prev) =>
      ABLATION_SPECS.map((s) => s.kind).filter((k) => (prev.includes(k) ? k !== kind : k === kind)),
    );

  async function run() {
    setRunning(true);
    try {
      const variants: Record<string, string> = {};
      if (kinds.includes("base_vs_sft")) {
        if (baseModel) variants.base = baseModel;
        if (sftModel) variants.sft = sftModel;
      }
      if (kinds.includes("quantization")) {
        if (quants.fp16) variants.fp16 = quants.fp16;
        if (quants.int8) variants.int8 = quants.int8;
        if (quants.int4) variants.int4 = quants.int4;
      }
      const res = await apiPost<AblationRunResponse>("/api/evaluation/benchmark/ablations", {
        model: baseModel || undefined,
        variants,
        ablations: kinds,
        limitPerTask: Number(limit),
        samples: Number(samples),
      });
      setResult(res);
      toast(`Ablation run ${res.run.id} · ${Object.keys(res.ablations).length} comparison(s)`, "success");
      void queryClient.invalidateQueries({ queryKey: ["eval-runs"] });
    } catch (err) {
      toast(errorMessage(err), "error");
    } finally {
      setRunning(false);
    }
  }

  const entries = Object.values((result ?? latest)?.ablations ?? {});

  const modelOptions = models.map((m) => (
    <option key={m.id} value={m.id}>
      {m.id}
    </option>
  ));

  const field = (label: string, node: ReactNode) => (
    <label className="flex flex-col gap-1">
      <span className="text-[10px] font-semibold uppercase tracking-[0.12em] text-slate-500 dark:text-slate-400">
        {label}
      </span>
      {node}
    </label>
  );

  return (
    <Card
      title="Ablation studies"
      subtitle="One flipped factor per comparison · base vs FT, quantisation, prompt, context, single vs multi-agent"
      icon="flask"
      actions={
        <Button
          size="sm"
          variant="primary"
          uppercase
          icon="play"
          loading={running}
          disabled={running || !kinds.length}
          onClick={run}
        >
          {running ? "Running…" : "Run ablations"}
        </Button>
      }
    >
      <div className="flex flex-wrap gap-1.5">
        {ABLATION_SPECS.map((spec) => {
          const active = kinds.includes(spec.kind);
          return (
            <button
              key={spec.kind}
              aria-pressed={active}
              onClick={() => toggle(spec.kind)}
              className={`rounded-lg px-2.5 py-1 font-mono text-[11px] font-semibold ${
                active
                  ? "bg-slate-900 text-white dark:bg-slate-100 dark:text-slate-900"
                  : "bg-slate-100 text-slate-600 hover:bg-slate-200 dark:bg-slate-800 dark:text-slate-300 dark:hover:bg-slate-700"
              }`}
            >
              {spec.short}
            </button>
          );
        })}
      </div>

      <div className="mt-4 grid gap-3 sm:grid-cols-3">
        {field(
          "Base model",
          <Select value={baseModel} onChange={(e) => setBaseModel(e.target.value)}>
            {modelOptions}
            {!models.length && <option value="">(no models served)</option>}
          </Select>,
        )}
        {field(
          "Limit / task",
          <Select value={limit} onChange={(e) => setLimit(e.target.value)}>
            {[1, 3, 5, 10].map((n) => (
              <option key={n} value={n}>
                {n}
              </option>
            ))}
          </Select>,
        )}
        {field(
          "Samples (k)",
          <Select value={samples} onChange={(e) => setSamples(e.target.value)}>
            {[1, 2, 3, 5].map((n) => (
              <option key={n} value={n}>
                {n}
              </option>
            ))}
          </Select>,
        )}
      </div>

      {kinds.includes("base_vs_sft") && (
        <div className="mt-3 grid gap-3 sm:grid-cols-2">
          {field(
            "Base arm — model id",
            <Select value={baseModel} onChange={(e) => setBaseModel(e.target.value)}>
              {modelOptions}
            </Select>,
          )}
          {field(
            "SFT arm — model id",
            <Select value={sftModel} onChange={(e) => setSftModel(e.target.value)}>
              {modelOptions}
            </Select>,
          )}
        </div>
      )}

      {kinds.includes("quantization") && (
        <div className="mt-3 grid gap-3 sm:grid-cols-3">
          {field(
            "FP16 arm",
            <Select value={quants.fp16} onChange={(e) => setQuants((p) => ({ ...p, fp16: e.target.value }))}>
              <option value="">—</option>
              {modelOptions}
            </Select>,
          )}
          {field(
            "INT8 arm",
            <Select value={quants.int8} onChange={(e) => setQuants((p) => ({ ...p, int8: e.target.value }))}>
              <option value="">—</option>
              {modelOptions}
            </Select>,
          )}
          {field(
            "INT4 arm",
            <Select value={quants.int4} onChange={(e) => setQuants((p) => ({ ...p, int4: e.target.value }))}>
              <option value="">—</option>
              {modelOptions}
            </Select>,
          )}
        </div>
      )}

      <p className="mt-3 text-[11px] text-slate-400 dark:text-slate-500">
        Each comparison runs the same dataset slice with one factor changed, so a delta is attributable to
        that factor. Identity ablations (base vs FT, quantisation) need two or more distinct served model
        ids; without them the arm is reported as insufficient rather than faked.
      </p>

      {!entries.length ? (
        <div className="mt-4">
          <EmptyState
            title="No ablation results yet"
            hint="Run the ablations above — the latest stored run appears here."
            icon="flask"
          />
        </div>
      ) : (
        <div className="mt-4 flex flex-col gap-4">
          {entries.map((entry) => (
            <AblationResult key={entry.kind} entry={entry} />
          ))}
        </div>
      )}
    </Card>
  );
}
