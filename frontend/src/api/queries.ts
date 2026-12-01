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
    refetchInterval: 10_000,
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
    refetchInterval: 5_000,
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
  });

export const useSafeguards = () =>
  useQuery({ queryKey: ["safeguards"], queryFn: () => apiGet<Safeguards>("/api/security/safeguards") });

export const useApprovals = (status = "pending") =>
  useQuery({
    queryKey: ["approvals", status],
    queryFn: () => apiGet<Approval[]>(`/api/security/approvals?status=${status}`),
    refetchInterval: 5_000,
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
