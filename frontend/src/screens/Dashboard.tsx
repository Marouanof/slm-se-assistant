import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Button } from "../components/Button";
import { Card } from "../components/Card";
import { EmptyState } from "../components/EmptyState";
import { Icon } from "../components/Icon";
import type { IconName } from "../components/Icon";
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

const AXIS_TICK = { fontSize: 10, fill: "var(--chart-tick)" } as const;

function TrendTooltip({ active, payload }: { active?: boolean; payload?: Array<{ payload: { date: string; passAt10: number; model: string } }> }) {
  if (!active || !payload?.length) return null;
  const point = payload[0].payload;
  return (
    <div className="rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-[10px] shadow-pop dark:border-slate-800 dark:bg-slate-900">
      <div className="text-slate-400 dark:text-slate-500">{point.date}</div>
      <div className="font-semibold text-slate-900 dark:text-slate-100">pass@10 {(point.passAt10 * 100).toFixed(1)}%</div>
      <div className="text-slate-400 dark:text-slate-500">{point.model}</div>
    </div>
  );
}

const QUALITY_TILES: Array<{ label: string; key: string; to: string; icon: IconName; danger?: boolean }> = [
  { label: "Coverage", key: "coverage", to: "/code", icon: "shield-check" },
  { label: "Vulns", key: "vulnCount", to: "/code", icon: "alert-octagon", danger: true },
  { label: "Complexity", key: "complexity", to: "/code", icon: "layers" },
  { label: "Maint.", key: "maintainability", to: "/tests", icon: "gauge" },
];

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
        <KpiTile label="Repositories" value={formatNumber(metrics?.repositories ?? 0)} to="/code" icon="layers" />
        <KpiTile label="PRs reviewed" value={formatNumber(metrics?.prsReviewed ?? 0)} to="/code" icon="git-branch" />
        <KpiTile
          label="Tests generated"
          value={formatNumber(metrics?.testsGenerated ?? 0)}
          to="/tests"
          icon="flask"
          accent="success"
        />
        <KpiTile
          label="Avg latency"
          value={metrics?.avgLatencyMs ? formatMs(metrics.avgLatencyMs) : "—"}
          to="/evaluation"
          icon="gauge"
          accent="slate"
        />
      </div>

      {isEmpty ? (
        <Card title="Welcome to DevSLM" icon="sparkles">
          <EmptyState
            title="Connect your first repository"
            hint="Import a GitHub repo to start reviewing pull requests, generating tests and fine-tuning models."
            icon="git-branch"
            action={
              <Button variant="primary" size="md" icon="plus" onClick={() => setConnectOpen(true)}>
                Connect GitHub
              </Button>
            }
          />
        </Card>
      ) : (
        <>
          <div className="grid grid-cols-3 gap-4">
            <Card
              title="Recent pull requests"
              subtitle={repo?.fullName ?? "—"}
              className="col-span-2"
              icon="git-branch"
              padded={false}
              actions={<Pill label={`${pulls?.length ?? 0} open`} />}
            >
              <div className="px-5 py-2">
                {pulls == null && <SkeletonRows rows={5} />}
                <ul className={`divide-y divide-slate-100 dark:divide-slate-800 ${pulls == null ? "hidden" : ""}`}>
                  {(pulls ?? []).map((pr) => (
                    <li key={pr.id} className="flex items-center justify-between gap-3">
                      <button
                        className="group flex min-w-0 flex-1 items-center gap-3 py-2.5 text-left"
                        onClick={() => navigate("/code", { state: { pr: `#${pr.number}`, repoId: repo?.id } })}
                      >
                        <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-slate-100 text-slate-500 group-hover:bg-brand-50 group-hover:text-brand-600 dark:bg-slate-800 dark:text-slate-400 dark:group-hover:bg-brand-500/10 dark:group-hover:text-brand-400">
                          <Icon name="git-branch" size={15} />
                        </span>
                        <span className="min-w-0">
                          <span className="block truncate text-sm font-medium text-slate-800 group-hover:text-brand-700 dark:text-slate-200 dark:group-hover:text-brand-300">
                            {pr.title}
                          </span>
                          <span className="block truncate text-xs text-slate-400 dark:text-slate-500">
                            {repo?.fullName} · #{pr.number} · {pr.author} · +{pr.additions}/-{pr.deletions}
                          </span>
                        </span>
                      </button>
                      <Pill label={pr.severity} tone={pr.severity} />
                    </li>
                  ))}
                  {pulls != null && !pulls.length && (
                    <li>
                      <EmptyState title="No pull requests in this repo" icon="git-branch" />
                    </li>
                  )}
                </ul>
              </div>
            </Card>

            <Card title="Agents" subtitle="polls every 10s" icon="bot">
              {statuses == null && <SkeletonRows rows={4} />}
              <ul className={`flex flex-col gap-1 ${statuses == null ? "hidden" : ""}`}>
                {(statuses ?? []).map((s) => (
                  <li
                    key={s.id}
                    className="flex items-center justify-between rounded-lg px-2 py-1.5 text-xs hover:bg-slate-50 dark:hover:bg-slate-800/60"
                    title={s.lastSeen ? `last seen ${relativeTime(s.lastSeen)}` : "no activity yet"}
                  >
                    <span className="flex items-center gap-2 font-medium text-slate-700 dark:text-slate-300">
                      <span
                        className={`h-2 w-2 rounded-full ${
                          s.status === "running" ? "bg-success shadow-[0_0_0_3px_rgba(16,185,129,0.15)]" : "bg-slate-300"
                        }`}
                      />
                      {s.id}
                    </span>
                    <span className={s.status === "running" ? "text-success" : "text-slate-400 dark:text-slate-500"}>
                      {s.status === "running" ? "running" : relativeTime(s.lastSeen)}
                    </span>
                  </li>
                ))}
              </ul>
            </Card>
          </div>

          <div className="grid grid-cols-3 gap-4">
            <Card title="Pass@10 trend" subtitle="last 7 runs" className="col-span-2" icon="chart">
              <div className="h-48">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={trend} margin={{ top: 4, right: 8, left: -18, bottom: 0 }}>
                    <XAxis dataKey="date" tick={AXIS_TICK} stroke="var(--chart-grid)" tickLine={false} axisLine={false} />
                    <YAxis domain={[0.6, 0.95]} tick={AXIS_TICK} stroke="var(--chart-grid)" tickLine={false} axisLine={false} />
                    <Tooltip content={<TrendTooltip />} cursor={{ stroke: "var(--chart-cursor)" }} />
                    <Line
                      type="monotone"
                      dataKey="passAt10"
                      stroke="var(--chart-brand)"
                      strokeWidth={2}
                      dot={{ r: 2, fill: "var(--chart-brand)", strokeWidth: 0 }}
                      activeDot={{ r: 4 }}
                    />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </Card>

            <Card title="Quality snapshot" subtitle={quality?.branch ? `branch ${quality.branch}` : undefined} icon="shield-check">
              <div className="grid grid-cols-2 gap-3 text-sm">
                {QUALITY_TILES.map((t) => {
                  const raw = quality ? (quality as unknown as Record<string, number | string>)[t.key] : undefined;
                  const value =
                    t.key === "coverage" ? `${Math.round((quality?.coverage ?? 0) * 100)}%` : (raw ?? 0);
                  return (
                    <Link
                      key={t.label}
                      to={t.to}
                      className="group rounded-xl border border-slate-200 bg-slate-50/60 p-3 hover:border-brand-300 hover:bg-brand-50/50 dark:border-slate-800 dark:bg-slate-900/40 dark:hover:border-brand-500/40 dark:hover:bg-brand-500/10"
                    >
                      <div className="flex items-center gap-1.5 text-[10px] font-medium uppercase tracking-[0.14em] text-slate-500 dark:text-slate-400">
                        <Icon name={t.icon} size={12} className="text-slate-400 group-hover:text-brand-500 dark:text-slate-500" />
                        {t.label}
                      </div>
                      <div className={`mt-1 text-lg font-semibold tabular-nums ${t.danger ? "text-danger" : "text-slate-900 dark:text-slate-100"}`}>
                        {t.key === "maintainability" ? (quality?.maintainability ?? "—") : value}
                      </div>
                    </Link>
                  );
                })}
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
            <Button variant="secondary" size="md" onClick={() => setConnectOpen(false)}>
              Cancel
            </Button>
            <Button
              variant="primary"
              size="md"
              icon="plus"
              loading={connect.isPending}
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
            </Button>
          </>
        }
      >
        <p className="text-xs leading-relaxed text-slate-600 dark:text-slate-300">
          DevSLM will import your repositories using the connected GitHub token
          (<code className="rounded bg-slate-100 px-1 py-0.5 font-mono text-[11px] text-slate-700 dark:bg-slate-800 dark:text-slate-300">GITHUB_TOKEN=mock</code>{" "}
          in dev). This seeds 12 sample repositories, 20 pull requests and 10 security events.
        </p>
      </Modal>
    </div>
  );
}
