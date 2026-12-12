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
import { useEvalRuns } from "../api/queries";
import { API_BASE, apiPost, errorMessage } from "../api/client";
import { useActiveRepo } from "../lib/useActiveRepo";
import { formatMs, formatPercent, relativeTime } from "../lib/format";
import type { EvalRun } from "../api/types";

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
            Metrics are measured from model inference plus sandbox execution. Labelled-dataset metrics
            (bug F1, vuln detection, hallucination rate) and ablations are not produced because no labelled
            dataset or controlled experiment is run.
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
