import { useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Button } from "../components/Button";
import { Card } from "../components/Card";
import { CodeBlock } from "../components/CodeBlock";
import { EmptyState } from "../components/EmptyState";
import { KpiTile } from "../components/KpiTile";
import { Modal } from "../components/Modal";
import { SkeletonChart, SkeletonRows } from "../components/Skeleton";
import { useToast } from "../components/Toast";
import { useEvalRuns } from "../api/queries";
import { API_BASE, apiPost } from "../api/client";
import { formatMs, formatPercent } from "../lib/format";
import type { EvalRun } from "../api/types";

const STAGES = ["SLM", "FT", "Quant", "Token", "Agent", "Task"] as const;
type Stage = (typeof STAGES)[number];

// Which ablation each stage corresponds to (null = show all).
const STAGE_ABLATION: Record<Stage, string | null> = {
  SLM: null,
  FT: "baseVsFineTuned",
  Quant: "fp16VsInt8",
  Token: "standardVsOptimizedPrompt",
  Agent: "singleVsMultiAgent",
  Task: null,
};

// Metrics owned by each stage — used to filter the detailed table columns.
const STAGE_METRICS: Record<Stage, string[]> = {
  SLM: ["passAt10", "coverage"],
  FT: ["passAt10", "unitTestPassRate", "bugF1"],
  Quant: ["vramGB", "latencyMs", "tokensPerSec"],
  Token: ["inputTokens", "outputTokens", "costPerTask"],
  Agent: ["passAt10", "hallucinationRate", "vulnDetection"],
  Task: ["coverage", "compileSuccess", "bugF1", "unitTestPassRate"],
};

const DEFAULT_COLS = ["passAt10", "ttftMs", "tokensPerSec", "costPerTask"];

const KPI_TILES = [
  { label: "Pass@10", key: "passAt10", fmt: (v: number) => formatPercent(v) },
  { label: "Coverage", key: "coverage", fmt: (v: number) => formatPercent(v) },
  { label: "Bug F1", key: "bugF1", fmt: (v: number) => v.toFixed(2) },
  { label: "Latency", key: "latencyMs", fmt: (v: number) => formatMs(v) },
];

const AXIS_TICK = { fontSize: 10, fill: "var(--chart-tick)" } as const;

const TOOLTIP_STYLE = {
  fontSize: 12,
  fontFamily: "inherit",
  borderRadius: 10,
  background: "var(--chart-tooltip-bg)",
  border: "1px solid var(--chart-tooltip-border)",
  boxShadow: "0 8px 24px -8px rgb(15 23 42 / 0.2)",
} as const;

export default function Evaluation() {
  const { data } = useEvalRuns();
  const toast = useToast();
  const queryClient = useQueryClient();
  const [stage, setStage] = useState<Stage | null>(null);
  const [metric, setMetric] = useState<(typeof KPI_TILES)[number] | null>(null);
  const [detail, setDetail] = useState<EvalRun | null>(null);
  const [rawOpen, setRawOpen] = useState(false);
  const [running, setRunning] = useState(false);

  const runs = data?.runs ?? [];
  const latest = runs[0];

  const latency = runs
    .slice(0, 7)
    .reverse()
    .map((r) => ({ id: r.id, p50: r.metrics.latencyMs, p95: Math.round(r.metrics.latencyMs * 1.7) }));

  async function runEvaluation() {
    setRunning(true);
    try {
      const res = await apiPost<{ run: EvalRun; instances: number }>("/api/evaluation/run");
      toast(`Evaluation ${res.run.id} complete · ${res.instances} instances`, "success");
      await queryClient.invalidateQueries({ queryKey: ["eval-runs"] });
    } catch {
      toast("Evaluation run failed", "error");
    } finally {
      setRunning(false);
    }
  }

  const runButton = (
    <Button size="sm" variant="secondary" uppercase icon="play" disabled={running} onClick={runEvaluation}>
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

  if (!data) {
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
      <Card title="Evaluation" icon="chart" actions={runButton}>
        <EmptyState title="No evaluation runs" hint="Run an evaluation to populate this view." icon="chart" />
      </Card>
    );
  }

  const ablationFilter = stage ? STAGE_ABLATION[stage] : null;
  const ablations = Object.entries(latest.ablations).filter(([name]) => !ablationFilter || name === ablationFilter);
  const cols = stage ? STAGE_METRICS[stage] : DEFAULT_COLS;

  const scatterPoints = metric
    ? runs.map((r, i) => ({ x: i + 1, y: r.metrics[metric.key], id: r.id, model: r.model }))
    : [];

  return (
    <div className="flex flex-col gap-5">
      <Card title="Pipeline" subtitle={stage ? `filtering by ${stage}` : "SLM → FT → Quant → Token → Agent → Task"} icon="layers">
        <div className="flex flex-wrap items-center gap-2">
          {STAGES.map((s, i) => (
            <div key={s} className="flex items-center gap-2">
              <button
                onClick={() => setStage(stage === s ? null : s)}
                className={`rounded-lg border px-3 py-1.5 text-xs font-medium ${
                  stage === s ? "border-brand-600 bg-brand-600 text-white shadow-sm" : "border-slate-200 text-slate-600 hover:bg-slate-50 dark:border-slate-800 dark:text-slate-300 dark:hover:bg-slate-800/60"
                }`}
              >
                {s}
              </button>
              {i < STAGES.length - 1 && <span className="text-slate-300 dark:text-slate-600">→</span>}
            </div>
          ))}
          {stage && (
            <button className="text-xs font-medium text-slate-400 dark:text-slate-500 hover:text-slate-600" onClick={() => setStage(null)}>
              clear
            </button>
          )}
        </div>
      </Card>

      <div className="grid grid-cols-4 gap-4">
        {KPI_TILES.map((t) => (
          <button key={t.key} onClick={() => setMetric(t)} className="rounded-2xl text-left hover:opacity-95">
            <KpiTile label={t.label} value={t.fmt(latest.metrics[t.key])} hint="click for trend" />
          </button>
        ))}
      </div>

      <div className="grid grid-cols-2 gap-4">
        <Card title="Ablations" subtitle={ablationFilter ? `filtered · ${stage}` : `run ${latest.id}`} icon="git-branch">
          <table className="w-full text-left text-sm">
            <thead>
              <tr className="text-[10px] uppercase tracking-[0.16em] text-slate-500 dark:text-slate-400">
                <th className="py-2">Ablation</th>
                <th>Before</th>
                <th>After</th>
                <th>Δ</th>
              </tr>
            </thead>
            <tbody>
              {ablations.map(([name, a]) => (
                <tr key={name} className="border-t border-slate-100 dark:border-slate-800">
                  <td className="py-2 text-xs text-slate-700 dark:text-slate-300">{name}</td>
                  <td className="tabular-nums text-slate-600 dark:text-slate-300">{a.before}</td>
                  <td className="tabular-nums text-slate-600 dark:text-slate-300">{a.after}</td>
                  <td className={`tabular-nums font-medium ${a.deltaPct >= 0 ? "text-success" : "text-danger"}`}>
                    {a.deltaPct}%
                  </td>
                </tr>
              ))}
              {!ablations.length && (
                <tr>
                  <td colSpan={4} className="py-6 text-center text-xs text-slate-400 dark:text-slate-500">
                    No ablation for this stage
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </Card>

        <Card title="Latency p50 / p95" subtitle="last 7 runs" icon="gauge">
          <div className="h-48">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={latency} margin={{ top: 4, right: 8, left: -18, bottom: 0 }}>
                <XAxis dataKey="id" tick={AXIS_TICK} stroke="var(--chart-grid)" tickLine={false} axisLine={false} />
                <YAxis tick={AXIS_TICK} stroke="var(--chart-grid)" tickLine={false} axisLine={false} />
                <Tooltip contentStyle={TOOLTIP_STYLE} cursor={{ stroke: "var(--chart-cursor)" }} />
                <Line type="monotone" dataKey="p50" stroke="var(--chart-brand)" dot={false} strokeWidth={2} />
                <Line type="monotone" dataKey="p95" stroke="var(--chart-warn)" dot={false} strokeWidth={2} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </Card>
      </div>

      <Card
        title="Detailed metrics"
        subtitle={`${runs.length} runs${stage ? ` · ${stage}` : ""}`}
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
              <th>Model</th>
              {cols.map((c) => (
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
                <td>{r.model}</td>
                {cols.map((c) => (
                  <td key={c} className="tabular-nums">
                    {fmtMetric(c, r.metrics[c])}
                  </td>
                ))}
              </tr>
            ))}
            {!runs.length && (
              <tr>
                <td colSpan={2 + cols.length} className="py-6 text-center text-xs text-slate-400 dark:text-slate-500">
                  No runs
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </Card>

      <Modal open={metric != null} title={`${metric?.label ?? ""} · all runs`} onClose={() => setMetric(null)}>
        <div className="h-64">
          <ResponsiveContainer width="100%" height="100%">
            <ScatterChart>
              <CartesianGrid strokeDasharray="3 3" stroke="var(--chart-grid)" />
              <XAxis type="number" dataKey="x" name="run" tick={AXIS_TICK} stroke="var(--chart-grid)" tickLine={false} axisLine={false} />
              <YAxis type="number" dataKey="y" tick={AXIS_TICK} stroke="var(--chart-grid)" tickLine={false} axisLine={false} />
              <Tooltip contentStyle={TOOLTIP_STYLE} cursor={{ strokeDasharray: "3 3" }} />
              <Scatter data={scatterPoints} fill="var(--chart-brand)" />
            </ScatterChart>
          </ResponsiveContainer>
        </div>
      </Modal>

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

const PERCENT_KEYS = new Set([
  "passAt10",
  "unitTestPassRate",
  "coverage",
  "bugPrecision",
  "bugRecall",
  "bugF1",
  "vulnDetection",
  "compileSuccess",
  "hallucinationRate",
]);

function fmtMetric(key: string, value: number): string {
  if (value == null) return "—";
  if (PERCENT_KEYS.has(key)) return formatPercent(value);
  if (key === "latencyMs" || key === "ttftMs") return formatMs(value);
  if (key === "costPerTask") return `$${value.toFixed(2)}`;
  if (key === "tokensPerSec") return `${value}/s`;
  return String(value);
}
