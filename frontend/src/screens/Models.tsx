import { Link } from "react-router-dom";
import { Card } from "../components/Card";
import { EmptyState } from "../components/EmptyState";
import { Icon } from "../components/Icon";
import { Pill } from "../components/Pill";
import { SkeletonRows } from "../components/Skeleton";
import { useGpu, useModels } from "../api/queries";
import { errorMessage } from "../api/client";
import { formatMs, formatPercent, relativeTime } from "../lib/format";
import type { ModelEvaluation } from "../api/types";

function metric(evaluation: ModelEvaluation | undefined, key: string): number | null {
  const value = evaluation?.metrics?.[key];
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

export default function Models() {
  const { data, isLoading, isError, error } = useModels();
  const { data: gpu } = useGpu();

  const models = data?.models ?? [];
  const ready = models.filter((m) => m.ready).length;

  return (
    <div className="flex flex-col gap-5">
      <div className="grid grid-cols-3 gap-4">
        <Card title="Default model" subtitle="used when a screen omits a model" icon="cpu">
          <div className="font-mono text-sm font-semibold text-slate-900 dark:text-slate-100">{data?.default ?? "—"}</div>
          <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
            Fine-tuning is handled outside this application; DevSLM only serves available tags.
          </p>
        </Card>

        <Card title="Inference gateway" subtitle="live /v1/models" icon="zap">
          {isError ? (
            <p className="text-xs text-danger">{errorMessage(error)}</p>
          ) : (
            <>
              <div className="flex items-center gap-2">
                <span className={`h-2.5 w-2.5 rounded-full ${ready > 0 ? "bg-success" : "bg-slate-300"}`} />
                <span className="text-sm font-semibold text-slate-800 dark:text-slate-200">
                  {isLoading ? "Checking…" : ready > 0 ? "Online" : "No models ready"}
                </span>
              </div>
              <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
                {ready}/{models.length} tags loaded
              </p>
            </>
          )}
        </Card>

        <Card title="Telemetry" subtitle="gateway /v1/gpu/stats" icon="gauge">
          {gpu ? (
            <div className="flex flex-col gap-2 text-xs">
              <div className="flex justify-between text-slate-600 dark:text-slate-300">
                <span>Memory</span>
                <span className="tabular-nums">
                  {gpu.vramUsed}/{gpu.vramTotal} GiB
                </span>
              </div>
              <div className="h-2 rounded-full bg-slate-100 dark:bg-slate-800">
                <div
                  className="h-2 rounded-full bg-gradient-to-r from-brand-500 to-brand-600"
                  style={{ width: `${gpu.vramTotal ? (gpu.vramUsed / gpu.vramTotal) * 100 : 0}%` }}
                />
              </div>
              <div className="flex justify-between text-slate-600 dark:text-slate-300">
                <span>CPU utilisation</span>
                <span className="tabular-nums">{gpu.utilPct}%</span>
              </div>
              <div className="h-2 rounded-full bg-slate-100 dark:bg-slate-800">
                <div className="h-2 rounded-full bg-success" style={{ width: `${gpu.utilPct}%` }} />
              </div>
              <div className="text-slate-400 dark:text-slate-500">
                {gpu.tempC}°C · {gpu.powerW}W · {gpu.ts}
              </div>
            </div>
          ) : (
            <p className="text-xs text-slate-400 dark:text-slate-500">Waiting for telemetry…</p>
          )}
        </Card>
      </div>

      <Card
        title="Available models"
        subtitle="real Ollama tags reported by the gateway"
        icon="cpu"
        actions={
          <Link to="/evaluation">
            <span className="flex items-center gap-1 text-[11px] font-semibold uppercase tracking-[0.08em] text-brand-600 hover:text-brand-700 dark:text-brand-400">
              Run evaluation
              <Icon name="arrow-up-right" size={12} />
            </span>
          </Link>
        }
      >
        {isLoading && <SkeletonRows rows={3} />}
        {isError && <p className="text-xs text-danger">{errorMessage(error)}</p>}
        {!isLoading && !isError && !models.length && (
          <EmptyState title="No models available" hint="Start the inference gateway and load the packaged tags." icon="cpu" />
        )}
        {!!models.length && (
          <table className="w-full text-left text-sm">
            <thead>
              <tr className="text-[10px] uppercase tracking-[0.16em] text-slate-500 dark:text-slate-400">
                <th className="py-2">Tag</th>
                <th>Ready</th>
                <th>Quant</th>
                <th>Context</th>
                <th>Pass@10</th>
                <th>Coverage</th>
                <th>Latency</th>
                <th>Tokens/s</th>
                <th>Last run</th>
              </tr>
            </thead>
            <tbody>
              {models.map((m) => {
                const evaluation = data?.evaluations?.[m.id];
                const pass = metric(evaluation, "passAt10");
                const coverage = metric(evaluation, "coverage");
                const latency = metric(evaluation, "latencyMs");
                const tps = metric(evaluation, "tokensPerSec");
                const isDefault = data?.default === m.id;
                return (
                  <tr
                    key={m.id}
                    className={`border-t border-slate-100 dark:border-slate-800 ${
                      isDefault ? "bg-brand-50/40 dark:bg-brand-500/10" : "text-slate-700 dark:text-slate-300"
                    }`}
                  >
                    <td className="py-2">
                      <span className="flex items-center gap-1.5 font-mono text-xs">
                        {isDefault && <Icon name="sparkles" size={12} className="text-brand-500" />}
                        {m.id}
                      </span>
                    </td>
                    <td>
                      <Pill label={m.ready ? "ready" : "not loaded"} tone={m.ready ? "success" : "warning"} />
                    </td>
                    <td className="text-xs">{m.quant}</td>
                    <td className="text-xs tabular-nums">{m.ctx}</td>
                    <td className="text-xs tabular-nums">{pass != null ? formatPercent(pass, 1) : "—"}</td>
                    <td className="text-xs tabular-nums">{coverage != null ? formatPercent(coverage) : "—"}</td>
                    <td className="text-xs tabular-nums">{latency != null ? formatMs(latency) : "—"}</td>
                    <td className="text-xs tabular-nums">{tps != null ? `${tps}/s` : "—"}</td>
                    <td className="text-xs text-slate-400 dark:text-slate-500">
                      {evaluation ? (
                        <Link to="/evaluation" className="hover:text-brand-600 dark:hover:text-brand-400" title={evaluation.runId}>
                          {relativeTime(evaluation.createdAt)}
                        </Link>
                      ) : (
                        "—"
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        )}
      </Card>

      <p className="text-[11px] text-slate-400 dark:text-slate-500">
        Evaluation columns reflect the latest real harness run per model. The harness measures inference and
        sandbox execution only; labelled-dataset metrics are intentionally absent.
      </p>
    </div>
  );
}
