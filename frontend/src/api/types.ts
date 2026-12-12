// Hand-maintained types mirroring the backend OpenAPI schema. In a later phase
// these are generated from /openapi.json; for now they are kept in sync by hand.

export interface KpiSummary {
  repositories: number;
  prsReviewed: number;
  testsGenerated: number;
  avgLatencyMs: number;
  threatsBlocked: number;
}

export interface Repo {
  id: number;
  name: string;
  full_name: string;
  owner: { login: string; id: number; type?: string };
  default_branch: string;
  // UI convenience aliases returned alongside the GitHub shape
  fullName: string;
  defaultBranch: string;
  autoDebug: boolean;
}

export interface PullRequest {
  id: number;
  number: number;
  title: string;
  author: string;
  state: string;
  severity: string;
  filesChanged: number;
  additions: number;
  deletions: number;
}

export interface Agent {
  id: string;
  name: string;
  description: string;
  status: string;
  tools: string[];
  systemPromptHash: string;
}

export interface AgentStatus {
  id: string;
  status: string;
  lastSeen: string | null;
}

export interface Finding {
  id: string;
  line: number;
  path: string;
  category: string;
  severity: string;
  message: string;
  suggested_patch: string;
}

export interface QualitySummary {
  branch: string;
  complexity: number;
  maintainability: string;
  coverage: number;
  vulnCount: number;
  issues: number;
}

export interface TreeNode {
  name: string;
  type: "dir" | "file";
  path?: string;
  children?: TreeNode[];
}

export interface QualityIssue {
  line: number;
  rule: string;
  message: string;
  severity: string;
}

export interface QualityAdapter {
  tool: string;
  issues?: QualityIssue[];
  raw?: string;
  available?: boolean;
  note?: string;
}

export interface PullDiff {
  pr: number;
  diff: string;
}

export interface BenchmarkModel {
  name: string;
  params: string;
  code: number;
  tests: number;
  bugs: number;
  latencyMs: number;
  vramGB: number;
  costPerTask: number;
  best: boolean;
}

export interface Benchmark {
  lastRun: string;
  dataset: string;
  tasks: string[];
  models: BenchmarkModel[];
}

export interface EvalRun {
  id: string;
  model: string;
  dataset: string;
  metrics: Record<string, number>;
  ablations: Record<string, { before: number; after: number; deltaPct: number }>;
  createdAt: string;
}

export interface GpuStats {
  vramUsed: number;
  vramTotal: number;
  utilPct: number;
  tempC: number;
  powerW: number;
  ts: string;
}

export interface Job {
  id: string;
  name: string;
  baseModel: string;
  method: string;
  status: string;
  progress: number;
  config: Record<string, number>;
  createdAt: string;
  completedAt: string | null;
}

export interface Environment {
  name: string;
  version: string;
  health: string;
}

export interface SecurityCounts {
  window: string;
  blockedPrompts: number;
  secretsFiltered: number;
  toolViolations: number;
  unsafeOutputs: number;
}

export interface Safeguards {
  active: number;
  total: number;
  flags: Record<string, boolean>;
}

export interface Approval {
  id: number;
  agentId: string;
  tool: string;
  payload: string;
  status: string;
  createdAt: string;
}

export interface AuditEntry {
  id: number;
  action: string;
  agentId: string;
  tool: string;
  detail: string;
  userId: string;
  createdAt: string;
}

export interface ThreatEvent {
  id: number;
  category: string;
  severity: string;
  detector: string;
  detail: string;
  rawInput: string;
  action: string;
  agentId: string;
}
