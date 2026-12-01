import { useState } from "react";
import { Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Card } from "../components/Card";
import { useBenchmark, useGpu, useJobs } from "../api/queries";
import { useSSE } from "../lib/sse";
import { sseUrl } from "../api/client";
import { formatUsd } from "../lib/format";

export default function Models() {
  const [tab, setTab] = useState<"benchmark" | "finetune">("benchmark");
  const { data: bench } = useBenchmark();
  const { data: jobs } = useJobs();
  const { data: gpu } = useGpu();
  const [selectedJob, setSelectedJob] = useState<string | null>(null);
  const { events } = useSSE(selectedJob ? sseUrl(`/api/models/jobs/${selectedJob}/loss`) : null);

  const models = bench?.models ?? [];
  const quality = (m: (typeof models)[number]) => (m.code + m.tests + m.bugs) / 3;
  const bestValue = [...models].sort((a, b) => quality(b) / b.costPerTask - quality(a) / a.costPerTask)[0];
  const recommended = [...models].sort((a, b) => quality(b) - quality(a))[0];

  const lossPoints = (events as Array<{ step?: number; loss?: number }>).filter((e) => e?.loss != null);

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
              <div className="text-xs text-neutral-500">
                {formatUsd(bestValue?.costPerTask ?? 0)} / task
              </div>
            </Card>
            <Card title="Recommended" subtitle="max quality">
              <div className="text-lg font-semibold">{recommended?.name ?? "—"}</div>
              <div className="text-xs text-neutral-500">
                code {recommended?.code} · tests {recommended?.tests}
              </div>
            </Card>
          </div>
          <Card title="Benchmark" subtitle={`${bench?.dataset ?? ""} · ${bench?.lastRun ?? ""}`}>
            <table className="w-full text-left text-sm">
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
                {models.map((m) => (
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
              </tbody>
            </table>
          </Card>
        </div>
      )}

      {tab === "finetune" && (
        <div className="grid grid-cols-3 gap-4">
          <Card title="Jobs" className="col-span-2">
            <ul className="divide-y divide-neutral-100">
              {(jobs?.jobs ?? []).map((j) => (
                <li key={j.id} className="flex items-center justify-between py-2">
                  <button className="text-left text-sm" onClick={() => setSelectedJob(j.id)}>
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
          {selectedJob && (
            <Card title="Loss curve" subtitle={selectedJob} className="col-span-3">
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
          )}
        </div>
      )}
    </div>
  );
}
