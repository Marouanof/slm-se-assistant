import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Card } from "../components/Card";
import { EmptyState } from "../components/EmptyState";
import { KpiTile } from "../components/KpiTile";
import { Modal } from "../components/Modal";
import { Pill } from "../components/Pill";
import { SkeletonRows } from "../components/Skeleton";
import { useToast } from "../components/Toast";
import {
  useAgentStatus,
  useConnectRepo,
  useEvalRuns,
  useMetrics,
  usePulls,
  useQuality,
  useRepos,
} from "../api/queries";
import { useAppStore } from "../store/useAppStore";
import { formatMs, formatNumber, relativeTime } from "../lib/format";

function TrendTooltip({ active, payload }: { active?: boolean; payload?: Array<{ payload: { date: string; passAt10: number; model: string } }> }) {
  if (!active || !payload?.length) return null;
  const point = payload[0].payload;
  return (
    <div className="rounded-lg border border-neutral-200 bg-white px-2 py-1 text-[10px] shadow-sm">
      <div className="text-neutral-500">{point.date}</div>
      <div className="font-semibold">pass@10 {(point.passAt10 * 100).toFixed(1)}%</div>
      <div className="text-neutral-500">{point.model}</div>
    </div>
  );
}

export default function Dashboard() {
  const navigate = useNavigate();
  const toast = useToast();
  const { activeRepo } = useAppStore();
  const [connectOpen, setConnectOpen] = useState(false);

  const { data: metrics } = useMetrics();
  const { data: repos } = useRepos();
  const { data: quality } = useQuality();
  const { data: statuses } = useAgentStatus();
  const { data: runsData } = useEvalRuns();
  const connect = useConnectRepo();

  const repo = repos?.find((r) => r.fullName === activeRepo) ?? repos?.[0];
  const { data: pulls } = usePulls(repo?.id, 5);

  const trend = (runsData?.runs ?? [])
    .slice(0, 7)
    .reverse()
    .map((r) => ({ date: r.createdAt.slice(5, 10), passAt10: r.metrics.passAt10, model: r.model }));

  const isEmpty = repos != null && repos.length === 0;

  return (
    <div className="flex flex-col gap-5">
      <div className="grid grid-cols-4 gap-4">
        <KpiTile label="Repositories" value={formatNumber(metrics?.repositories ?? 0)} to="/code" />
        <KpiTile label="PRs reviewed" value={formatNumber(metrics?.prsReviewed ?? 0)} to="/code" />
        <KpiTile label="Tests generated" value={formatNumber(metrics?.testsGenerated ?? 0)} to="/tests" />
        <KpiTile
          label="Avg latency"
          value={metrics?.avgLatencyMs ? formatMs(metrics.avgLatencyMs) : "—"}
          to="/evaluation"
        />
      </div>

      {isEmpty ? (
        <Card title="Welcome to DevSLM">
          <div className="flex flex-col items-center gap-3 py-10 text-center">
            <p className="text-sm text-neutral-500">Connect your first repository to get started.</p>
            <button
              className="rounded-lg bg-neutral-900 px-4 py-2 text-xs font-semibold text-white transition-colors hover:bg-neutral-800"
              onClick={() => setConnectOpen(true)}
            >
              Connect GitHub
            </button>
          </div>
        </Card>
      ) : (
        <>
          <div className="grid grid-cols-3 gap-4">
            <Card
              title="Recent pull requests"
              subtitle={repo?.fullName ?? "—"}
              className="col-span-2"
              actions={<Pill label={`${pulls?.length ?? 0} open`} />}
            >
              {pulls == null && <SkeletonRows rows={5} />}
              <ul className={`divide-y divide-neutral-100 ${pulls == null ? "hidden" : ""}`}>
                {(pulls ?? []).map((pr) => (
                  <li key={pr.id} className="flex items-center justify-between gap-3 py-2">
                    <button
                      className="flex min-w-0 flex-1 flex-col items-start text-left"
                      onClick={() => navigate("/code", { state: { pr: `#${pr.number}`, repoId: repo?.id } })}
                    >
                      <span className="truncate text-sm">{pr.title}</span>
                      <span className="text-xs text-neutral-500">
                        {repo?.fullName} · #{pr.number} · {pr.author} · +{pr.additions}/-{pr.deletions}
                      </span>
                    </button>
                    <Pill label={pr.severity} tone={pr.severity} />
                  </li>
                ))}
                {pulls != null && !pulls.length && (
                  <li>
                    <EmptyState title="No pull requests in this repo" />
                  </li>
                )}
              </ul>
            </Card>

            <Card title="Agents" subtitle="polls every 10s">
              {statuses == null && <SkeletonRows rows={4} />}
              <ul className={`flex flex-col gap-2 ${statuses == null ? "hidden" : ""}`}>
                {(statuses ?? []).map((s) => (
                  <li
                    key={s.id}
                    className="flex items-center justify-between text-xs"
                    title={s.lastSeen ? `last seen ${relativeTime(s.lastSeen)}` : "no activity yet"}
                  >
                    <span className="flex items-center gap-2">
                      <span
                        className={`h-2 w-2 rounded-full ${
                          s.status === "running" ? "bg-success" : "bg-neutral-300"
                        }`}
                      />
                      {s.id}
                    </span>
                    <span className="text-neutral-400">
                      {s.status === "running" ? "running" : relativeTime(s.lastSeen)}
                    </span>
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
                    <Tooltip content={<TrendTooltip />} />
                    <Line type="monotone" dataKey="passAt10" stroke="#111111" strokeWidth={2} dot={false} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </Card>

            <Card title="Quality snapshot" subtitle={quality?.branch ? `branch ${quality.branch}` : undefined}>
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
                <Link to="/tests" className="rounded-lg border border-neutral-200 p-3 hover:border-neutral-300">
                  <div className="text-[10px] uppercase tracking-[0.16em] text-neutral-500">Maint.</div>
                  <div className="mt-1 text-lg font-semibold">{quality?.maintainability ?? "—"}</div>
                </Link>
              </div>
            </Card>
          </div>
        </>
      )}

      <Modal
        open={connectOpen}
        title="Connect repository"
        onClose={() => setConnectOpen(false)}
        footer={
          <>
            <button
              className="rounded-lg border border-neutral-200 px-3 py-1.5 text-xs text-neutral-600 hover:bg-neutral-100"
              onClick={() => setConnectOpen(false)}
            >
              Cancel
            </button>
            <button
              className="rounded-lg bg-neutral-900 px-3 py-1.5 text-xs font-semibold text-white hover:bg-neutral-800 disabled:opacity-50"
              disabled={connect.isPending}
              onClick={() =>
                connect.mutate(undefined, {
                  onSuccess: () => {
                    toast("Repositories connected", "success");
                    setConnectOpen(false);
                  },
                })
              }
            >
              {connect.isPending ? "Connecting…" : "Authorize GitHub"}
            </button>
          </>
        }
      >
        <p className="text-xs text-neutral-600">
          DevSLM will import your repositories using the connected GitHub token
          (<code className="rounded bg-neutral-100 px-1">GITHUB_TOKEN=mock</code> in dev). This seeds
          12 sample repositories, 20 pull requests and 10 security events.
        </p>
      </Modal>
    </div>
  );
}
