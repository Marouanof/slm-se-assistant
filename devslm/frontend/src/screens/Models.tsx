import { useMemo, useState } from "react";
import type { ReactNode } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Card } from "../components/Card";
import { EmptyState } from "../components/EmptyState";
import { Modal } from "../components/Modal";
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
            className={`rounded-lg px-3 py-1.5 text-xs ${
              tab === t ? "bg-neutral-900 text-white" : "border border-neutral-200 text-neutral-600"
            }`}
          >
            {t === "benchmark" ? "Benchmark" : "Fine-tuning"}
          </button>
        ))}
      </div>

      {tab === "benchmark" && (
        <div className="flex flex-col gap-5">
          <div className="grid grid-cols-2 gap-4">
            <Card title="Best value" subtitle="max quality / cost">
              <div className="text-lg font-semibold">{bestValue?.name ?? "—"}</div>
              <div className="text-xs text-neutral-500">{formatUsd(bestValue?.costPerTask ?? 0)} / task</div>
            </Card>
            <Card title="Recommended" subtitle="max quality">
              <div className="text-lg font-semibold">{recommended?.name ?? "—"}</div>
              <div className="text-xs text-neutral-500">
                code {recommended?.code} · tests {recommended?.tests}
              </div>
            </Card>
          </div>

          <Card
            title="Benchmark"
            subtitle={`${bench?.dataset ?? ""} · ${bench?.lastRun ?? ""}`}
            actions={
              <button
                disabled
                title="Requires real model server"
                className="cursor-not-allowed rounded-lg border border-neutral-200 px-3 py-1.5 text-xs text-neutral-400"
              >
                RE-RUN
              </button>
            }
          >
            <div className="mb-3 flex flex-wrap gap-2">
              {(bench?.tasks ?? []).map((t) => (
                <button
                  key={t}
                  onClick={() => setTask(task === t ? null : t)}
                  className={`rounded-full border px-2.5 py-1 text-[11px] ${
                    task === t ? "border-neutral-900 bg-neutral-900 text-white" : "border-neutral-200 text-neutral-600"
                  }`}
                >
                  {t}
                </button>
              ))}
              {task && (
                <button className="text-[11px] text-neutral-400" onClick={() => setTask(null)}>
                  clear
                </button>
              )}
            </div>
            {bench == null && <SkeletonRows rows={5} />}
            <table className={`w-full text-left text-sm ${bench == null ? "hidden" : ""}`}>
              <thead>
                <tr className="text-[10px] uppercase tracking-[0.16em] text-neutral-500">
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
                  <tr key={m.name} className={`border-t border-neutral-100 ${m.best ? "bg-neutral-50 font-semibold" : ""}`}>
                    <td className="py-2">{m.name}</td>
                    <td>{m.code}</td>
                    <td>{m.tests}</td>
                    <td>{m.bugs}</td>
                    <td>{m.latencyMs}ms</td>
                    <td>{m.vramGB}GB</td>
                    <td>{formatUsd(m.costPerTask)}</td>
                  </tr>
                ))}
                {!shown.length && (
                  <tr>
                    <td colSpan={7} className="py-6 text-center text-xs text-neutral-400">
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
            actions={
              <button
                className="rounded-lg bg-neutral-900 px-3 py-1.5 text-xs text-white"
                onClick={() => setNewOpen(true)}
              >
                NEW JOB
              </button>
            }
          >
            {jobs == null && <SkeletonRows rows={3} />}
            <ul className={`divide-y divide-neutral-100 ${jobs == null ? "hidden" : ""}`}>
              {(jobs?.jobs ?? []).map((j) => (
                <li key={j.id} className="flex items-center justify-between py-2">
                  <button
                    className={`text-left text-sm ${selectedJob === j.id ? "font-semibold" : ""}`}
                    onClick={() => setSelectedJob(j.id)}
                  >
                    {j.name}
                    <span className="ml-2 text-xs text-neutral-400">{j.method}</span>
                  </button>
                  <span
                    className={`text-xs ${
                      j.status === "completed" ? "text-success" : j.status === "training" ? "text-warn" : "text-neutral-400"
                    }`}
                  >
                    {j.status}
                  </span>
                </li>
              ))}
              {jobs != null && !jobs.jobs.length && (
                <li>
                  <EmptyState title="No fine-tuning jobs" />
                </li>
              )}
            </ul>
          </Card>

          <Card title="GPU" subtitle="polled 5s">
            {gpu && (
              <div className="flex flex-col gap-3 text-xs">
                <div>
                  <div className="flex justify-between">
                    <span>VRAM</span>
                    <span>
                      {gpu.vramUsed}/{gpu.vramTotal} GB
                    </span>
                  </div>
                  <div className="mt-1 h-2 rounded-full bg-neutral-100">
                    <div className="h-2 rounded-full bg-neutral-900" style={{ width: `${(gpu.vramUsed / gpu.vramTotal) * 100}%` }} />
                  </div>
                </div>
                <div>
                  <div className="flex justify-between">
                    <span>Util</span>
                    <span>{gpu.utilPct}%</span>
                  </div>
                  <div className="mt-1 h-2 rounded-full bg-neutral-100">
                    <div className="h-2 rounded-full bg-success" style={{ width: `${gpu.utilPct}%` }} />
                  </div>
                </div>
                <div className="text-neutral-500">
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
              >
                <div className="h-56">
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={lossPoints}>
                      <XAxis dataKey="step" tick={{ fontSize: 10 }} stroke="#a3a3a3" />
                      <YAxis tick={{ fontSize: 10 }} stroke="#a3a3a3" />
                      <Tooltip contentStyle={{ fontSize: 12, fontFamily: "inherit" }} />
                      <Line type="monotone" dataKey="loss" stroke="#ef4444" dot={false} strokeWidth={2} />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              </Card>

              <Card title="LoRA config" subtitle={selected.method}>
                <div className="grid grid-cols-2 gap-2">
                  {Object.entries(selected.config).map(([k, v]) => (
                    <div key={k} className="rounded-lg border border-neutral-200 p-2">
                      <div className="text-[10px] uppercase tracking-[0.16em] text-neutral-500">{k}</div>
                      <div className="mt-1 text-sm font-semibold tabular-nums">{String(v)}</div>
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
            <button className="rounded-lg border border-neutral-200 px-3 py-1.5 text-xs" onClick={() => setNewOpen(false)}>
              CANCEL
            </button>
            <button className="rounded-lg bg-neutral-900 px-3 py-1.5 text-xs text-white" onClick={createJob}>
              START JOB
            </button>
          </>
        }
      >
        <div className="flex flex-col gap-3 text-xs">
          <Field label="Name">
            <input
              className="w-full rounded-lg border border-neutral-200 px-2 py-1.5"
              value={form.name}
              onChange={(e) => setForm({ ...form, name: e.target.value })}
            />
          </Field>
          <div className="grid grid-cols-2 gap-3">
            <Field label="Base model">
              <select
                className="w-full rounded-lg border border-neutral-200 px-2 py-1.5"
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
                className="w-full rounded-lg border border-neutral-200 px-2 py-1.5"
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
                  className="w-full rounded-lg border border-neutral-200 px-2 py-1.5"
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
      <span className="text-[10px] uppercase tracking-[0.16em] text-neutral-500">{label}</span>
      {children}
    </label>
  );
}
