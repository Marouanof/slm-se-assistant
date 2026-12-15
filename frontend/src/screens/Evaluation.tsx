import { useMemo, useState } from "react";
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
import type { BenchmarkLiveRun } from "../api/types";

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
