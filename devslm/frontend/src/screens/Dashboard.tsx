import { Link, useNavigate } from "react-router-dom";
import { Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Card } from "../components/Card";
import { KpiTile } from "../components/KpiTile";
import { Pill } from "../components/Pill";
import { useAgentStatus, useEvalRuns, useMetrics, usePulls, useQuality, useRepos } from "../api/queries";
import { formatMs, formatNumber, relativeTime } from "../lib/format";

export default function Dashboard() {
  const navigate = useNavigate();
  const { data: metrics } = useMetrics();
  const { data: repos } = useRepos();
  const repoId = repos?.[0]?.id;
  const { data: pulls } = usePulls(repoId, 5);
  const { data: statuses } = useAgentStatus();
  const { data: runsData } = useEvalRuns();
  const { data: quality } = useQuality();

  const trend = (runsData?.runs ?? [])
    .slice(0, 7)
    .reverse()
    .map((r) => ({ date: r.createdAt.slice(5, 10), passAt10: r.metrics.passAt10, model: r.model }));

  return (
    <div className="flex flex-col gap-5">
      <div className="grid grid-cols-4 gap-4">
        <KpiTile label="Repositories" value={formatNumber(metrics?.repositories ?? 0)} to="/code" />
        <KpiTile label="PRs reviewed" value={formatNumber(metrics?.prsReviewed ?? 0)} to="/code" />
        <KpiTile label="Tests generated" value={formatNumber(metrics?.testsGenerated ?? 0)} to="/tests" />
        <KpiTile label="Avg latency" value={formatMs(metrics?.avgLatencyMs ?? 0)} to="/evaluation" />
      </div>

      <div className="grid grid-cols-3 gap-4">
        <Card title="Recent pull requests" subtitle={`${repos?.[0]?.fullName ?? "—"}`} className="col-span-2">
          <ul className="divide-y divide-neutral-100">
            {(pulls ?? []).map((pr) => (
              <li key={pr.id} className="flex items-center justify-between gap-3 py-2">
                <button
                  className="flex min-w-0 flex-1 flex-col items-start text-left"
                  onClick={() => navigate("/code", { state: { pr: `#${pr.number}` } })}
                >
                  <span className="truncate text-sm">{pr.title}</span>
                  <span className="text-xs text-neutral-500">
                    #{pr.number} · {pr.author} · +{pr.additions}/-{pr.deletions}
                  </span>
                </button>
                <Pill label={pr.severity} tone={pr.severity} />
              </li>
            ))}
            {!pulls?.length && <li className="py-6 text-center text-xs text-neutral-400">No pull requests</li>}
          </ul>
        </Card>

        <Card title="Agents">
          <ul className="flex flex-col gap-2">
            {(statuses ?? []).map((s) => (
              <li key={s.id} className="flex items-center justify-between text-xs">
                <span className="flex items-center gap-2">
                  <span className="h-2 w-2 rounded-full bg-neutral-300" />
                  {s.id}
                </span>
                <span className="text-neutral-400">{relativeTime(s.lastSeen)}</span>
              </li>
            ))}
          </ul>
        </Card>
      </div>

      <div className="grid grid-cols-3 gap-4">
        <Card title="Pass@10 trend" subtitle="last 7 runs" className="col-span-2">
          <div className="h-48">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={trend}>
                <XAxis dataKey="date" tick={{ fontSize: 10 }} stroke="#a3a3a3" />
                <YAxis domain={[0.6, 0.95]} tick={{ fontSize: 10 }} stroke="#a3a3a3" />
                <Tooltip contentStyle={{ fontSize: 12, fontFamily: "inherit" }} />
                <Line type="monotone" dataKey="passAt10" stroke="#111111" strokeWidth={2} dot={false} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </Card>

        <Card title="Quality snapshot">
          <div className="grid grid-cols-2 gap-3 text-sm">
            <Link to="/code" className="rounded-lg border border-neutral-200 p-3 hover:border-neutral-300">
              <div className="text-[10px] uppercase tracking-[0.16em] text-neutral-500">Coverage</div>
              <div className="mt-1 text-lg font-semibold">{Math.round((quality?.coverage ?? 0) * 100)}%</div>
            </Link>
            <Link to="/code" className="rounded-lg border border-neutral-200 p-3 hover:border-neutral-300">
              <div className="text-[10px] uppercase tracking-[0.16em] text-neutral-500">Vulns</div>
              <div className="mt-1 text-lg font-semibold text-danger">{quality?.vulnCount ?? 0}</div>
            </Link>
            <Link to="/code" className="rounded-lg border border-neutral-200 p-3 hover:border-neutral-300">
              <div className="text-[10px] uppercase tracking-[0.16em] text-neutral-500">Complexity</div>
              <div className="mt-1 text-lg font-semibold">{quality?.complexity ?? 0}</div>
            </Link>
            <Link to="/code" className="rounded-lg border border-neutral-200 p-3 hover:border-neutral-300">
              <div className="text-[10px] uppercase tracking-[0.16em] text-neutral-500">Maint.</div>
              <div className="mt-1 text-lg font-semibold">{quality?.maintainability ?? "—"}</div>
            </Link>
          </div>
        </Card>
      </div>
    </div>
  );
}
