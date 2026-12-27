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
import { Skeleton, SkeletonChart, SkeletonKpiTile, SkeletonListRow, SkeletonValue } from "../components/Skeleton";
import { QueryError } from "../components/ErrorState";
import { useToast } from "../components/Toast";
import {
  useAgentStatus,
  useConnectRepo,
  useEvalRuns,
  useMetrics,
  usePulls,
  useQualitySummary,
  useRepos,
} from "../api/queries";
import { errorMessage } from "../api/client";
import { useActiveRepo } from "../lib/useActiveRepo";
import { formatMs, formatNumber, formatPercent, relativeTime } from "../lib/format";

const AXIS_TICK = { fontSize: 10, fill: "var(--chart-tick)" } as const;

type TrendPoint = { date: string; passAt10: number; model: string };

function TrendTooltip({ active, payload }: { active?: boolean; payload?: Array<{ payload: TrendPoint }> }) {
  if (!active || !payload?.length) return null;
  const point = payload[0].payload;
  return (
    <div className="rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-[10px] shadow-pop dark:border-slate-800 dark:bg-slate-900">
      <div className="text-slate-400 dark:text-slate-500">{point.date}</div>
      <div className="font-semibold text-slate-900 dark:text-slate-100">pass@10 {formatPercent(point.passAt10, 1)}</div>
      <div className="text-slate-400 dark:text-slate-500">{point.model}</div>
    </div>
  );
}

const QUALITY_TILES: Array<{ label: string; key: "coverage" | "vulnCount" | "complexity" | "maintainability"; to: string; icon: IconName; danger?: boolean }> = [
  { label: "Coverage", key: "coverage", to: "/code", icon: "shield-check" },
  { label: "Vulns", key: "vulnCount", to: "/security", icon: "alert-octagon", danger: true },
  { label: "Complexity", key: "complexity", to: "/code", icon: "layers" },
  { label: "Maint.", key: "maintainability", to: "/code", icon: "gauge" },
];

export default function Dashboard() {
  const navigate = useNavigate();
  const toast = useToast();
  const [connectOpen, setConnectOpen] = useState(false);

  const reposQuery = useRepos();
  const repo = useActiveRepo();
  const metricsQuery = useMetrics();
  const metrics = metricsQuery.data;
  const qualityQuery = useQualitySummary(repo?.fullName);
  const quality = qualityQuery.data;
  const statusesQuery = useAgentStatus();
  const statuses = statusesQuery.data;
  const runsQuery = useEvalRuns();
  const runsData = runsQuery.data;
  const pullsQuery = usePulls(repo?.id, 5);
  const pulls = pullsQuery.data;
  const pullsError = pullsQuery.isError;
  const pullsErr = pullsQuery.error;
  const connect = useConnectRepo();

  const trend: TrendPoint[] = (runsData?.runs ?? [])
    .map((r) => ({
      date: r.createdAt.slice(5, 10),
      passAt10: Number(r.metrics.passAt10),
      model: r.model,
    }))
    .filter((p) => Number.isFinite(p.passAt10))
    .slice(0, 7)
    .reverse();

  const isEmpty = reposQuery.isSuccess && (reposQuery.data?.length ?? 0) === 0;

  return (
    <div className="flex flex-col gap-5">
      <div className="grid grid-cols-4 gap-4">
        {metricsQuery.isPending ? (
          <>
            {Array.from({ length: 4 }).map((_, i) => (
              <SkeletonKpiTile key={i} />
            ))}
          </>
        ) : (
          <>
            <KpiTile label="Repositories" value={metrics ? formatNumber(metrics.repositories) : "—"} to="/code" icon="layers" />
            <KpiTile
              label="PRs reviewed"
              value={metrics ? formatNumber(metrics.prsReviewed) : "—"}
              hint={metrics ? `${formatNumber(metrics.prsTracked)} tracked` : undefined}
              to="/code"
              icon="git-branch"
            />
            <KpiTile
              label="Tests generated"
              value={metrics ? formatNumber(metrics.testsGenerated) : "—"}
              to="/tests"
              icon="flask"
            />
            <KpiTile
              label="Avg latency"
              value={metrics?.avgLatencyMs ? formatMs(metrics.avgLatencyMs) : "—"}
              to="/benchmark"
              icon="gauge"
            />
          </>
        )}
      </div>

      {reposQuery.isError && (
        <Card title="GitHub repositories" icon="git-branch">
          <div className="flex items-center justify-between gap-3 rounded-lg border border-red-200 bg-red-50/70 px-3 py-2 text-xs text-danger dark:border-red-500/30 dark:bg-red-500/10">
            <span>{errorMessage(reposQuery.error)}</span>
            <Button size="xs" variant="secondary" uppercase onClick={() => reposQuery.refetch()}>
              Retry
            </Button>
          </div>
        </Card>
      )}

      {isEmpty ? (
        <Card title="Welcome to DevSLM" icon="sparkles">
          <EmptyState
            title="Connect your first repository"
            hint="Import the GitHub repositories your token can access to start reviewing pull requests, generating tests and scanning code."
            icon="git-branch"
            action={
              <Button variant="primary" size="md" icon="plus" onClick={() => setConnectOpen(true)}>
                Connect GitHub
              </Button>
            }
          />
        </Card>
      ) : reposQuery.isPending ? (
        <>
          <div className="grid grid-cols-3 gap-4">
            <Card title="Recent pull requests" className="col-span-2" icon="git-branch" padded={false}>
              <div className="flex flex-col divide-y divide-slate-100 px-5 py-2 dark:divide-slate-800" role="status" aria-label="Loading">
                <span className="sr-only">Loading…</span>
                {Array.from({ length: 5 }).map((_, i) => (
                  <SkeletonListRow key={i} />
                ))}
              </div>
            </Card>
            <Card title="Agents" subtitle="real runs · polls every 10s" icon="bot">
              <div className="flex flex-col gap-2.5" role="status" aria-label="Loading">
                <span className="sr-only">Loading…</span>
                {Array.from({ length: 4 }).map((_, i) => (
                  <div key={i} className="flex items-center justify-between">
                    <Skeleton className="h-3.5 w-24" />
                    <Skeleton className="h-3.5 w-12" />
                  </div>
                ))}
              </div>
            </Card>
          </div>
          <div className="grid grid-cols-3 gap-4">
            <Card title="Pass@10 trend" subtitle="latest measured runs" className="col-span-2" icon="chart">
              <SkeletonChart />
            </Card>
            <Card title="Quality snapshot" icon="shield-check">
              <div className="grid grid-cols-2 gap-3">
                {Array.from({ length: 4 }).map((_, i) => (
                  <div key={i} className="rounded-xl border border-slate-200 bg-slate-50/60 p-3 dark:border-slate-800 dark:bg-slate-900/40">
                    <Skeleton className="h-3 w-16" />
                    <Skeleton className="mt-2.5 h-6 w-14" />
                  </div>
                ))}
              </div>
            </Card>
          </div>
        </>
      ) : (
        reposQuery.isSuccess && (
          <>
            <div className="grid grid-cols-3 gap-4">
              <Card
                title="Recent pull requests"
                subtitle={repo?.fullName ?? "—"}
                className="col-span-2"
                icon="git-branch"
                padded={false}
                actions={<Pill label={pulls ? `${pulls.length} shown` : "…"} />}
              >
                <div className="px-5 py-2">
                  {pulls == null && !pullsError && (
                    <div className="divide-y divide-slate-100 dark:divide-slate-800" role="status" aria-label="Loading">
                      <span className="sr-only">Loading…</span>
                      {Array.from({ length: 5 }).map((_, i) => (
                        <SkeletonListRow key={i} />
                      ))}
                    </div>
                  )}
                  {pullsError && (
                    <div className="py-3">
                      <QueryError error={pullsErr} onRetry={() => void pullsQuery.refetch()} title="Couldn't load pull requests" />
                    </div>
                  )}
                  <ul className={`divide-y divide-slate-100 dark:divide-slate-800 ${pulls == null ? "hidden" : ""}`}>
                    {(pulls ?? []).map((pr) => (
                      <li key={pr.id} className="flex items-center justify-between gap-3">
                        <button
                          className="group flex min-w-0 flex-1 items-center gap-3 py-2.5 text-left"
                          onClick={() => navigate("/code", { state: { pr: pr.number } })}
                        >
                          <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-slate-100 text-slate-500 group-hover:bg-slate-50 group-hover:text-slate-900 dark:bg-slate-800 dark:text-slate-400 dark:group-hover:bg-slate-500/10 dark:group-hover:text-slate-400">
                            <Icon name="git-branch" size={15} />
                          </span>
                          <span className="min-w-0">
                            <span className="block truncate text-sm font-medium text-slate-800 group-hover:text-slate-700 dark:text-slate-200 dark:group-hover:text-slate-300">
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
                    {pulls != null && !pulls.length && !pullsError && (
                      <li>
                        <EmptyState
                          title="No pull requests in this repo"
                          hint="Use Code Analysis in file mode to review a file directly."
                          icon="git-branch"
                        />
                      </li>
                    )}
                  </ul>
                </div>
              </Card>

              <Card title="Agents" subtitle="real runs · polls every 10s" icon="bot">
                {statusesQuery.isError ? (
                  <QueryError error={statusesQuery.error} onRetry={() => void statusesQuery.refetch()} title="Couldn't load agent status" />
                ) : (
                  statuses == null && (
                    <div className="flex flex-col gap-2.5" role="status" aria-label="Loading">
                      <span className="sr-only">Loading…</span>
                      {Array.from({ length: 4 }).map((_, i) => (
                        <div key={i} className="flex items-center justify-between">
                          <Skeleton className="h-3.5 w-24" />
                          <Skeleton className="h-3.5 w-12" />
                        </div>
                      ))}
                    </div>
                  )
                )}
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
                            s.status === "running" ? "bg-success" : "bg-slate-300"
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
              <Card title="Pass@10 trend" subtitle="latest measured runs" className="col-span-2" icon="chart">
                {runsQuery.isError ? (
                  <QueryError error={runsQuery.error} onRetry={() => void runsQuery.refetch()} title="Couldn't load the trend" />
                ) : runsQuery.isPending ? (
                  <SkeletonChart />
                ) : trend.length ? (
                  <div className="h-48">
                    <ResponsiveContainer width="100%" height="100%">
                      <LineChart data={trend} margin={{ top: 4, right: 8, left: -18, bottom: 0 }}>
                        <XAxis dataKey="date" tick={AXIS_TICK} stroke="var(--chart-grid)" tickLine={false} axisLine={false} />
                        <YAxis domain={[0, 1]} tick={AXIS_TICK} stroke="var(--chart-grid)" tickLine={false} axisLine={false} />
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
                ) : (
                  <EmptyState
                    title="No measured runs yet"
                    hint="Run an evaluation against this repository to populate the trend."
                    icon="chart"
                    action={
                      <Link to="/benchmark">
                        <Button size="sm" variant="secondary" uppercase icon="play">
                          Go to Benchmark
                        </Button>
                      </Link>
                    }
                  />
                )}
              </Card>

              <Card title="Quality snapshot" subtitle={quality?.branch ? `branch ${quality.branch}` : repo?.defaultBranch} icon="shield-check">
                {qualityQuery.isError && (
                  <div className="mb-3">
                    <QueryError error={qualityQuery.error} onRetry={() => void qualityQuery.refetch()} title="Couldn't load quality data" />
                  </div>
                )}
                <div className="grid grid-cols-2 gap-3 text-sm">
                  {QUALITY_TILES.map((t) => {
                    const raw = quality ? quality[t.key] : null;
                    const value =
                      t.key === "coverage"
                        ? quality?.measured && quality.coverage != null
                          ? formatPercent(quality.coverage)
                          : "—"
                        : t.key === "maintainability"
                          ? (quality?.maintainability ?? "—")
                          : t.key === "complexity"
                            ? (raw ?? "—")
                            : (raw ?? 0);
                    return (
                      qualityQuery.isPending ? (
                        <div key={t.label} className="rounded-xl border border-slate-200 bg-slate-50/60 p-3 dark:border-slate-800 dark:bg-slate-900/40">
                          <div className="flex items-center gap-1.5">
                            <Icon name={t.icon} size={12} className="text-slate-400 dark:text-slate-500" />
                            <span className="text-[10px] font-medium uppercase tracking-[0.14em] text-slate-500 dark:text-slate-400">{t.label}</span>
                          </div>
                          <SkeletonValue className="mt-2 h-6 w-14" />
                        </div>
                      ) : (
                      <Link
                        key={t.label}
                        to={t.to}
                        className="group rounded-xl border border-slate-200 bg-slate-50/60 p-3 hover:border-slate-300 hover:bg-slate-50/50 dark:border-slate-800 dark:bg-slate-900/40 dark:hover:border-slate-500/40 dark:hover:bg-slate-500/10"
                      >
                        <div className="flex items-center gap-1.5 text-[10px] font-medium uppercase tracking-[0.14em] text-slate-500 dark:text-slate-400">
                          <Icon name={t.icon} size={12} className="text-slate-400 group-hover:text-slate-500 dark:text-slate-500" />
                          {t.label}
                        </div>
                        <div className={`mt-1 text-lg font-semibold tabular-nums ${t.danger ? "text-danger" : "text-slate-900 dark:text-slate-100"}`}>
                          {value}
                        </div>
                      </Link>
                      ));
                  })}
                </div>
              </Card>
            </div>
          </>
        )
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
                  onSuccess: (res) => {
                    toast(`${res.repos} repositories imported`, "success");
                    setConnectOpen(false);
                  },
                  onError: (err) => toast(errorMessage(err), "error"),
                })
              }
            >
              {connect.isPending ? "Importing…" : "Import from GitHub"}
            </Button>
          </>
        }
      >
        <p className="text-xs leading-relaxed text-slate-600 dark:text-slate-300">
          DevSLM imports the repositories your configured GitHub token can access. No sample
          repositories or pull requests are created. A repository the token cannot read will
          surface GitHub&apos;s real error on the relevant screen.
        </p>
      </Modal>
    </div>
  );
}
