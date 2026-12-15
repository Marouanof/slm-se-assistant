import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiGet, apiPost } from "./client";
import type {
  Agent,
  AgentStatus,
  BenchmarkSummary,
  BenchmarkDatasets,
  Approval,
  AuditEntry,
  CiRun,
  CiStep,
  CoverageResponse,
  Environment,
  EvalRun,
  GpuStats,
  KpiSummary,
  ModelsResponse,
  PullDiff,
  PullRequest,
  QualityAdapter,
  QualitySummary,
  Repo,
  RepoBranch,
  Safeguards,
  SecurityCounts,
  SecurityFinding,
  TestCase,
  TreeNode,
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
export const GPU_POLL_MS = pollMs("GPU_POLL_MS", 5_000);
export const THREATS_POLL_MS = pollMs("THREATS_POLL_MS", 5_000);
export const PIPELINE_POLL_MS = pollMs("PIPELINE_POLL_MS", 5_000);

const enc = encodeURIComponent;

export const useMetrics = () =>
  useQuery({ queryKey: ["metrics"], queryFn: () => apiGet<KpiSummary>("/api/metrics/summary") });

export const useRepos = () =>
  useQuery({ queryKey: ["repos"], queryFn: () => apiGet<Repo[]>("/api/repos") });

export const useRepoBranches = (repoId?: number) =>
  useQuery({
    queryKey: ["branches", repoId],
    queryFn: () => apiGet<RepoBranch[]>(`/api/repos/${repoId}/branches`),
    enabled: repoId != null,
  });

export const usePulls = (repoId?: number, limit = 5) =>
  useQuery({
    queryKey: ["pulls", repoId, limit],
    queryFn: () => apiGet<PullRequest[]>(`/api/repos/${repoId}/pulls?limit=${limit}`),
    enabled: repoId != null,
  });

export const useAgents = () =>
  useQuery({ queryKey: ["agents"], queryFn: () => apiGet<Agent[]>("/api/agents") });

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

export const useModels = () =>
  useQuery({
    queryKey: ["models"],
    queryFn: () => apiGet<ModelsResponse>("/api/models"),
    refetchInterval: 30_000,
  });

export const useGpu = () =>
  useQuery({
    queryKey: ["gpu"],
    queryFn: () => apiGet<GpuStats>("/api/models/gpu"),
    refetchInterval: GPU_POLL_MS,
  });

export const useEvalRuns = () =>
  useQuery({ queryKey: ["eval-runs"], queryFn: () => apiGet<{ runs: EvalRun[] }>("/api/evaluation/runs") });

/** Inventory of the local benchmark datasets (6 tasks, test + private rows). */
export const useBenchmarkDatasets = () =>
  useQuery({
    queryKey: ["benchmark-datasets"],
    queryFn: () => apiGet<BenchmarkDatasets>("/api/evaluation/benchmark/datasets"),
    retry: false,
  });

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
  });

export const useSecurityFindings = (repo?: string) =>
  useQuery({
    queryKey: ["security-findings", repo],
    queryFn: () => apiGet<SecurityFinding[]>(`/api/security/findings?repo=${enc(repo ?? "")}`),
    enabled: !!repo,
  });

export const useRepoTree = (repoId?: number, ref?: string) =>
  useQuery({
    queryKey: ["tree", repoId, ref],
    queryFn: () =>
      apiGet<TreeNode>(`/api/repos/${repoId}/tree${ref ? `?ref=${enc(ref)}` : ""}`),
    enabled: repoId != null,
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
  });

export const usePullDiff = (repoId?: number, pr?: number | null) =>
  useQuery({
    queryKey: ["diff", repoId, pr],
    queryFn: () => apiGet<PullDiff>(`/api/repos/${repoId}/pulls/${pr}/diff`),
    enabled: repoId != null && pr != null,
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
      apiGet<{ repo: string; file: string; type: string; tests: TestCase[] }>(
        `/api/tests?repo=${enc(repo ?? "")}&path=${enc(path ?? "")}&type=${enc(type)}`,
      ),
    enabled: !!repo && !!path,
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

export const useMe = (enabled: boolean) =>
  useQuery({
    queryKey: ["me"],
    queryFn: () => apiGet<AuthUser>("/api/auth/me"),
    enabled,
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
