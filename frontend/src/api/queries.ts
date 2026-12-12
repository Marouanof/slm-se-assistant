import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiGet, apiPost } from "./client";
import type {
  Agent,
  AgentStatus,
  Approval,
  AuditEntry,
  Benchmark,
  Environment,
  EvalRun,
  GpuStats,
  Job,
  KpiSummary,
  PullDiff,
  PullRequest,
  QualityAdapter,
  QualitySummary,
  Repo,
  Safeguards,
  SecurityCounts,
  TreeNode,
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

export const useMetrics = () =>
  useQuery({ queryKey: ["metrics"], queryFn: () => apiGet<KpiSummary>("/api/metrics/summary") });

export const useRepos = () =>
  useQuery({ queryKey: ["repos"], queryFn: () => apiGet<Repo[]>("/api/repos") });

export const usePulls = (repoId?: number, limit = 5) =>
  useQuery({
    queryKey: ["pulls", repoId, limit],
    queryFn: () => apiGet<PullRequest[]>(`/api/repos/${repoId}/pulls?limit=${limit}`),
    enabled: repoId != null,
  });

export const useAgents = () =>
  useQuery({ queryKey: ["agents"], queryFn: () => apiGet<Agent[]>("/api/agents") });

export const useAgentStatus = () =>
  useQuery({
    queryKey: ["agent-status"],
    queryFn: () => apiGet<AgentStatus[]>("/api/agents/status"),
    refetchInterval: AGENTS_POLL_MS,
  });

export const useQuality = () =>
  useQuery({ queryKey: ["quality"], queryFn: () => apiGet<QualitySummary>("/api/quality/summary") });

export const useBenchmark = () =>
  useQuery({ queryKey: ["benchmark"], queryFn: () => apiGet<Benchmark>("/api/models/benchmark") });

export const useJobs = () =>
  useQuery({ queryKey: ["jobs"], queryFn: () => apiGet<{ jobs: Job[] }>("/api/models/jobs") });

export const useGpu = () =>
  useQuery({
    queryKey: ["gpu"],
    queryFn: () => apiGet<GpuStats>("/api/models/gpu"),
    refetchInterval: GPU_POLL_MS,
  });

export const useEvalRuns = () =>
  useQuery({ queryKey: ["eval-runs"], queryFn: () => apiGet<{ runs: EvalRun[] }>("/api/evaluation/runs") });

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

export const useRepoTree = (repoId?: number, ref = "main") =>
  useQuery({
    queryKey: ["tree", repoId, ref],
    queryFn: () => apiGet<TreeNode>(`/api/repos/${repoId}/tree?ref=${ref}`),
    enabled: repoId != null,
  });

export const useFileContent = (repoId?: number, path?: string | null) =>
  useQuery({
    queryKey: ["file", repoId, path],
    queryFn: () => apiGet<{ path: string; content: string }>(`/api/repos/${repoId}/files/${path}`),
    enabled: repoId != null && !!path,
  });

export const usePullDiff = (repoId?: number, pr?: number | null) =>
  useQuery({
    queryKey: ["diff", repoId, pr],
    queryFn: () => apiGet<PullDiff>(`/api/repos/${repoId}/pulls/${pr}/diff`),
    enabled: repoId != null && pr != null,
  });

export const useQualityAdapters = () =>
  useQuery({
    queryKey: ["quality-adapters"],
    queryFn: () => apiGet<QualityAdapter[]>("/api/quality/adapters"),
  });

/** Seeds the mock repos for a brand-new user (Dashboard empty-state CTA). */
export const useConnectRepo = () => {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => apiPost<{ connected: boolean; repos: number }>("/api/repos/connect"),
    onSuccess: () => queryClient.invalidateQueries(),
  });
};
