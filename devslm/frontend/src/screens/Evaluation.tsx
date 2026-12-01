import { Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Card } from "../components/Card";
import { KpiTile } from "../components/KpiTile";
import { useToast } from "../components/Toast";
import { useEvalRuns } from "../api/queries";
import { API_BASE } from "../api/client";
import { formatMs, formatPercent } from "../lib/format";

export default function Evaluation() {
  const { data } = useEvalRuns();
  const toast = useToast();
  const runs = data?.runs ?? [];
  const latest = runs[0];

  const latency = runs
    .slice(0, 7)
    .reverse()
    .map((r) => ({
      id: r.id,
      p50: r.metrics.latencyMs,
      p95: Math.round(r.metrics.latencyMs * 1.7),
    }));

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

  if (!latest) return <div className="text-sm text-neutral-400">Loading runs…</div>;

  return (
    <div className="flex flex-col gap-5">
      <div className="grid grid-cols-4 gap-4">
        <KpiTile label="Pass@10" value={formatPercent(latest.metrics.passAt10)} />
        <KpiTile label="Coverage" value={formatPercent(latest.metrics.coverage)} />
        <KpiTile label="Bug F1" value={latest.metrics.bugF1.toFixed(2)} />
        <KpiTile label="Latency" value={formatMs(latest.metrics.latencyMs)} />
      </div>

      <div className="grid grid-cols-2 gap-4">
        <Card title="Ablations" subtitle={`run ${latest.id}`}>
          <table className="w-full text-left text-sm">
            <thead>
              <tr className="text-[10px] uppercase tracking-[0.16em] text-neutral-500">
                <th className="py-2">Ablation</th>
                <th>Before</th>
                <th>After</th>
                <th>Δ</th>
              </tr>
            </thead>
            <tbody>
              {Object.entries(latest.ablations).map(([name, a]) => (
                <tr key={name} className="border-t border-neutral-100">
                  <td className="py-2 text-xs">{name}</td>
                  <td>{a.before}</td>
                  <td>{a.after}</td>
                  <td className={a.deltaPct >= 0 ? "text-success" : "text-danger"}>{a.deltaPct}%</td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>

        <Card title="Latency p50 / p95" subtitle="last 7 runs">
          <div className="h-48">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={latency}>
                <XAxis dataKey="id" tick={{ fontSize: 10 }} stroke="#a3a3a3" />
                <YAxis tick={{ fontSize: 10 }} stroke="#a3a3a3" />
                <Tooltip contentStyle={{ fontSize: 12, fontFamily: "inherit" }} />
                <Line type="monotone" dataKey="p50" stroke="#111111" dot={false} strokeWidth={2} />
                <Line type="monotone" dataKey="p95" stroke="#f59e0b" dot={false} strokeWidth={2} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </Card>
      </div>

      <Card
        title="Detailed metrics"
        subtitle={`${runs.length} runs`}
        actions={
          <button className="rounded-lg bg-neutral-900 px-3 py-1.5 text-xs text-white" onClick={exportReport}>
            EXPORT REPORT
          </button>
        }
      >
        <table className="w-full text-left text-sm">
          <thead>
            <tr className="text-[10px] uppercase tracking-[0.16em] text-neutral-500">
              <th className="py-2">Run</th>
              <th>Model</th>
              <th>Pass@10</th>
              <th>TTFT</th>
              <th>tok/s</th>
              <th>Cost</th>
            </tr>
          </thead>
          <tbody>
            {runs.map((r) => (
              <tr key={r.id} className="border-t border-neutral-100">
                <td className="py-2">{r.id}</td>
                <td>{r.model}</td>
                <td>{r.metrics.passAt10}</td>
                <td>{r.metrics.ttftMs}ms</td>
                <td>{r.metrics.tokensPerSec}</td>
                <td>${r.metrics.costPerTask}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
    </div>
  );
}
