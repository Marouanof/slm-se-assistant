import { useMemo, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Button } from "../components/Button";
import { Card } from "../components/Card";
import { EmptyState } from "../components/EmptyState";
import { QueryError } from "../components/ErrorState";
import { Icon } from "../components/Icon";
import type { IconName } from "../components/Icon";
import { Modal } from "../components/Modal";
import { PageHeader } from "../components/PageHeader";
import { Pill } from "../components/Pill";
import { Skeleton, SkeletonListRow } from "../components/Skeleton";
import { Stat } from "../components/Stat";
import { useToast } from "../components/Toast";
import {
  useAgentStatus,
  useAgents,
  useConnectRepo,
  useDashboard,
  useGithubStatus,
  useHealth,
  useRepos,
  useRuntimeProfile,
  useSystemStatus,
} from "../api/queries";
import { errorMessage } from "../api/client";
import type { ActivityCategory } from "../api/types";
import { useActiveRepo } from "../lib/useActiveRepo";
import { formatNumber, relativeTime } from "../lib/format";
import { useAppStore } from "../store/useAppStore";

type FilterValue = "all" | ActivityCategory;

const CATEGORY_META: Record<ActivityCategory, { label: string; icon: IconName; chip: string }> = {
  agents: {
    label: "Agents",
    icon: "bot",
    chip: "border-alav/25 bg-alav/10 text-alav",
  },
  testing: {
    label: "Testing",
    icon: "flask",
    chip: "border-ayellow/25 bg-ayellow/10 text-ayellow",
  },
  code_analysis: {
    label: "Analysis",
    icon: "code",
    chip: "border-amint/25 bg-amint/10 text-amint",
  },
  security: {
    label: "Security",
    icon: "shield",
    chip: "border-apink/25 bg-apink/10 text-apink",
  },
  devops: {
    label: "DevOps",
    icon: "rocket",
    chip: "border-line bg-raised text-slate-300",
  },
};

const ACTIVITY_FILTERS: Array<{ id: FilterValue; label: string }> = [
  { id: "all", label: "All" },
  { id: "agents", label: "Agents" },
  { id: "testing", label: "Testing" },
  { id: "code_analysis", label: "Analysis" },
  { id: "security", label: "Security" },
  { id: "devops", label: "DevOps" },
];

function statusTone(status: string): string {
  switch (status.toLowerCase()) {
    case "done":
    case "success":
    case "passed":
    case "deployed":
    case "completed":
    case "approved":
      return "success";
    case "running":
    case "in_progress":
    case "queued":
    case "warning":
    case "stopped":
    case "interrupted":
      return "warning";
    case "error":
    case "failed":
    case "failure":
    case "blocked":
    case "critical":
    case "denied":
    case "cancelled":
      return "danger";
    default:
      return "info";
  }
}

type Tone = "success" | "warning" | "danger" | "info";

/** Map the two real agent signals (live status + latest run outcome) onto the
 *  four states the spec asks for: Idle, Running, Completed, Failed. */
function agentState(status: string, lastStatus: string | null): {
  label: "idle" | "running" | "completed" | "failed";
  tone: Tone;
  dot: string;
} {
  if (status === "running") return { label: "running", tone: "warning", dot: "bg-warn" };
  if (lastStatus === "done") return { label: "completed", tone: "success", dot: "bg-success" };
  if (lastStatus === "error" || lastStatus === "failed")
    return { label: "failed", tone: "danger", dot: "bg-danger" };
  return { label: "idle", tone: "info", dot: "bg-press" };
}

function coverageTone(value: number | null): Tone {
  if (value == null) return "info";
  if (value >= 0.8) return "success";
  if (value >= 0.5) return "warning";
  return "danger";
}

function gradeTone(grade: string): Tone {
  switch (grade) {
    case "A":
    case "B":
      return "success";
    case "C":
      return "warning";
    case "D":
      return "danger";
    default:
      return "info";
  }
}

const TONE_TEXT: Record<Tone, string> = {
  success: "text-success",
  warning: "text-warn",
  danger: "text-danger",
  info: "text-fg",
};

function QualityMetric({
  label,
  value,
  hint,
  tone = "info",
}: {
  label: string;
  value: string;
  hint: string;
  tone?: Tone;
}) {
  return (
    <div className="flex flex-col gap-2 rounded-xl border border-line bg-raised/40 px-4 py-3.5">
      <span className="text-[11px] font-medium uppercase tracking-[0.06em] text-slate-500">
        {label}
      </span>
      <span
        className={`text-3xl font-bold leading-none tracking-[-0.03em] tabular-nums ${TONE_TEXT[tone]}`}
      >
        {value}
      </span>
      <span className="text-[11px] text-slate-500">{hint}</span>
    </div>
  );
}

function StatusRow({
  icon,
  label,
  value,
  meta,
  tone,
  badge,
  action,
}: {
  icon: IconName;
  label: string;
  value: string;
  meta?: string;
  tone: "success" | "warning" | "danger" | "info";
  badge: string;
  action?: React.ReactNode;
}) {
  return (
    <div className="flex items-center justify-between gap-3 py-3">
      <div className="flex min-w-0 items-center gap-3">
        <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-line bg-raised text-slate-400">
          <Icon name={icon} size={15} />
        </span>
        <div className="min-w-0">
          <div className="text-[11px] font-medium uppercase tracking-[0.06em] text-slate-500">
            {label}
          </div>
          <div className="truncate text-xs font-medium text-slate-200" title={value}>
            {value}
          </div>
          {meta && (
            <div className="truncate text-[11px] text-slate-500" title={meta}>
              {meta}
            </div>
          )}
        </div>
      </div>
      <div className="flex shrink-0 items-center gap-2">
        {action}
        <Pill label={badge} tone={tone} />
      </div>
    </div>
  );
}

export default function Dashboard() {
  const navigate = useNavigate();
  const toast = useToast();
  const setSelectedAgent = useAppStore((s) => s.setSelectedAgent);
  const [connectOpen, setConnectOpen] = useState(false);
  const [filter, setFilter] = useState<FilterValue>("all");

  const reposQuery = useRepos();
  const repo = useActiveRepo();
  const dashboardQuery = useDashboard(25);
  const agentsQuery = useAgents();
  const statusesQuery = useAgentStatus();
  const healthQuery = useHealth();
  const systemQuery = useSystemStatus();
  const runtimeQuery = useRuntimeProfile();
  const githubQuery = useGithubStatus();
  const connect = useConnectRepo();

  const stats = dashboardQuery.data?.stats;
  const quality = dashboardQuery.data?.quality;
  const activity = dashboardQuery.data?.recentActivity ?? [];

  const filteredActivity = useMemo(
    () => (filter === "all" ? activity : activity.filter((item) => item.category === filter)),
    [activity, filter],
  );

  const agentDirectory = useMemo(() => {
    const names = new Map((agentsQuery.data ?? []).map((a) => [a.id, a]));
    return (statusesQuery.data ?? []).map((s) => ({
      ...s,
      name: names.get(s.id)?.name ?? s.id,
      description: names.get(s.id)?.description ?? "",
    }));
  }, [agentsQuery.data, statusesQuery.data]);

  const runningCount = agentDirectory.filter((a) => a.status === "running").length;
  const isNoRepos = reposQuery.isSuccess && (reposQuery.data?.length ?? 0) === 0;

  // Derived System Status states from real endpoints.
  const backendHealthy = healthQuery.isSuccess && healthQuery.data?.status === "ok";
  const backendPending = healthQuery.isPending;

  const modelReachable =
    (systemQuery.data?.inference.reachable ?? false) || (runtimeQuery.data?.available ?? false);
  const modelPending = systemQuery.isPending && runtimeQuery.isPending;
  const activeModel =
    runtimeQuery.data?.defaultModel || systemQuery.data?.inference.defaultModel || "—";
  const modelMeta = runtimeQuery.data?.available
    ? [
        runtimeQuery.data.quantization,
        runtimeQuery.data.numCtx ? `${formatNumber(runtimeQuery.data.numCtx)} ctx` : "",
      ]
        .filter(Boolean)
        .join(" · ")
    : modelReachable
      ? "Gateway reachable"
      : "Gateway unreachable";

  const githubConnected =
    githubQuery.data?.connected ?? systemQuery.data?.github.connected ?? false;
  const githubPending = githubQuery.isPending && systemQuery.isPending;
  const githubSource = githubQuery.data?.source ?? systemQuery.data?.github.source ?? "none";
  const githubValue = githubConnected
    ? githubQuery.data?.login
      ? `@${githubQuery.data.login}`
      : "GitHub connected"
    : "Not connected";
  const githubMeta = githubConnected
    ? `via ${githubSource}`
    : "Configure a token in Settings";

  const isGithubDisconnected = !githubPending && !githubConnected;
  const isConnectedNoRepos = !githubPending && githubConnected && isNoRepos;

  const isRefreshing =
    dashboardQuery.isFetching ||
    reposQuery.isFetching ||
    statusesQuery.isFetching ||
    systemQuery.isFetching ||
    githubQuery.isFetching;

  const refreshAll = () => {
    void Promise.all([
      dashboardQuery.refetch(),
      reposQuery.refetch(),
      agentsQuery.refetch(),
      statusesQuery.refetch(),
      healthQuery.refetch(),
      systemQuery.refetch(),
      runtimeQuery.refetch(),
      githubQuery.refetch(),
    ]);
  };

  return (
    <div className="flex flex-col gap-6 lg:gap-8">
      <PageHeader
        title="Dashboard"
        description="Workspace health at a glance — delivery quality, agent activity and system status for the active repository."
        actions={
          <Button
            variant="secondary"
            size="sm"
            icon="refresh"
            loading={isRefreshing}
            disabled={isRefreshing}
            onClick={refreshAll}
          >
            Refresh
          </Button>
        }
      />

      {/* 1. Statistics — one compact strip of real aggregated metrics */}
      <section aria-label="Statistics">
        {dashboardQuery.isError ? (
          <Card title="Statistics" icon="chart">
            <QueryError
              error={dashboardQuery.error}
              onRetry={() => void dashboardQuery.refetch()}
              title="Couldn't load platform metrics"
            />
          </Card>
        ) : dashboardQuery.isPending ? (
          <div className="grid grid-cols-1 gap-px overflow-hidden rounded-[14px] border border-line bg-line sm:grid-cols-2 lg:grid-cols-3">
            {Array.from({ length: 6 }).map((_, i) => (
              <div key={i} className="bg-surface px-4 py-3.5">
                <Skeleton className="h-3 w-20" />
                <Skeleton className="mt-2.5 h-6 w-14" />
              </div>
            ))}
          </div>
        ) : (
          <div className="grid grid-cols-1 gap-px overflow-hidden rounded-[14px] border border-line bg-line sm:grid-cols-2 lg:grid-cols-3">
            <Link to="/code" className="block bg-surface transition-colors hover:bg-hover/60">
              <Stat
                label="Connected repositories"
                value={stats ? formatNumber(stats.repositories) : "—"}
                hint={stats ? `${formatNumber(stats.threatsBlocked)} blocked` : undefined}
              />
            </Link>
            <Stat
              className="bg-surface"
              label="Code reviews"
              value={stats ? formatNumber(stats.codeReviews) : "—"}
              hint="total runs"
            />
            <Stat
              className="bg-surface"
              label="Tests generated"
              value={stats ? formatNumber(stats.testsGenerated) : "—"}
              hint={
                stats
                  ? `${formatNumber(stats.testSuites)} ${stats.testSuites === 1 ? "suite" : "suites"}`
                  : undefined
              }
            />
            <Stat
              className="bg-surface"
              label="Issues detected"
              value={stats ? formatNumber(stats.issuesDetected) : "—"}
              hint={
                stats
                  ? stats.criticalIssues > 0
                    ? `${formatNumber(stats.criticalIssues)} critical`
                    : "no critical"
                  : undefined
              }
              tone={stats && stats.criticalIssues > 0 ? "warn" : "default"}
            />
            <Stat
              className="bg-surface"
              label="Successful test runs"
              value={stats ? formatNumber(stats.successfulTestRuns) : "—"}
              hint={
                stats
                  ? `${formatNumber(stats.testRuns)} ${stats.testRuns === 1 ? "run" : "runs"}`
                  : undefined
              }
            />
            <Stat
              className="bg-surface"
              label="Avg inference latency"
              value={stats && stats.avgLatencyMs > 0 ? formatNumber(stats.avgLatencyMs) : "—"}
              hint="ms per call"
            />
          </div>
        )}
      </section>

      {isGithubDisconnected && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-[14px] border border-dashed border-white/15 bg-surface px-5 py-3.5">
          <div className="flex items-center gap-3">
            <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-warn/25 bg-warn/10 text-warn">
              <Icon name="github" size={16} />
            </span>
            <div>
              <div className="text-sm font-medium text-fg">GitHub is not connected</div>
              <div className="text-xs text-slate-400">
                Connect your GitHub account in Settings to import repositories, review code, generate tests, and scan.
              </div>
            </div>
          </div>
          <Button variant="primary" size="sm" icon="settings" onClick={() => navigate("/settings")}>
            Connect GitHub
          </Button>
        </div>
      )}

      {isConnectedNoRepos && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-[14px] border border-dashed border-white/15 bg-surface px-5 py-3.5">
          <div className="flex items-center gap-3">
            <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-alav/25 bg-alav/10 text-alav">
              <Icon name="git-branch" size={16} />
            </span>
            <div>
              <div className="text-sm font-medium text-fg">No repositories found</div>
              <div className="text-xs text-slate-400">
                {githubQuery.data?.login
                  ? `Connected to @${githubQuery.data.login}, but no accessible repositories were found.`
                  : "Your GitHub account is connected, but no accessible repositories were found."}
              </div>
            </div>
          </div>
          <Button variant="secondary" size="sm" icon="refresh" onClick={() => setConnectOpen(true)}>
            Import repositories
          </Button>
        </div>
      )}

      {/* 2. Agents (primary) + 4. System Status (sticky rail) */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12 lg:items-start">
        <Card
          title="Agents"
          subtitle={
            statusesQuery.isPending
              ? "Specialized agents & live status"
              : runningCount > 0
                ? `${runningCount} active · ${agentDirectory.length} specialized agents`
                : `${agentDirectory.length} specialized agents · all idle`
          }
          icon="bot"
          className="flex h-full flex-col lg:col-span-8"
          bodyClassName="flex flex-1 flex-col p-4"
          padded={false}
          actions={
            <Link
              to="/agents"
              className="inline-flex items-center gap-1 rounded-lg border border-line bg-raised px-2.5 py-1 text-[11px] font-medium text-slate-300 transition-colors hover:border-white/20 hover:bg-hover hover:text-fg"
            >
              Open Agents
              <Icon name="arrow-up-right" size={12} />
            </Link>
          }
        >
          {statusesQuery.isError ? (
            <div className="my-auto py-2">
              <QueryError
                error={statusesQuery.error}
                onRetry={() => void statusesQuery.refetch()}
                title="Couldn't load agent status"
              />
            </div>
          ) : statusesQuery.isPending ? (
            <div className="grid flex-1 grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-3" role="status" aria-label="Loading">
              <span className="sr-only">Loading agents…</span>
              {Array.from({ length: 6 }).map((_, i) => (
                <div
                  key={i}
                  className="flex flex-col justify-between gap-4 rounded-xl border border-line bg-raised/50 p-3.5"
                >
                  <div className="flex items-center justify-between gap-2">
                    <Skeleton className="h-4 w-24" />
                    <Skeleton className="h-5 w-12 rounded-full" />
                  </div>
                  <Skeleton className="h-3 w-3/4" />
                </div>
              ))}
            </div>
          ) : agentDirectory.length === 0 ? (
            <div className="my-auto">
              <EmptyState
                title="No agents registered"
                hint="Agents appear once the backend registry loads."
                icon="bot"
              />
            </div>
          ) : (
            <div className="grid flex-1 grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-3">
              {agentDirectory.map((agent) => {
                const state = agentState(agent.status, agent.lastStatus);
                return (
                  <button
                    key={agent.id}
                    type="button"
                    onClick={() => {
                      setSelectedAgent(agent.id);
                      navigate("/agents");
                    }}
                    className="group flex h-full flex-col justify-between gap-3 rounded-xl border border-line bg-raised/40 p-3.5 text-left transition-colors hover:border-white/20 hover:bg-hover/70"
                  >
                    <div className="flex items-start justify-between gap-2">
                      <div className="flex min-w-0 items-center gap-2">
                        <span
                          className={`h-2 w-2 shrink-0 rounded-full ${state.dot} ${
                            state.label === "running" ? "animate-pulse" : ""
                          }`}
                        />
                        <span className="truncate text-sm font-medium text-slate-100 group-hover:text-fg">
                          {agent.name}
                        </span>
                      </div>
                      <Pill label={state.label} tone={state.tone} />
                    </div>

                    <div className="flex flex-col gap-2">
                      {agent.description && (
                        <p className="line-clamp-2 text-xs leading-relaxed text-slate-400">
                          {agent.description}
                        </p>
                      )}
                      <div className="flex items-center justify-between gap-2 text-[11px] text-slate-500">
                        <span className="truncate font-mono">
                          {agent.lastSeen ? relativeTime(agent.lastSeen) : "no runs yet"}
                        </span>
                        <Icon
                          name="arrow-up-right"
                          size={12}
                          className="shrink-0 text-slate-500 transition-transform group-hover:-translate-y-0.5 group-hover:translate-x-0.5 group-hover:text-slate-300"
                        />
                      </div>
                    </div>
                  </button>
                );
              })}
            </div>
          )}
        </Card>

        <Card
          title="System Status"
          subtitle="Repository, backend, runtime & GitHub"
          icon="monitor"
          className="flex h-full flex-col lg:sticky lg:top-0 lg:col-span-4 lg:self-start"
          bodyClassName="flex flex-1 flex-col justify-between divide-y divide-line px-5 py-1"
          padded={false}
          actions={
            <Link
              to="/settings"
              aria-label="Open settings"
              className="inline-flex items-center gap-1 rounded-lg border border-line bg-raised px-2.5 py-1 text-[11px] font-medium text-slate-300 transition-colors hover:border-white/20 hover:bg-hover hover:text-fg"
            >
              Settings
              <Icon name="arrow-up-right" size={12} />
            </Link>
          }
        >
          <StatusRow
            icon="git-branch"
            label="Active repository"
            value={
              reposQuery.isPending
                ? "Loading…"
                : repo
                  ? repo.fullName
                  : isConnectedNoRepos
                    ? "No repositories"
                    : "None selected"
            }
            meta={
              repo
                ? `${repo.defaultBranch}${repo.private ? " · private" : " · public"}`
                : reposQuery.isError
                  ? "Failed to load repositories"
                  : isConnectedNoRepos
                    ? "No accessible repos in connected account"
                    : isGithubDisconnected
                      ? "Connect GitHub in Settings"
                      : "Checking repository access"
            }
            tone={
              reposQuery.isPending
                ? "info"
                : repo
                  ? "success"
                  : reposQuery.isError
                    ? "danger"
                    : isConnectedNoRepos
                      ? "info"
                      : "warning"
            }
            badge={
              reposQuery.isPending
                ? "…"
                : repo
                  ? "active"
                  : reposQuery.isError
                    ? "error"
                    : isConnectedNoRepos
                      ? "empty"
                      : "none"
            }
            action={
              isConnectedNoRepos ? (
                <Button size="xs" variant="secondary" onClick={() => setConnectOpen(true)}>
                  Import
                </Button>
              ) : undefined
            }
          />

          <StatusRow
            icon="layers"
            label="Backend"
            value={backendPending ? "Checking…" : backendHealthy ? "API responding" : "API unreachable"}
            meta={backendHealthy ? "/api/health · ok" : "Check backend service"}
            tone={backendPending ? "info" : backendHealthy ? "success" : "danger"}
            badge={backendPending ? "…" : backendHealthy ? "healthy" : "offline"}
          />

          <StatusRow
            icon="cpu"
            label="Model runtime"
            value={modelPending ? "Checking…" : activeModel}
            meta={modelPending ? "Checking inference gateway" : modelMeta}
            tone={modelPending ? "info" : modelReachable ? "success" : "danger"}
            badge={modelPending ? "…" : modelReachable ? "online" : "offline"}
          />

          <StatusRow
            icon="github"
            label="GitHub"
            value={githubPending ? "Checking…" : githubValue}
            meta={githubPending ? "Checking token status" : githubMeta}
            tone={githubPending ? "info" : githubConnected ? "success" : "warning"}
            badge={githubPending ? "…" : githubConnected ? "connected" : "disconnected"}
          />
        </Card>
      </div>

      {/* 4. Quality Overview — platform-wide, from persisted measurements */}
      <Card
        title="Quality Overview"
        subtitle="Coverage, vulnerabilities, complexity & maintainability"
        icon="gauge"
      >
        {dashboardQuery.isError ? (
          <QueryError
            error={dashboardQuery.error}
            onRetry={() => void dashboardQuery.refetch()}
            title="Couldn't load quality overview"
          />
        ) : dashboardQuery.isPending ? (
          <div className="grid grid-cols-2 gap-4 lg:grid-cols-4" role="status" aria-label="Loading">
            <span className="sr-only">Loading quality overview…</span>
            {Array.from({ length: 4 }).map((_, i) => (
              <Skeleton key={i} className="h-[104px] rounded-xl" />
            ))}
          </div>
        ) : (
          <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
            <QualityMetric
              label="Code coverage"
              value={
                quality?.coverageMeasured ? `${Math.round((quality?.coverage ?? 0) * 100)}%` : "—"
              }
              hint={quality?.coverageMeasured ? "measured (avg)" : "not measured"}
              tone={coverageTone(quality?.coverage ?? null)}
            />
            <QualityMetric
              label="Vulnerabilities"
              value={formatNumber(quality?.vulnerabilities ?? 0)}
              hint={`${formatNumber(quality?.issues ?? 0)} open ${
                (quality?.issues ?? 0) === 1 ? "issue" : "issues"
              }`}
              tone={(quality?.vulnerabilities ?? 0) > 0 ? "danger" : "success"}
            />
            <QualityMetric
              label="Code complexity"
              value={quality?.complexityMeasured ? (quality?.complexity ?? 0).toFixed(1) : "—"}
              hint={quality?.complexityMeasured ? "avg (AST)" : "not measured"}
              tone="info"
            />
            <QualityMetric
              label="Maintainability"
              value={quality?.maintainability ?? "—"}
              hint="grade A–D"
              tone={gradeTone(quality?.maintainability ?? "")}
            />
          </div>
        )}
      </Card>

      {/* 3. Recent Activity — full-width aligned feed */}
      <Card
        title="Recent Activity"
        subtitle="Chronological feed across agents, testing, analysis, security & DevOps"
        icon="clock"
        padded={false}
        actions={
          <Pill
            label={
              dashboardQuery.isPending
                ? "…"
                : `${filteredActivity.length} ${filteredActivity.length === 1 ? "event" : "events"}`
            }
          />
        }
      >
        <div className="flex flex-wrap items-center gap-1.5 border-b border-line px-5 py-2.5">
          {ACTIVITY_FILTERS.map((item) => {
            const active = filter === item.id;
            return (
              <button
                key={item.id}
                type="button"
                aria-pressed={active}
                onClick={() => setFilter(item.id)}
                className={`rounded-full px-3 py-1 text-[11px] font-medium transition-colors ${
                  active
                    ? "bg-alav text-ink"
                    : "bg-raised text-slate-400 hover:bg-hover hover:text-slate-200"
                }`}
              >
                {item.label}
              </button>
            );
          })}
        </div>

        <div className="max-h-[420px] overflow-y-auto px-5">
          {dashboardQuery.isError ? (
            <div className="py-4">
              <QueryError
                error={dashboardQuery.error}
                onRetry={() => void dashboardQuery.refetch()}
                title="Couldn't load recent activity"
              />
            </div>
          ) : dashboardQuery.isPending ? (
            <div className="divide-y divide-line py-2" role="status" aria-label="Loading">
              <span className="sr-only">Loading activity…</span>
              {Array.from({ length: 5 }).map((_, i) => (
                <SkeletonListRow key={i} />
              ))}
            </div>
          ) : filteredActivity.length === 0 ? (
            <div className="py-6">
              <EmptyState
                title={filter === "all" ? "No activity recorded yet" : "No matching activity"}
                hint={
                  filter === "all"
                    ? "Run a code review, agent chat, test suite, security scan, or pipeline to populate this feed."
                    : "Try switching back to All to view activity across every workflow."
                }
                icon="clock"
              />
            </div>
          ) : (
            <ul className="divide-y divide-line">
              {filteredActivity.map((item) => {
                const meta = CATEGORY_META[item.category];
                return (
                  <li key={item.id}>
                    <Link
                      to={item.link}
                      className="group grid grid-cols-1 items-center gap-2 py-3 transition-colors hover:bg-white/[0.02] sm:grid-cols-[minmax(0,1fr)_auto_auto_auto] sm:gap-4"
                    >
                      <div className="flex min-w-0 items-center gap-3">
                        <span
                          className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border ${meta.chip}`}
                        >
                          <Icon name={meta.icon} size={15} />
                        </span>
                        <div className="min-w-0 flex-1">
                          <div className="truncate text-sm font-medium text-slate-200 group-hover:text-fg">
                            {item.title}
                          </div>
                          <div className="truncate text-xs text-slate-500">
                            {[item.target, item.detail].filter(Boolean).join(" · ")}
                          </div>
                        </div>
                      </div>

                      <div className="flex items-center gap-2 pl-11 sm:contents sm:pl-0">
                        <span className="inline-flex w-[72px] shrink-0 justify-center rounded-md bg-raised px-2 py-0.5 text-[10px] font-medium uppercase tracking-[0.06em] text-slate-400">
                          {meta.label}
                        </span>
                        <span className="flex shrink-0 sm:w-[96px] sm:justify-end">
                          <Pill label={item.status} tone={statusTone(item.status)} />
                        </span>
                        <span className="ml-auto w-16 shrink-0 text-right text-xs tabular-nums text-slate-500 sm:ml-0">
                          {relativeTime(item.timestamp)}
                        </span>
                      </div>
                    </Link>
                  </li>
                );
              })}
            </ul>
          )}
        </div>
      </Card>

      <Modal
        open={connectOpen}
        title="Import repositories"
        onClose={() => setConnectOpen(false)}
        footer={
          <>
            <Button variant="secondary" size="md" onClick={() => setConnectOpen(false)}>
              Cancel
            </Button>
            <Button
              variant="primary"
              size="md"
              icon="refresh"
              loading={connect.isPending}
              onClick={() =>
                connect.mutate(undefined, {
                  onSuccess: (res) => {
                    toast(
                      res.repos === 0
                        ? "No repositories found in your GitHub account"
                        : `${res.repos} ${res.repos === 1 ? "repository" : "repositories"} imported`,
                      res.repos === 0 ? "info" : "success",
                    );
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
        <p className="text-xs leading-relaxed text-slate-300">
          DevSLM imports the repositories your configured GitHub token can access. No sample
          repositories or pull requests are created. A repository the token cannot read will
          surface GitHub&apos;s real error on the relevant screen.
        </p>
      </Modal>
    </div>
  );
}
