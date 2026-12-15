// Hand-maintained types mirroring the backend OpenAPI schema. In a later phase
// these are generated from /openapi.json; for now they are kept in sync by hand.
//
// Every shape below is backed by real data: live GitHub repositories, the live
// inference gateway, real sandbox execution, or rows written by those paths.
// There are no demo/fixture-only fields.

export interface KpiSummary {
  repositories: number;
  prsReviewed: number;
  prsTracked: number;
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
  private: boolean;
  // UI convenience aliases returned alongside the GitHub shape
  fullName: string;
  defaultBranch: string;
  autoDebug: boolean;
}

export interface RepoBranch {
  name: string;
  sha: string;
  protected: boolean;
  default: boolean;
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
  task: string | null;
  model: string | null;
}

export interface ChatHistoryMessage {
  role: string;
  content: string;
  model: string;
  createdAt: string;
}

export interface ChatHistory {
  agentId: string;
  threadId: string;
  messages: ChatHistoryMessage[];
}

export interface AgentStatus {
  id: string;
  status: string;
  lastSeen: string | null;
  lastStatus: string | null;
  repoId: number | null;
  node: string | null;
  task?: string | null;
  model?: string | null;
}

export interface Finding {
  id: string;
  repo: string;
  line: number;
  path: string;
  category: string;
  severity: string;
  message: string;
  suggested_patch: string;
  status?: string;
}

export interface QualitySummary {
  repo: string;
  branch: string;
  complexity: number | null;
  maintainability: string;
  coverage: number | null;
  measured: boolean;
  vulnCount: number;
  issues: number;
  files: number;
}

export interface TreeNode {
  name: string;
  type: "dir" | "file";
  path?: string;
  children?: TreeNode[];
}

export interface QualityIssue {
  path?: string;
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

export interface ModelInfo {
  id: string;
  ready: boolean;
  quant: string;
  ctx: number;
}

export interface ModelEvaluation {
  runId: string;
  repo: string;
  createdAt: string;
  metrics: Record<string, number | null>;
}

export interface ModelsResponse {
  models: ModelInfo[];
  default: string;
  evaluations: Record<string, ModelEvaluation>;
}

export interface EvalRun {
  id: string;
  repo: string;
  model: string;
  dataset: string;
  metrics: Record<string, number | null>;
  ablations: Record<string, { before: number; after: number; deltaPct: number }>;
  createdAt: string;
}

export interface BenchmarkTask {
  task: string;
  n: number;
  executionSkipped: boolean;
  quality: Record<string, number | null>;
  latencyS: number | null;
  tokensPerSec: number | null;
  inputTokens: number | null;
  outputTokens: number | null;
  ttftS: number | null;
  vramGb: number | null;
}

export interface BenchmarkModel {
  id: string;
  label: string;
  kind: string;
  quantization: string;
  sizeBytes: number | null;
  executionBackend: string;
  tasks: BenchmarkTask[];
}

export interface BenchmarkDatasetTask {
  task: string;
  label: string;
  testRows: number;
  privateRows: number;
  evaluationMethod: string | null;
  source: string | null;
}

export interface BenchmarkDatasets {
  available: boolean;
  tasks: BenchmarkDatasetTask[];
  totalTestRows: number;
}

export interface BenchmarkLiveTaskResult {
  task: string;
  n: number;
  quality: Record<string, number | null>;
  executionSkipped: boolean;
  latencyS: number | null;
  tokensPerSec: number | null;
  inputTokens: number | null;
  outputTokens: number | null;
  ttftS: number | null;
  vramGb: number | null;
}

export interface BenchmarkLiveItem {
  id: string;
  task: string;
  compiled?: boolean;
  passed?: boolean;
  parseOk?: boolean;
  validSuite?: boolean;
  rougeL?: number;
  exactMatch?: number;
  editSimilarity?: number;
  latencyS?: number;
  output?: string;
  error?: string;
  [key: string]: unknown;
}

/** A live benchmark run persisted as an EvaluationRun with dataset="benchmark". */
export interface BenchmarkLiveRun {
  id: string;
  model: string;
  dataset: string;
  createdAt: string;
  metrics: {
    tasks?: Record<string, BenchmarkLiveTaskResult>;
    totalItems?: number;
    limitPerTask?: number;
    [key: string]: unknown;
  };
  ablations: {
    items?: BenchmarkLiveItem[];
    [key: string]: unknown;
  };
}

export type AblationKind = "base_vs_sft" | "quantization" | "prompt" | "context" | "agent";

/** One arm of an ablation: its config, per-task results, and a compact roll-up. */
export interface AblationArm {
  label: string;
  config: Record<string, string>;
  tasks: Record<string, BenchmarkLiveTaskResult>;
  summary: {
    passAt1: number | null;
    latencyS: number | null;
    tokensPerSec: number | null;
    ttftS: number | null;
    costUsd: number | null;
    energyJ: number | null;
    hallucinationRate: number | null;
    parseFailureRate: number | null;
  };
}

/** One controlled comparison (exactly one flipped factor) with its arms. */
export interface AblationEntry {
  kind: AblationKind;
  label: string;
  arms: AblationArm[];
  /** Present when there were too few contrasting arms to compare honestly. */
  note?: string;
}

export interface AblationRunResponse {
  run: EvalRun;
  ablations: Record<string, AblationEntry>;
}

export interface BenchmarkSummary {
  available: boolean;
  source: {
    platform?: string;
    seed?: number;
    decoding?: string;
    dataset?: string;
    runs?: Array<{ model: string; mode: string; date: string; execution: string }>;
  };
  models: BenchmarkModel[];
  limitations: string[];
}

export interface GpuStats {
  vramUsed: number;
  vramTotal: number;
  utilPct: number;
  tempC: number;
  powerW: number;
  ts: string;
}

export interface Environment {
  name: string;
  version: string;
  previousVersion: string;
  health: string;
  url: string;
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

export interface TestCase {
  id: string;
  name: string;
  code: string;
}

export interface CoverageResponse {
  repo: string;
  file: string | null;
  coverage: number | null;
  target: number;
  delta: number | null;
}

export interface TestRunResult {
  passed: number;
  failed: number;
  coverage: number | null;
  assertions: number;
  runtimeMs: number;
  sandboxed: boolean;
  output?: string;
  runner?: string;
  /** pytest collection/import errors (no tests executed). */
  errors?: number;
  /** True when the suite never collected — passed/failed are meaningless. */
  collectionError?: boolean;
}

export interface SecurityFinding {
  id: number;
  repo: string;
  path: string;
  line: number;
  severity: string;
  message: string;
  category: string;
  status: string;
}

export interface SecurityScanResult {
  jobId: string;
  status: string;
  repo: string;
  filesScanned: number;
  findings: number;
}

export interface CiRun {
  id: string;
  repo: string;
  name: string;
  branch: string;
  sha: string;
  status: string;
  conclusion: string | null;
  url: string;
  createdAt: string;
}

export interface CiStep {
  name: string;
  jobId: number;
  jobName: string;
  stepName: string;
  state: string;
}

export interface AuthUser {
  id: number;
  email: string;
  name: string;
}

export interface GithubStatus {
  connected: boolean;
  source: "settings" | "env" | "none";
  login: string | null;
  scopes: string[];
  maskedToken: string | null;
  connectedAt: string | null;
  lastSyncAt: string | null;
  webhookSecretConfigured: boolean;
  webhookSecretSource: "settings" | "env" | "none";
}

export interface SystemStatus {
  inference: {
    reachable: boolean;
    models: string[];
    defaultModel: string;
  };
  github: {
    connected: boolean;
    source: "settings" | "env" | "none";
  };
}
