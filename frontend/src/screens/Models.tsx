import { useMemo, useState } from "react";
import type { ReactNode } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Button } from "../components/Button";
import { Card } from "../components/Card";
import { EmptyState } from "../components/EmptyState";
import { Icon } from "../components/Icon";
import { Modal } from "../components/Modal";
import { Pill } from "../components/Pill";
import { SkeletonRows } from "../components/Skeleton";
import { useToast } from "../components/Toast";
import { useBenchmark, useGpu, useJobs } from "../api/queries";
import { useSSE } from "../lib/sse";
import { apiPost, sseUrl } from "../api/client";
import { formatUsd } from "../lib/format";
import type { BenchmarkModel } from "../api/types";

// Which benchmark metric best represents each task (used for client-side
// task filtering of the table).
const TASK_METRIC: Record<string, keyof Pick<BenchmarkModel, "code" | "tests" | "bugs">> = {
  "code-gen": "code",
  completion: "code",
  explain: "code",
  refactor: "code",
  "bug-detect": "bugs",
  "test-gen": "tests",
};

const TOTAL_STEPS = 150;
const BASE_MODELS = ["qwen-7b", "phi-3.5-mini", "qwen-1.5b"];
const METHODS = ["qlora", "lora"];

const AXIS_TICK = { fontSize: 10, fill: "var(--chart-tick)" } as const;

const STATUS_TONE: Record<string, string> = {
  completed: "success",
  training: "warning",
  queued: "info",
};

export default function Models() {
  const [tab, setTab] = useState<"benchmark" | "finetune">("benchmark");
  const [task, setTask] = useState<string | null>(null);
  const [selectedJob, setSelectedJob] = useState<string | null>(null);
  const [newOpen, setNewOpen] = useState(false);
  const [form, setForm] = useState({
    name: "QLoRA · Qwen-7B",
    baseModel: "qwen-7b",
    method: "qlora",
    r: "16",
    alpha: "32",
    lr: "2e-4",
    epochs: "3",
  });
  const qc = useQueryClient();
  const toast = useToast();
  const { data: bench } = useBenchmark();
  const { data: jobs } = useJobs();
  const { data: gpu } = useGpu();
  const { events } = useSSE(selectedJob && tab === "finetune" ? sseUrl(`/api/models/jobs/${selectedJob}/loss`) : null);

  const models = bench?.models ?? [];
  const quality = (m: BenchmarkModel) => (m.code + m.tests + m.bugs) / 3;
  const bestValue = [...models].sort((a, b) => quality(b) / b.costPerTask - quality(a) / a.costPerTask)[0];
  const recommended = [...models].sort((a, b) => quality(b) - quality(a))[0];

  const shown = useMemo(() => {
    if (!task) return models;
    const key = TASK_METRIC[task];
    const avg = models.reduce((s, m) => s + (m[key] as number), 0) / (models.length || 1);
    return models.filter((m) => (m[key] as number) >= avg);
  }, [task, models]);

  const lossPoints = (events as Array<{ step?: number; loss?: number }>).filter((e) => e?.loss != null);
  const maxStep = lossPoints.reduce((s, p) => Math.max(s, p.step ?? 0), 0);
  const trainPct = Math.min(100, Math.round((maxStep / TOTAL_STEPS) * 100));
  const selected = (jobs?.jobs ?? []).find((j) => j.id === selectedJob);

  async function createJob() {
    await apiPost("/api/models/jobs", {
      name: form.name,
      baseModel: form.baseModel,
      method: form.method,
      config: { r: Number(form.r), alpha: Number(form.alpha), lr: Number(form.lr), epochs: Number(form.epochs) },
    });
    await qc.invalidateQueries({ queryKey: ["jobs"] });
    setNewOpen(false);
    toast("Fine-tuning job queued", "success");
  }

  return (
    <div className="flex flex-col gap-5">
      <div className="flex gap-2">
        {(["benchmark", "finetune"] as const).map((t) => (
          <button
            key={t}
            onClick={() => setTab(t)}
            className={`rounded-lg px-3.5 py-1.5 text-xs font-medium ${
              tab === t ? "bg-brand-600 text-white shadow-sm" : "border border-slate-200 text-slate-600 hover:bg-slate-50 dark:border-slate-800 dark:text-slate-300 dark:hover:bg-slate-800/60"
            }`}
          >
            {t === "benchmark" ? "Benchmark" : "Fine-tuning"}
          </button>
        ))}
      </div>

      {tab === "benchmark" && (
        <div className="flex flex-col gap-5">
          <div className="grid grid-cols-2 gap-4">
            <Card title="Best value" subtitle="max quality / cost" icon="zap" className="border-brand-200 bg-brand-50/30 dark:border-brand-500/30 dark:bg-brand-500/10">
              <div className="text-lg font-semibold text-slate-900 dark:text-slate-100">{bestValue?.name ?? "—"}</div>
              <div className="text-xs text-slate-500 dark:text-slate-400">{formatUsd(bestValue?.costPerTask ?? 0)} / task</div>
            </Card>
            <Card title="Recommended" subtitle="max quality" icon="sparkles">
              <div className="text-lg font-semibold text-slate-900 dark:text-slate-100">{recommended?.name ?? "—"}</div>
              <div className="text-xs text-slate-500 dark:text-slate-400">
                code {recommended?.code} · tests {recommended?.tests}
              </div>
            </Card>
          </div>

          <Card
            title="Benchmark"
            subtitle={`${bench?.dataset ?? ""} · ${bench?.lastRun ?? ""}`}
            icon="chart"
            actions={
              <Button size="sm" variant="secondary" uppercase disabled title="Requires real model server">
                RE-RUN
              </Button>
            }
          >
            <div className="mb-3 flex flex-wrap items-center gap-2">
              {(bench?.tasks ?? []).map((t) => (
                <button
                  key={t}
                  onClick={() => setTask(task === t ? null : t)}
                  className={`rounded-full border px-2.5 py-1 text-[11px] font-medium ${
                    task === t
                      ? "border-brand-600 bg-brand-600 text-white"
                      : "border-slate-200 text-slate-600 hover:border-slate-300 hover:bg-slate-50 dark:border-slate-800 dark:text-slate-300 dark:hover:bg-slate-800/60"
                  }`}
                >
                  {t}
                </button>
              ))}
              {task && (
                <button className="text-[11px] font-medium text-slate-400 dark:text-slate-500 hover:text-slate-600" onClick={() => setTask(null)}>
                  clear
                </button>
              )}
            </div>
            {bench == null && <SkeletonRows rows={5} />}
            <table className={`w-full text-left text-sm ${bench == null ? "hidden" : ""}`}>
              <thead>
                <tr className="text-[10px] uppercase tracking-[0.16em] text-slate-500 dark:text-slate-400">
                  <th className="py-2">Model</th>
                  <th>Code</th>
                  <th>Tests</th>
                  <th>Bugs</th>
                  <th>Latency</th>
                  <th>Memory</th>
                  <th>Cost</th>
                </tr>
              </thead>
              <tbody>
                {shown.map((m) => (
                  <tr
                    key={m.name}
                    className={`border-t border-slate-100 dark:border-slate-800 ${
                      m.best ? "bg-brand-50/50 dark:bg-brand-500/10 font-semibold text-brand-900" : "text-slate-700 hover:bg-slate-50 dark:text-slate-300 dark:hover:bg-slate-800/60"
                    }`}
                  >
                    <td className="py-2">
                      <span className="flex items-center gap-1.5">
                        {m.best && <Icon name="sparkles" size={13} className="text-brand-500" />}
                        {m.name}
                      </span>
                    </td>
                    <td className="tabular-nums">{m.code}</td>
                    <td className="tabular-nums">{m.tests}</td>
                    <td className="tabular-nums">{m.bugs}</td>
                    <td className="tabular-nums">{m.latencyMs}ms</td>
                    <td className="tabular-nums">{m.vramGB}GB</td>
                    <td className="tabular-nums">{formatUsd(m.costPerTask)}</td>
                  </tr>
                ))}
                {!shown.length && (
                  <tr>
                    <td colSpan={7} className="py-6 text-center text-xs text-slate-400 dark:text-slate-500">
                      No models match this task
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </Card>
        </div>
      )}

      {tab === "finetune" && (
        <div className="grid grid-cols-3 gap-4">
          <Card
            title="Jobs"
            className="col-span-2"
            icon="flask"
            actions={
              <Button size="sm" variant="primary" uppercase icon="plus" onClick={() => setNewOpen(true)}>
                NEW JOB
              </Button>
            }
          >
            {jobs == null && <SkeletonRows rows={3} />}
            <ul className={`divide-y divide-slate-100 dark:divide-slate-800 ${jobs == null ? "hidden" : ""}`}>
              {(jobs?.jobs ?? []).map((j) => (
                <li key={j.id} className="flex items-center justify-between py-2">
                  <button
                    className={`text-left text-sm ${
                      selectedJob === j.id ? "font-semibold text-brand-700 dark:text-brand-300" : "text-slate-700 hover:text-slate-900 dark:text-slate-300"
                    }`}
                    onClick={() => setSelectedJob(j.id)}
                  >
                    {j.name}
                    <span className="ml-2 font-mono text-xs text-slate-400 dark:text-slate-500">{j.method}</span>
                  </button>
                  <Pill label={j.status} tone={STATUS_TONE[j.status]} />
                </li>
              ))}
              {jobs != null && !jobs.jobs.length && (
                <li>
                  <EmptyState title="No fine-tuning jobs" icon="flask" />
                </li>
              )}
            </ul>
          </Card>

          <Card title="GPU" subtitle="polled 5s" icon="cpu">
            {gpu && (
              <div className="flex flex-col gap-3 text-xs">
                <div>
                  <div className="flex justify-between text-slate-600 dark:text-slate-300">
                    <span>VRAM</span>
                    <span className="tabular-nums font-medium text-slate-800 dark:text-slate-200">
                      {gpu.vramUsed}/{gpu.vramTotal} GB
                    </span>
                  </div>
                  <div className="mt-1 h-2 rounded-full bg-slate-100 dark:bg-slate-800">
                    <div
                      className="h-2 rounded-full bg-gradient-to-r from-brand-500 to-brand-600"
                      style={{ width: `${(gpu.vramUsed / gpu.vramTotal) * 100}%` }}
                    />
                  </div>
                </div>
                <div>
                  <div className="flex justify-between text-slate-600 dark:text-slate-300">
                    <span>Util</span>
                    <span className="tabular-nums font-medium text-slate-800 dark:text-slate-200">{gpu.utilPct}%</span>
                  </div>
                  <div className="mt-1 h-2 rounded-full bg-slate-100 dark:bg-slate-800">
                    <div className="h-2 rounded-full bg-success" style={{ width: `${gpu.utilPct}%` }} />
                  </div>
                </div>
                <div className="text-slate-500 dark:text-slate-400">
                  {gpu.tempC}°C · {gpu.powerW}W
                </div>
              </div>
            )}
          </Card>

          {selected && (
            <>
              <Card
                title="Loss curve"
                subtitle={maxStep ? `${selected.id} · step ${maxStep}/${TOTAL_STEPS} · ${trainPct}%` : selected.id}
                className="col-span-2"
                icon="chart"
              >
                <div className="h-56">
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={lossPoints} margin={{ top: 4, right: 8, left: -18, bottom: 0 }}>
                      <XAxis dataKey="step" tick={AXIS_TICK} stroke="var(--chart-grid)" tickLine={false} axisLine={false} />
                      <YAxis tick={AXIS_TICK} stroke="var(--chart-grid)" tickLine={false} axisLine={false} />
                      <Tooltip
                        contentStyle={{
                          fontSize: 12,
                          fontFamily: "inherit",
                          borderRadius: 10,
                          background: "var(--chart-tooltip-bg)",
                          border: "1px solid var(--chart-tooltip-border)",
                          boxShadow: "0 8px 24px -8px rgb(15 23 42 / 0.2)",
                        }}
                      />
                      <Line type="monotone" dataKey="loss" stroke="var(--chart-danger)" dot={false} strokeWidth={2} />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              </Card>

              <Card title="LoRA config" subtitle={selected.method} icon="layers">
                <div className="grid grid-cols-2 gap-2">
                  {Object.entries(selected.config).map(([k, v]) => (
                    <div key={k} className="rounded-xl border border-slate-200 bg-slate-50/60 dark:border-slate-800 dark:bg-slate-900/40 p-2.5">
                      <div className="text-[10px] uppercase tracking-[0.16em] text-slate-500 dark:text-slate-400">{k}</div>
                      <div className="mt-1 text-sm font-semibold tabular-nums text-slate-900 dark:text-slate-100">{String(v)}</div>
                    </div>
                  ))}
                </div>
              </Card>
            </>
          )}
        </div>
      )}

      <Modal
        open={newOpen}
        title="New fine-tuning job"
        onClose={() => setNewOpen(false)}
        footer={
          <>
            <Button variant="secondary" size="sm" uppercase onClick={() => setNewOpen(false)}>
              CANCEL
            </Button>
            <Button variant="primary" size="sm" uppercase icon="play" onClick={createJob}>
              START JOB
            </Button>
          </>
        }
      >
        <div className="flex flex-col gap-3 text-xs">
          <Field label="Name">
            <input
              className="w-full rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-slate-800 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-200 focus:border-brand-400"
              value={form.name}
              onChange={(e) => setForm({ ...form, name: e.target.value })}
            />
          </Field>
          <div className="grid grid-cols-2 gap-3">
            <Field label="Base model">
              <select
                className="w-full cursor-pointer rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-slate-800 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-200 focus:border-brand-400"
                value={form.baseModel}
                onChange={(e) => setForm({ ...form, baseModel: e.target.value })}
              >
                {BASE_MODELS.map((m) => (
                  <option key={m}>{m}</option>
                ))}
              </select>
            </Field>
            <Field label="Method">
              <select
                className="w-full cursor-pointer rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-slate-800 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-200 focus:border-brand-400"
                value={form.method}
                onChange={(e) => setForm({ ...form, method: e.target.value })}
              >
                {METHODS.map((m) => (
                  <option key={m}>{m}</option>
                ))}
              </select>
            </Field>
          </div>
          <div className="grid grid-cols-4 gap-3">
            {(["r", "alpha", "lr", "epochs"] as const).map((k) => (
              <Field key={k} label={k}>
                <input
                  className="w-full rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 font-mono text-slate-800 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-200 focus:border-brand-400"
                  value={form[k]}
                  onChange={(e) => setForm({ ...form, [k]: e.target.value })}
                />
              </Field>
            ))}
          </div>
        </div>
      </Modal>
    </div>
  );
}

function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <label className="flex flex-col gap-1">
      <span className="text-[10px] uppercase tracking-[0.16em] text-slate-500 dark:text-slate-400">{label}</span>
      {children}
    </label>
  );
}
