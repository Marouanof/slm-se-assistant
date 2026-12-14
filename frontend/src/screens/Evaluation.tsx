import { useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Button } from "../components/Button";
import { Card } from "../components/Card";
import { CodeBlock } from "../components/CodeBlock";
import { EmptyState } from "../components/EmptyState";
import { KpiTile } from "../components/KpiTile";
import { Modal } from "../components/Modal";
import { SkeletonChart, SkeletonRows } from "../components/Skeleton";
import { useToast } from "../components/Toast";
import { useBenchmark, useEvalRuns } from "../api/queries";
import { API_BASE, apiPost, errorMessage } from "../api/client";
import { useActiveRepo } from "../lib/useActiveRepo";
import { formatMs, formatPercent, relativeTime } from "../lib/format";
import type { BenchmarkModel, BenchmarkTask, EvalRun } from "../api/types";

const AXIS_TICK = { fontSize: 10, fill: "var(--chart-tick)" } as const;

const TOOLTIP_STYLE = {
  fontSize: 12,
  fontFamily: "inherit",
  borderRadius: 10,
  background: "var(--chart-tooltip-bg)",
  border: "1px solid var(--chart-tooltip-border)",
  boxShadow: "0 8px 24px -8px rgb(15 23 42 / 0.2)",
} as const;

const COLUMNS = ["passAt10", "unitTestPassRate", "coverage", "compileSuccess", "latencyMs", "tokensPerSec"] as const;

const PERCENT_KEYS = new Set(["passAt10", "unitTestPassRate", "coverage", "compileSuccess"]);

function numeric(value: number | null | undefined): number | null {
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

const EXECUTION_TASKS = new Set(["code_generation", "code_refactoring", "unit_test_generation"]);
const PERCENT_QUALITY = new Set([
  "passAt1", "compileSuccess", "changedRate", "precision", "recall", "f1", "accuracy",
  "parseRate", "exactMatch", "headingsOkRate", "validSuiteRate", "validAndKillAllRate",
  "mutationKillRate", "syntaxOkRate",
]);
const QUALITY_LABELS: Record<string, string> = {
  passAt1: "pass@1", compileSuccess: "compile", changedRate: "changed", precision: "precision",
  recall: "recall", f1: "F1", accuracy: "accuracy", parseRate: "parse", exactMatch: "exact-match",
  editSimilarity: "edit-sim", rougeL: "ROUGE-L", headingsOkRate: "headings-ok",
  validSuiteRate: "valid-suite", validAndKillAllRate: "valid+kill-all",
  mutationKillRate: "mutation-kill", syntaxOkRate: "syntax-ok", nTestsMean: "tests/item",
};

function fmtQuality(key: string, value: number | null | undefined): string {
  if (value == null) return "—";
  if (PERCENT_QUALITY.has(key)) return formatPercent(value, 1);
  return value.toFixed(2);
}

function primaryQuality(task: BenchmarkTask): { label: string; key: string } {
  const q = task.quality;
  const pick = (key: string, label: string) =>
    q[key] != null ? { label, key } : null;
  switch (task.task) {
    case "bug_detection":
      return pick("f1", "F1") ?? { label: "F1", key: "f1" };
    case "code_completion":
      return pick("exactMatch", "exact-match") ?? { label: "exact-match", key: "exactMatch" };
    case "code_explanation":
      return pick("rougeL", "ROUGE-L") ?? { label: "ROUGE-L", key: "rougeL" };
    case "unit_test_generation":
      return (
        pick("validAndKillAllRate", "valid+kill-all") ??
        pick("syntaxOkRate", "syntax-ok") ?? { label: "valid+kill-all", key: "validAndKillAllRate" }
      );
    default:
      return (
        pick("passAt1", "pass@1") ??
        pick("compileSuccess", "compile") ?? { label: "pass@1", key: "passAt1" }
      );
  }
}

function weightedAvg(tasks: BenchmarkTask[], get: (t: BenchmarkTask) => number | null): number | null {
  let num = 0;
  let den = 0;
  for (const t of tasks) {
    const v = get(t);
    if (v != null) {
      num += v * t.n;
      den += t.n;
    }
  }
  return den ? num / den : null;
}

function fmtSize(bytes: number | null): string {
  if (bytes == null) return "—";
  return bytes >= 1e9 ? `${(bytes / 1e9).toFixed(2)} GB` : `${Math.round(bytes / 1e6)} MB`;
}

function BenchmarkSection() {
  const { data, isLoading } = useBenchmark();
  const [selected, setSelected] = useState<string | null>(null);

  if (isLoading || !data) {
    return (
      <Card title="Offline benchmark" subtitle="Kaggle T4 study · 670 labelled tasks" icon="chart">
        <SkeletonRows rows={4} />
      </Card>
    );
  }
  if (!data.available || !data.models.length) {
    return (
      <Card title="Offline benchmark" subtitle="Kaggle T4 study · 670 labelled tasks" icon="chart">
        <EmptyState
          title="No benchmark results packaged"
          hint="The offline benchmark summary (backend/benchmark_summary.json) is not present in this deployment."
          icon="chart"
        />
      </Card>
    );
  }

  const model: BenchmarkModel =
    data.models.find((m) => m.id === selected) ?? data.models[data.models.length - 1];

  return (
    <Card
      title="Offline benchmark"
      subtitle={`${data.source.platform ?? "Kaggle T4"} · ${data.models.length} models · labelled SE tasks`}
      icon="chart"
      actions={
        <div className="flex flex-wrap gap-1.5">
          {data.models.map((m) => (
            <button
              key={m.id}
              aria-pressed={m.id === model.id}
              onClick={() => setSelected(m.id)}
              className={`rounded-lg px-2.5 py-1 text-[11px] font-semibold ${
                m.id === model.id
                  ? "bg-slate-900 text-white dark:bg-slate-100 dark:text-slate-900"
                  : "bg-slate-100 text-slate-600 hover:bg-slate-200 dark:bg-slate-800 dark:text-slate-300 dark:hover:bg-slate-700"
              }`}
            >
              {m.label}
            </button>
          ))}
        </div>
      }
    >
      <p className="text-[11px] leading-relaxed text-slate-500 dark:text-slate-400">
        {data.source.dataset}
        {data.source.decoding ? ` Decoding: ${data.source.decoding}.` : ""}
      </p>

      <div className="mt-3 grid grid-cols-3 gap-2">
        {data.models.map((m) => {
          const tps = weightedAvg(m.tasks, (t) => t.tokensPerSec);
          const lat = weightedAvg(m.tasks, (t) => t.latencyS);
          return (
            <div
              key={m.id}
              className={`rounded-xl border p-2.5 ${
                m.id === model.id
                  ? "border-slate-900 bg-slate-50 dark:border-slate-100 dark:bg-slate-800"
                  : "border-slate-200 bg-slate-50/60 dark:border-slate-800 dark:bg-slate-900/40"
              }`}
            >
              <div className="text-xs font-semibold text-slate-800 dark:text-slate-100">{m.label}</div>
              <div className="mt-0.5 text-[10px] leading-snug text-slate-500 dark:text-slate-400">
                {m.kind} · {m.quantization} · {fmtSize(m.sizeBytes)}
              </div>
              <div className="mt-1.5 flex gap-3 text-[11px] tabular-nums text-slate-600 dark:text-slate-300">
                <span>{tps != null ? `${tps.toFixed(0)} tok/s` : "— tok/s"}</span>
                <span>{lat != null ? `${lat.toFixed(2)}s/item` : "—"}</span>
              </div>
            </div>
          );
        })}
      </div>

      <div className="mt-4 overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead>
            <tr className="text-[10px] uppercase tracking-[0.16em] text-slate-500 dark:text-slate-400">
              <th className="py-2 pr-2">Task</th>
              <th className="py-2 pr-2">n</th>
              <th className="py-2 pr-2">Primary quality</th>
              <th className="py-2 pr-2">Other quality</th>
              <th className="py-2 pr-2">Latency</th>
              <th className="py-2 pr-2">tok/s</th>
              <th className="py-2 pr-2">In tok</th>
              <th className="py-2 pr-2">Out tok</th>
              <th className="py-2 pr-2">TTFT</th>
              <th className="py-2">VRAM</th>
            </tr>
          </thead>
          <tbody>
            {model.tasks.map((t) => {
              const primary = primaryQuality(t);
              const others = Object.entries(t.quality)
                .filter(([k]) => k !== primary.key && t.quality[k] != null)
                .map(([k, v]) => `${QUALITY_LABELS[k] ?? k} ${fmtQuality(k, v)}`)
                .join(" · ");
              return (
                <tr key={t.task} className="border-t border-slate-100 dark:border-slate-800">
                  <td className="py-2 pr-2 font-mono text-xs text-slate-700 dark:text-slate-200">
                    {t.task}
                    {t.executionSkipped && EXECUTION_TASKS.has(t.task) && (
                      <span className="ml-2 rounded bg-amber-100 px-1.5 py-0.5 font-sans text-[9px] font-semibold uppercase tracking-wide text-amber-700 dark:bg-amber-900/40 dark:text-amber-300">
                        not executed
                      </span>
                    )}
                  </td>
                  <td className="py-2 pr-2 tabular-nums">{t.n}</td>
                  <td className="py-2 pr-2 tabular-nums">
                    <span className="text-slate-400">{primary.label} </span>
                    <span className="font-semibold text-slate-900 dark:text-slate-100">
                      {fmtQuality(primary.key, t.quality[primary.key])}
                    </span>
                  </td>
                  <td className="py-2 pr-2 text-xs tabular-nums text-slate-500 dark:text-slate-400">{others || "—"}</td>
                  <td className="py-2 pr-2 tabular-nums">{t.latencyS != null ? `${t.latencyS.toFixed(2)}s` : "—"}</td>
                  <td className="py-2 pr-2 tabular-nums">{t.tokensPerSec != null ? t.tokensPerSec.toFixed(0) : "—"}</td>
                  <td className="py-2 pr-2 tabular-nums">{t.inputTokens != null ? Math.round(t.inputTokens) : "—"}</td>
                  <td className="py-2 pr-2 tabular-nums">{t.outputTokens != null ? Math.round(t.outputTokens) : "—"}</td>
                  <td className="py-2 pr-2 tabular-nums">{t.ttftS != null ? `${t.ttftS.toFixed(2)}s` : "—"}</td>
                  <td className="py-2 tabular-nums">{t.vramGb != null ? `${t.vramGb.toFixed(1)} GB` : "—"}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      <p className="mt-3 text-[11px] leading-relaxed text-slate-400 dark:text-slate-500">
        Execution backend: {model.executionBackend}. Aggregates only — raw generations and private
        benchmark inputs are not shipped with the app.
      </p>
      {data.limitations.length > 0 && (
        <ul className="mt-2 list-disc space-y-1 pl-4 text-[11px] leading-relaxed text-slate-400 dark:text-slate-500">
          {data.limitations.map((item) => (
            <li key={item}>{item}</li>
          ))}
        </ul>
      )}
    </Card>
  );
}

function fmtMetric(key: string, value: number | null | undefined): string {
  if (value == null) return "—";
  if (PERCENT_KEYS.has(key)) return formatPercent(value, 1);
  if (key === "latencyMs" || key === "ttftMs") return formatMs(value);
  if (key === "tokensPerSec") return `${value}/s`;
  if (key === "sandboxed") return value ? "yes" : "no";
  return String(value);
}

export default function Evaluation() {
  const { data, isLoading } = useEvalRuns();
  const toast = useToast();
  const queryClient = useQueryClient();
  const repo = useActiveRepo();
  const [detail, setDetail] = useState<EvalRun | null>(null);
  const [rawOpen, setRawOpen] = useState(false);
  const [running, setRunning] = useState(false);

  const runs = data?.runs ?? [];
  const latest = runs[0];

  const trend = runs
    .slice(0, 7)
    .reverse()
    .map((r) => ({ id: r.id, latencyMs: numeric(r.metrics.latencyMs) }))
    .filter((p): p is { id: string; latencyMs: number } => p.latencyMs != null);

  async function runEvaluation() {
    if (!repo) {
      toast("Connect a repository before running an evaluation", "error");
      return;
    }
    setRunning(true);
    try {
      const res = await apiPost<{ run: EvalRun; instances: number }>("/api/evaluation/run", {
        repo: repo.fullName,
        dataset: "repository",
        limit: 4,
      });
      toast(`Evaluation ${res.run.id} complete · ${res.instances} instances`, "success");
      await queryClient.invalidateQueries({ queryKey: ["eval-runs"] });
      await queryClient.invalidateQueries({ queryKey: ["models"] });
      await queryClient.invalidateQueries({ queryKey: ["metrics"] });
    } catch (err) {
      toast(errorMessage(err), "error");
    } finally {
      setRunning(false);
    }
  }

  const runButton = (
    <Button
      size="sm"
      variant="secondary"
      uppercase
      icon="play"
      disabled={running || !repo}
      loading={running}
      onClick={runEvaluation}
    >
      {running ? "RUNNING…" : "RUN EVALUATION"}
    </Button>
  );

  async function exportReport() {
    const res = await fetch(`${API_BASE}/api/evaluation/export`, { method: "POST" });
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "devslm-evaluation-report.md";
    a.click();
    URL.revokeObjectURL(url);
    toast("Report downloaded", "success");
  }

  if (isLoading || !data) {
    return (
      <div className="flex flex-col gap-5">
        <SkeletonRows rows={1} className="h-20" />
        <div className="grid grid-cols-4 gap-4">
          <SkeletonRows rows={1} className="h-20" />
          <SkeletonRows rows={1} className="h-20" />
          <SkeletonRows rows={1} className="h-20" />
          <SkeletonRows rows={1} className="h-20" />
        </div>
        <div className="grid grid-cols-2 gap-4">
          <SkeletonRows rows={4} className="h-8" />
          <SkeletonChart className="h-48" />
        </div>
        <SkeletonRows rows={6} />
      </div>
    );
  }

  if (!runs.length) {
    return (
      <div className="flex flex-col gap-5">
        <Card
          title="Evaluation"
          subtitle={repo?.fullName ?? "connect a repository"}
          icon="chart"
          actions={runButton}
        >
          <EmptyState
            title="No evaluation runs"
            hint={
              repo
                ? `Run the harness against ${repo.fullName}. Every metric is measured from real inference and sandbox execution.`
                : "Connect a repository first — the harness evaluates real repository files."
            }
            icon="chart"
          />
        </Card>
        <BenchmarkSection />
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-5">
      <div className="grid grid-cols-4 gap-4">
        <KpiTile label="Pass@10" value={fmtMetric("passAt10", numeric(latest.metrics.passAt10))} hint={`run ${latest.id}`} />
        <KpiTile label="Coverage" value={fmtMetric("coverage", numeric(latest.metrics.coverage))} />
        <KpiTile label="Compile success" value={fmtMetric("compileSuccess", numeric(latest.metrics.compileSuccess))} accent="success" />
        <KpiTile label="Latency" value={fmtMetric("latencyMs", numeric(latest.metrics.latencyMs))} accent="slate" />
      </div>

      <div className="grid grid-cols-2 gap-4">
        <Card title="Latest run" subtitle={`${latest.model} · ${latest.repo || "no repo"}`} icon="layers">
          <div className="grid grid-cols-2 gap-2 text-xs">
            <Detail k="Run" v={latest.id} />
            <Detail k="Dataset" v={latest.dataset || "—"} />
            <Detail k="Created" v={relativeTime(latest.createdAt)} />
            <Detail k="Sandboxed" v={fmtMetric("sandboxed", latest.metrics.sandboxed)} />
            <Detail k="Input tokens" v={String(latest.metrics.inputTokens ?? "—")} />
            <Detail k="Output tokens" v={String(latest.metrics.outputTokens ?? "—")} />
          </div>
          <p className="mt-3 text-[11px] leading-relaxed text-slate-400 dark:text-slate-500">
            Live metrics are measured from model inference plus sandbox execution. Labelled-dataset
            results (pass@1, bug F1, ROUGE-L, mutation kill rate, efficiency) come from the offline
            Kaggle benchmark in the section below.
          </p>
        </Card>

        <Card title="Latency trend" subtitle="last measured runs" icon="gauge">
          {trend.length ? (
            <div className="h-48">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={trend} margin={{ top: 4, right: 8, left: -18, bottom: 0 }}>
                  <XAxis dataKey="id" tick={AXIS_TICK} stroke="var(--chart-grid)" tickLine={false} axisLine={false} />
                  <YAxis tick={AXIS_TICK} stroke="var(--chart-grid)" tickLine={false} axisLine={false} />
                  <Tooltip contentStyle={TOOLTIP_STYLE} cursor={{ stroke: "var(--chart-cursor)" }} />
                  <Line type="monotone" dataKey="latencyMs" stroke="var(--chart-brand)" dot={false} strokeWidth={2} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <EmptyState title="No latency measured yet" hint="Run the harness to record real latency." icon="gauge" />
          )}
        </Card>
      </div>

      <Card
        title="Detailed metrics"
        subtitle={`${runs.length} runs`}
        icon="chart"
        actions={
          <div className="flex items-center gap-2">
            {runButton}
            <Button size="sm" variant="primary" uppercase icon="arrow-up-right" onClick={exportReport}>
              EXPORT REPORT
            </Button>
          </div>
        }
      >
        <table className="w-full text-left text-sm">
          <thead>
            <tr className="text-[10px] uppercase tracking-[0.16em] text-slate-500 dark:text-slate-400">
              <th className="py-2">Run</th>
              <th>Repo</th>
              <th>Model</th>
              {COLUMNS.map((c) => (
                <th key={c}>{c}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {runs.map((r) => (
              <tr
                key={r.id}
                className="cursor-pointer border-t border-slate-100 text-slate-700 hover:bg-slate-50 dark:border-slate-800 dark:text-slate-300 dark:hover:bg-slate-800/60"
                onClick={() => {
                  setDetail(r);
                  setRawOpen(false);
                }}
              >
                <td className="py-2 font-medium text-slate-900 dark:text-slate-100">{r.id}</td>
                <td className="text-xs">{r.repo || "—"}</td>
                <td className="font-mono text-xs">{r.model}</td>
                {COLUMNS.map((c) => (
                  <td key={c} className="tabular-nums">
                    {fmtMetric(c, numeric(r.metrics[c]))}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </Card>

      <BenchmarkSection />

      <Modal
        open={detail != null}
        wide
        title={`Run ${detail?.id ?? ""} · ${detail?.model ?? ""}`}
        onClose={() => setDetail(null)}
        footer={
          <Button size="sm" variant="secondary" uppercase onClick={() => setRawOpen((v) => !v)}>
            {rawOpen ? "HIDE METRIC DUMP" : "VIEW FULL METRIC DUMP"}
          </Button>
        }
      >
        <div className="grid grid-cols-3 gap-2">
          {Object.entries(detail?.metrics ?? {}).map(([k, v]) => (
            <div key={k} className="rounded-xl border border-slate-200 bg-slate-50/60 dark:border-slate-800 dark:bg-slate-900/40 p-2.5">
              <div className="text-[10px] uppercase tracking-[0.14em] text-slate-500 dark:text-slate-400">{k}</div>
              <div className="mt-1 text-sm font-semibold tabular-nums text-slate-900 dark:text-slate-100">{fmtMetric(k, v)}</div>
            </div>
          ))}
        </div>
        {rawOpen && <CodeBlock code={JSON.stringify(detail, null, 2)} language="json" />}
      </Modal>
    </div>
  );
}

function Detail({ k, v }: { k: string; v: string }) {
  return (
    <div className="rounded-xl border border-slate-200 bg-slate-50/60 p-2.5 dark:border-slate-800 dark:bg-slate-900/40">
      <div className="text-[10px] uppercase tracking-[0.14em] text-slate-500 dark:text-slate-400">{k}</div>
      <div className="mt-1 truncate text-xs font-semibold text-slate-900 dark:text-slate-100">{v}</div>
    </div>
  );
}
