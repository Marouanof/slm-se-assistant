import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiGet, apiPost } from "./client";
import type {
  Agent,
  AgentStatus,
  BenchmarkSummary,
  Approval,
  AuditEntry,
  CiRun,
  CiStep,
  CiDebugState,
  CoverageResponse,
  DashboardData,
  DatasetRow,
  DeploymentRecordRow,
  Environment,
  EvalRun,
  EvaluationsIndex,
  Finding,
  KpiSummary,
  OptimizationSummary,
  OpsSummary,
  PromptGroup,
  PullDiff,
  PullRequest,
  QualityAdapter,
  QualitySummary,
  Repo,
  RepoBranch,
  ReviewRunRow,
  RuntimeProfile,
  Safeguards,
  ScanRunRow,
  SecurityCounts,
  SecurityFinding,
  TestCase,
  TestsResponse,
  TrajectoryRow,
  TreeNode,
  WorkflowGraph,
  AuthStatus,
  AuthUser,
  ChatHistory,
  GithubStatus,
  SystemStatus,
} from "./types";

/** Polling interval (ms) read from env, falling back to a sane default. */
function pollMs(name: string, fallback: number): number {
  const env = import.meta.env as unknown as Record<string, string | undefined>;
  const raw = env[name] ?? env[`VITE_${name}`];
  const value = raw ? Number(raw) : NaN;
  return Number.isFinite(value) && value > 0 ? value : fallback;
}

export const AGENTS_POLL_MS = pollMs("AGENTS_POLL_MS", 10_000);
export const THREATS_POLL_MS = pollMs("THREATS_POLL_MS", 5_000);
export const PIPELINE_POLL_MS = pollMs("PIPELINE_POLL_MS", 5_000);

const enc = encodeURIComponent;

export const useMetrics = () =>
  useQuery({ queryKey: ["metrics"], queryFn: () => apiGet<KpiSummary>("/api/metrics/summary") });

export const useDashboard = (limit = 20) =>
  useQuery({
    queryKey: ["dashboard", limit],
    queryFn: () => apiGet<DashboardData>(`/api/metrics/dashboard?limit=${limit}`),
    refetchInterval: 15_000,
  });

export const useHealth = () =>
  useQuery({
    queryKey: ["health"],
    queryFn: () => apiGet<{ status: string }>("/api/health"),
    refetchInterval: 30_000,
    retry: 1,
  });

export const useRepos = () =>
  useQuery({
    queryKey: ["repos"],
    queryFn: () => apiGet<Repo[]>("/api/repos"),
    staleTime: 60_000,
  });

export const useRepoBranches = (repoId?: number) =>
  useQuery({
    queryKey: ["branches", repoId],
    queryFn: () => apiGet<RepoBranch[]>(`/api/repos/${repoId}/branches`),
    enabled: repoId != null,
    staleTime: 60_000,
  });

export const usePulls = (repoId?: number, limit = 5) =>
  useQuery({
    queryKey: ["pulls", repoId, limit],
    queryFn: () => apiGet<PullRequest[]>(`/api/repos/${repoId}/pulls?limit=${limit}`),
    enabled: repoId != null,
    staleTime: 30_000,
  });

export const useAgents = () =>
  useQuery({
    queryKey: ["agents"],
    queryFn: () => apiGet<Agent[]>("/api/agents"),
    staleTime: 60_000,
  });

export const useAgentHistory = (agentId: string | null, threadId: string) =>
  useQuery({
    queryKey: ["agent-history", agentId, threadId],
    queryFn: () =>
      apiGet<ChatHistory>(`/api/agents/${agentId}/history?threadId=${enc(threadId)}`),
    enabled: !!agentId && !!threadId,
    staleTime: 0,
  });

export const useAgentStatus = () =>
  useQuery({
    queryKey: ["agent-status"],
    queryFn: () => apiGet<AgentStatus[]>("/api/agents/status"),
    refetchInterval: AGENTS_POLL_MS,
  });

export const useEvalRuns = () =>
  useQuery({ queryKey: ["eval-runs"], queryFn: () => apiGet<{ runs: EvalRun[] }>("/api/evaluation/runs") });

/** Offline Kaggle benchmark aggregates (static study results, not a live run). */
export const useBenchmark = () =>
  useQuery({
    queryKey: ["benchmark"],
    queryFn: () => apiGet<BenchmarkSummary>("/api/evaluation/benchmark"),
    staleTime: 60_000,
  });

export const useEnvironments = () =>
  useQuery({
    queryKey: ["environments"],
    queryFn: () => apiGet<{ environments: Environment[] }>("/api/deploy/environments"),
  });

export const useSecurityCounts = () =>
  useQuery({
    queryKey: ["security-counts"],
    queryFn: () => apiGet<SecurityCounts>("/api/security/counts?window=24h"),
    refetchInterval: THREATS_POLL_MS,
  });

export const useSafeguards = () =>
  useQuery({ queryKey: ["safeguards"], queryFn: () => apiGet<Safeguards>("/api/security/safeguards") });

export const useApprovals = (status = "pending") =>
  useQuery({
    queryKey: ["approvals", status],
    queryFn: () => apiGet<Approval[]>(`/api/security/approvals?status=${status}`),
    refetchInterval: THREATS_POLL_MS,
  });

export const useAudit = (limit = 100) =>
  useQuery({
    queryKey: ["audit", limit],
    queryFn: () => apiGet<AuditEntry[]>(`/api/security/audit?limit=${limit}`),
    refetchInterval: THREATS_POLL_MS,
  });

export const useSecurityFindings = (repo?: string) =>
  useQuery({
    queryKey: ["security-findings", repo],
    queryFn: () => apiGet<SecurityFinding[]>(`/api/security/findings?repo=${enc(repo ?? "")}`),
    enabled: !!repo,
  });

// --- Persistent history --------------------------------------------------------------

/** Persisted AI-review history (revisitable without re-running). */
export const useReviewRuns = (repo?: string, limit = 30) =>
  useQuery({
    queryKey: ["review-runs", repo, limit],
    queryFn: () => apiGet<ReviewRunRow[]>(`/api/reviews?repo=${enc(repo ?? "")}&limit=${limit}`),
    staleTime: 30_000,
  });

/** Persisted quality/security scan history. */
export const useScanRuns = (kind: "quality" | "security", repo?: string, limit = 30) =>
  useQuery({
    queryKey: ["scan-runs", kind, repo, limit],
    queryFn: () =>
      apiGet<ScanRunRow[]>(`/api/${kind === "quality" ? "quality" : "security"}/scans?repo=${enc(repo ?? "")}&limit=${limit}`),
  });

/** Persisted promotion/rollback history. */
export const useDeployHistory = (repo?: string, limit = 30) =>
  useQuery({
    queryKey: ["deploy-history", repo, limit],
    queryFn: () => apiGet<DeploymentRecordRow[]>(`/api/deploy/history?repo=${enc(repo ?? "")}&limit=${limit}`),
  });

export const useRepoTree = (repoId?: number, ref?: string) =>
  useQuery({
    queryKey: ["tree", repoId, ref],
    queryFn: () =>
      apiGet<TreeNode>(`/api/repos/${repoId}/tree${ref ? `?ref=${enc(ref)}` : ""}`),
    enabled: repoId != null,
    staleTime: 120_000,
  });

const encPath = (path: string) => path.split("/").map(enc).join("/");

export const useFileContent = (repoId?: number, path?: string | null, ref?: string) =>
  useQuery({
    queryKey: ["file", repoId, path, ref],
    queryFn: () =>
      apiGet<{ path: string; content: string }>(
        `/api/repos/${repoId}/files/${path ? encPath(path) : ""}${ref ? `?ref=${enc(ref)}` : ""}`,
      ),
    enabled: repoId != null && !!path,
    staleTime: 120_000,
  });

export const usePullDiff = (repoId?: number, pr?: number | null) =>
  useQuery({
    queryKey: ["diff", repoId, pr],
    queryFn: () => apiGet<PullDiff>(`/api/repos/${repoId}/pulls/${pr}/diff`),
    enabled: repoId != null && pr != null,
    staleTime: 60_000,
  });

export const useQualitySummary = (repo?: string, path?: string | null, ref?: string) =>
  useQuery({
    queryKey: ["quality-summary", repo, path, ref],
    queryFn: () =>
      apiGet<QualitySummary>(
        `/api/quality/summary?repo=${enc(repo ?? "")}${path ? `&path=${enc(path)}` : ""}${
          ref ? `&ref=${enc(ref)}` : ""
        }`,
      ),
    enabled: !!repo,
    staleTime: 30_000,
  });

export const useQualityAdapters = (repo?: string, path?: string | null, ref?: string, token = 0) =>
  useQuery({
    queryKey: ["quality-adapters", repo, path, ref, token],
    queryFn: () =>
      apiGet<QualityAdapter[]>(
        `/api/quality/adapters?repo=${enc(repo ?? "")}&path=${enc(path ?? "")}${
          ref ? `&ref=${enc(ref)}` : ""
        }`,
      ),
    enabled: !!repo && !!path && token > 0,
    staleTime: Infinity,
    retry: false,
  });

export const useTests = (repo?: string, path?: string, type = "unit") =>
  useQuery({
    queryKey: ["tests", repo, path, type],
    queryFn: () =>
      apiGet<TestsResponse>(
        `/api/tests?repo=${enc(repo ?? "")}&path=${enc(path ?? "")}&type=${enc(type)}`,
      ),
    enabled: !!repo && !!path,
  });

/** Persisted AI-review findings for a repo/file (or PR), so the Code Analysis
 *  page shows the last completed review on load, not only in-session streams. */
export const useReviewFindings = (repo?: string, path?: string | null, pr?: number | null) =>
  useQuery({
    queryKey: ["review-findings", repo, path ?? null, pr ?? null],
    queryFn: () =>
      apiGet<Finding[]>(
        `/api/findings?repo=${enc(repo ?? "")}${path ? `&path=${enc(path)}` : ""}${pr != null ? `&pr=${pr}` : ""}`,
      ),
    enabled: !!repo,
  });

export const useCoverage = (repo?: string, path?: string) =>
  useQuery({
    queryKey: ["coverage", repo, path],
    queryFn: () =>
      apiGet<CoverageResponse>(`/api/coverage?repo=${enc(repo ?? "")}&path=${enc(path ?? "")}`),
    enabled: !!repo && !!path,
  });

export const useCiRuns = (repo?: string) =>
  useQuery({
    queryKey: ["ci-runs", repo],
    queryFn: () => apiGet<{ repo: string; runs: CiRun[] }>(`/api/ci/runs?repo=${enc(repo ?? "")}`),
    enabled: !!repo,
    refetchInterval: PIPELINE_POLL_MS,
  });

export const usePipeline = (repo?: string, runId?: string | null) =>
  useQuery({
    queryKey: ["pipeline", repo, runId],
    queryFn: () =>
      apiGet<{ run: CiRun; steps: CiStep[] }>(
        `/api/ci/pipelines/${runId}?repo=${enc(repo ?? "")}`,
      ),
    enabled: !!repo && !!runId,
    refetchInterval: PIPELINE_POLL_MS,
  });

export const useCiDebug = (repo?: string, runId?: string | null) =>
  useQuery({
    queryKey: ["ci-debug", repo, runId],
    queryFn: () => apiGet<CiDebugState>(`/api/ci/runs/${runId}/debug?repo=${enc(repo ?? "")}`),
    enabled: !!repo && !!runId,
    refetchInterval: PIPELINE_POLL_MS,
  });

export const useAuthStatus = () =>
  useQuery({
    queryKey: ["auth-status"],
    queryFn: () => apiGet<AuthStatus>("/api/auth/status"),
    staleTime: 0,
    retry: 1,
  });

export const useMe = (enabled: boolean) =>
  useQuery({
    queryKey: ["me"],
    queryFn: () => apiGet<AuthUser>("/api/auth/me"),
    enabled,
    retry: false,
  });

export const useGithubStatus = () =>
  useQuery({
    queryKey: ["github-status"],
    queryFn: () => apiGet<GithubStatus>("/api/settings/github"),
  });

export const useSystemStatus = () =>
  useQuery({
    queryKey: ["system-status"],
    queryFn: () => apiGet<SystemStatus>("/api/settings/system"),
    refetchInterval: 30_000,
  });

/** Live inference-gateway runtime profile (quantization, context, decoding). */
export const useRuntimeProfile = () =>
  useQuery({
    queryKey: ["runtime-profile"],
    queryFn: () => apiGet<RuntimeProfile>("/api/models/runtime"),
    refetchInterval: 30_000,
  });

// --- LLMOps ---------------------------------------------------------------------------

export const useOpsSummary = () =>
  useQuery({
    queryKey: ["ops-summary"],
    queryFn: () => apiGet<OpsSummary>("/api/ops/summary"),
    refetchInterval: 15_000,
  });

export const useTrajectories = (limit = 50) =>
  useQuery({
    queryKey: ["ops-trajectories", limit],
    queryFn: () => apiGet<{ trajectories: TrajectoryRow[] }>(`/api/ops/trajectories?limit=${limit}`),
    refetchInterval: 15_000,
  });

/** Compiled LangGraph topology for the workflow graph view (structure is static). */
export const useWorkflowGraph = () =>
  useQuery({
    queryKey: ["workflow-graph"],
    queryFn: () => apiGet<WorkflowGraph>("/api/agents/workflow/graph"),
    staleTime: Infinity,
  });

export const usePrompts = () =>
  useQuery({
    queryKey: ["ops-prompts"],
    queryFn: () => apiGet<{ prompts: PromptGroup[] }>("/api/ops/prompts"),
  });

export const useDatasets = () =>
  useQuery({
    queryKey: ["ops-datasets"],
    queryFn: () => apiGet<{ datasets: DatasetRow[] }>("/api/ops/datasets"),
  });

export const useEvaluations = () =>
  useQuery({
    queryKey: ["ops-evaluations"],
    queryFn: () => apiGet<EvaluationsIndex>("/api/ops/evaluations"),
  });

export const useOptimization = () =>
  useQuery({
    queryKey: ["ops-optimization"],
    queryFn: () => apiGet<OptimizationSummary>("/api/ops/optimization"),
    refetchInterval: 30_000,
  });

/** Import the authenticated GitHub user's repositories (live sync, never seeds). */
export const useConnectRepo = () => {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => apiPost<{ connected: boolean; repos: number }>("/api/repos/connect"),
    onSuccess: () => queryClient.invalidateQueries(),
  });
};

export type { CiStep };

/** Convenience alias kept so screens can import the test-case shape from here. */
export type { TestCase };
