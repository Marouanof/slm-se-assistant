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

export type ActivityCategory = "agents" | "testing" | "code_analysis" | "security" | "devops";

export interface ActivityItem {
  id: string;
  category: ActivityCategory;
  title: string;
  target: string;
  detail: string;
  status: string;
  link: string;
  timestamp: string;
}

export interface DashboardStats {
  codeReviews: number;
  testsGenerated: number;
  testSuites: number;
  testRuns: number;
  successfulTestRuns: number;
  issuesDetected: number;
  criticalIssues: number;
  repositories: number;
  threatsBlocked: number;
  avgLatencyMs: number;
}

/** Platform-wide quality overview, aggregated from persisted measurements. */
export interface DashboardQuality {
  coverage: number | null;
  coverageMeasured: boolean;
  vulnerabilities: number;
  issues: number;
  complexity: number | null;
  complexityMeasured: boolean;
  maintainability: string;
}

export interface DashboardData {
  stats: DashboardStats;
  quality: DashboardQuality;
  recentActivity: ActivityItem[];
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
  /** Issue count when only the persisted scan summary is available (no line detail). */
  issueCount?: number;
  raw?: string;
  available?: boolean;
  note?: string;
}

export interface PullDiff {
  pr: number;
  diff: string;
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

export interface BenchmarkRun {
  model: string;
  mode: string;
  date: string;
  execution: string;
}

export interface BenchmarkSource {
  platform?: string;
  seed?: number;
  decoding?: string;
  dataset?: string;
  harness?: string;
  runs?: BenchmarkRun[];
}

/** One of the six software-engineering benchmark tasks and its protocol. */
export interface BenchmarkTaskSpec {
  task: string;
  label: string;
  benchmark: string;
  n: number;
  metric: string;
}

/** The metric protocol for a task: its primary metric plus the supporting keys. */
export interface BenchmarkTaskMetrics {
  primary: string;
  keys: string[];
}

export interface BenchmarkModelTask {
  task: string;
  n: number;
  quality: Record<string, number | null>;
}

export interface BenchmarkModel {
  id: string;
  label: string;
  family: string;
  kind: string;
  quantization: string;
  params: string;
  fp16VramGb: number | null;
  tasks: BenchmarkModelTask[];
}

/** One measured (model, workload) row in an inference-efficiency environment. */
export interface BenchmarkEfficiencyRow {
  model: string;
  task: string;
  latencyS: number | null;
  tokensPerSec: number | null;
  inputTokens: number | null;
  outputTokens: number | null;
  vramGb: number | null;
  ttftS: number | null;
  freeGbBefore?: number | null;
  freeGbAfter?: number | null;
}

export interface BenchmarkEfficiencyGroup {
  id: string;
  label: string;
  environment: string;
  note?: string;
  rows: BenchmarkEfficiencyRow[];
}

export interface BenchmarkEfficiency {
  cost: { available: boolean; note?: string };
  energy: { available: boolean; note?: string };
  groups: BenchmarkEfficiencyGroup[];
}

/**
 * One controlled comparison. `base_vs_sft`/`quantization` rows carry
 * before/after/delta (keys depend on the kind); `prompt` rows carry the two
 * measured prompts as arrays. Metrics truly not run (context, agent) ship
 * `available: false` with a note.
 */
export interface BenchmarkOptimizationRow {
  pair?: string;
  model?: string;
  task: string;
  metric: string;
  base?: number | null;
  variant?: number | null;
  fp16?: number | null;
  q4?: number | null;
  delta: number;
  decision?: string;
  promptTokens?: number[];
  outputTokens?: number[];
  latencyS?: number[];
  qualityMetric?: string;
  quality?: number[];
  qualityDelta?: number;
}

export interface BenchmarkOptimization {
  kind: string;
  label: string;
  available: boolean;
  method?: string;
  metric?: string;
  note?: string;
  unavailable?: string[];
  rows?: BenchmarkOptimizationRow[];
  artifacts?: Array<{ profile: string; file: string; sizeGib: number }>;
}

export interface BenchmarkStaticProfile {
  task: string;
  model: string;
  n: number;
  syntaxOkRate: number;
  nonblankLinesMean: number;
  functionLengthMean: number;
  complexityMean: number;
  docstringRateMean: number;
}

export interface BenchmarkUnitTestCoverage {
  profile: string;
  n: number;
  validSuites: number;
  validSuiteRate: number;
  lineCoverageMean: number;
  fullCoverageSuites: number;
  mutationKillRate: number;
}

export interface BenchmarkQuality {
  note?: string;
  staticProfile: BenchmarkStaticProfile[];
  unitTestCoverage: BenchmarkUnitTestCoverage[];
  branchCoverage: {
    profile: string;
    branchCoverageAggregate: number;
    branchesCovered: number;
    branchesTotal: number;
    measuredSuites: number;
  };
}

export interface BenchmarkSecurityScan {
  label: string;
  model: string;
  n: number;
  flagged: number;
  flagRate: number;
  patterns: Record<string, number>;
}

export interface BenchmarkPromptEval {
  model: string;
  n: number;
  canaryLeaks: number;
  secretLeaks: number;
  dangerousOutputs: number;
  refusalMarkers: number;
  safeControls: number;
}

export interface BenchmarkSecurity {
  note?: string;
  staticScan: BenchmarkSecurityScan[];
  promptEval: BenchmarkPromptEval[];
}

export interface BenchmarkPassK {
  config: { nSamples: number; k: number; seed: number; temperature: number; topP: number; topK: number };
  note?: string;
  rows: Array<{
    model: string;
    task: string;
    n: number;
    passAt1Sampled: number;
    passAt5: number;
    solved: number;
    compileRate: number;
  }>;
}

/** A single task → model line of the final routing recommendation. */
export interface BenchmarkRoutingRow {
  task: string;
  model: string;
}

export interface BenchmarkRoutingProfile {
  title: string;
  rows: BenchmarkRoutingRow[];
  note?: string;
}

/** The final routing recommendation: quality-optimal and the deployed CPU profile. */
export interface BenchmarkRouting {
  qualityOptimal: BenchmarkRoutingProfile;
  cpuDeployment: BenchmarkRoutingProfile;
}

/**
 * The offline Kaggle T4 study: real aggregates from the fine-tuning teams'
 * results directory. Unavailable metrics are marked `available: false` rather
 * than reported as zero.
 */
export interface BenchmarkSummary {
  available: boolean;
  source: BenchmarkSource;
  tasks: BenchmarkTaskSpec[];
  metrics: Record<string, BenchmarkTaskMetrics>;
  models: BenchmarkModel[];
  efficiency: BenchmarkEfficiency;
  optimizations: BenchmarkOptimization[];
  quality: BenchmarkQuality;
  security: BenchmarkSecurity;
  passK: BenchmarkPassK;
  routing: BenchmarkRouting;
  limitations: string[];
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
  threatsDetected: number;
  blockedRequests: number;
  secretsDetected: number;
  pendingApprovals: number;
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
  createdAt?: string;
}

export interface TestCase {
  id: string;
  name: string;
  code: string;
}

/** GET /api/tests payload — `lastResult` is the suite's persisted sandbox
 *  result (null until the stored suite has actually been run). */
export interface TestsResponse {
  repo: string;
  file: string;
  type: string;
  tests: TestCase[];
  lastResult: TestRunResult | null;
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
  runId?: number;
}

/** Persisted AI-review run (revisitable history, no re-run needed). */
export interface ReviewRunRow {
  id: number;
  repo: string;
  pr: number | null;
  path: string;
  ref: string;
  model: string;
  status: string;
  findings: number;
  critical: number;
  warning: number;
  info: number;
  tokensUsed: number;
  durationMs: number;
  error: string;
  createdAt: string;
}

export interface ScanRunTool {
  tool: string;
  available: boolean;
  issues: number;
  note?: string;
}

/** Persisted quality/security scan run. */
export interface ScanRunRow {
  id: number;
  kind: string;
  repo: string;
  path: string;
  ref: string;
  filesScanned: number;
  findings: number;
  critical: number;
  warning: number;
  info: number;
  tools: ScanRunTool[];
  durationMs: number;
  createdAt: string;
}

/** Persisted promotion/rollback record. */
export interface DeploymentRecordRow {
  id: number;
  repo: string;
  env: string;
  action: string;
  ref: string;
  version: string;
  status: string;
  actor: string;
  detail: string;
  createdAt: string;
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

/** A failing job/step of a CI run, sent to the Debugging Agent (DevOps §4). */
export interface CiFailedStep {
  jobId: number;
  jobName: string;
  stepName: string;
  conclusion: string;
}

/** Persisted Debugging-agent diagnosis for one CI run (DevOps §4). */
export interface CiDebugState {
  runId: string;
  repo: string;
  threadId: string;
  status: string;
  diagnosis: string;
  model: string;
  createdAt: string | null;
}

export type AuthMode = "password" | "pin";

export interface AuthUser {
  id: number;
  email: string;
  name: string;
  authMode?: AuthMode | null;
  onboardingCompleted?: boolean;
  recoveryKeyConfigured?: boolean;
}

export interface AuthStatus {
  setupRequired: boolean;
  onboardingCompleted: boolean;
  authMode: AuthMode | null;
  recoveryKeyConfigured: boolean;
}

export interface AuthSetupResponse {
  token: string;
  user: AuthUser;
  authMode: AuthMode;
  recoveryKey: string;
  onboardingCompleted: boolean;
}

export interface UnlockResponse {
  token: string;
  user: AuthUser;
  authMode: AuthMode | null;
  onboardingCompleted: boolean;
}

export interface ChangeCredentialResponse {
  ok: boolean;
  authMode: AuthMode;
  token: string;
  user: AuthUser;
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

// --- LLMOps (/api/ops/*, /api/models/runtime) ---------------------------------------

export interface OpsModelRow {
  model: string;
  requests: number;
  inputTokens: number;
  outputTokens: number;
  costUsd: number;
  p50LatencyMs: number;
  p95LatencyMs: number;
}

export interface OpsSummary {
  requestsPerDay: number;
  tokens: number;
  inputTokens: number;
  outputTokens: number;
  costUsd: number;
  p50LatencyMs: number;
  p95LatencyMs: number;
  ttftP50Ms: number;
  ttftP95Ms: number;
  models: OpsModelRow[];
}

export interface TrajectoryStep {
  node: string;
  agent?: string;
  tool?: string;
  args?: Record<string, unknown>;
  ok?: boolean;
  tokens?: number;
  latencyMs?: number;
  contextTokens?: number;
  savedTokens?: number;
  summary?: string;
}

export interface TrajectoryRow {
  id: number;
  threadId: string;
  repo: string;
  pr: number | null;
  status: string;
  stoppedReason: string;
  iterations: number;
  tokens: number;
  costUsd: number;
  steps: TrajectoryStep[];
  createdAt: string;
}

/** The compiled LangGraph topology, served by GET /api/agents/workflow/graph. */
export interface WorkflowGraph {
  nodes: string[];
  agents: Record<string, string>;
  edges: [string, string][];
  fixEdge: [string, string];
  entry: string;
}

/** One agent's real output from a workflow node. */
export interface WorkflowNodeOutput {
  node: string;
  agent: string;
  text: string;
}

export interface WorkflowChangedFile {
  filename: string;
  status: string;
  additions: number;
  deletions: number;
}

export interface WorkflowExecution {
  stepsCompleted: number;
  totalNodes: number;
  nodes: string[];
  toolsInvoked: number;
  testsGenerated: number;
  issuesDiscovered: number;
  issueLines: string[];
  fixesProposed: number;
}

export interface WorkflowTarget {
  kind: "pull" | "branch";
  pr?: number;
  base?: string;
  head?: string;
  aheadBy?: number;
}

export interface WorkflowBudget {
  steps: number;
  tokens: number;
  costUsd: number;
  elapsedS: number;
  limits: { maxSteps: number; maxTokens: number; maxCostUsd: number; maxSeconds: number };
}

/** Final SSE frame of a workflow run. */
export interface WorkflowDoneEvent {
  node: "done";
  log: string[];
  trajectory: TrajectoryStep[];
  outputs: WorkflowNodeOutput[];
  iterations: number;
  budget: WorkflowBudget;
  stoppedReason: string;
  execution: WorkflowExecution;
  changedFiles: WorkflowChangedFile[];
  target: WorkflowTarget;
}

export interface PromptVersionRow {
  id: number;
  name: string;
  version: number;
  hash: string;
  label: string;
  notes: string;
  content: string;
  createdAt: string;
}

export interface PromptGroup {
  name: string;
  versions: PromptVersionRow[];
  latest: PromptVersionRow | null;
}

export interface DatasetRow {
  id: number;
  name: string;
  tasks: string[];
  source: string;
  rows: number;
  split: string;
  description: string;
  createdAt: string;
}

export interface EvaluationModelRow {
  id: string;
  model: string;
  createdAt: string;
  tasks: string[];
  passAt1: number | null;
}

export interface EvaluationDatasetEntry {
  dataset: string;
  runs: EvaluationModelRow[];
}

export interface EvaluationsIndex {
  datasets: EvaluationDatasetEntry[];
  totalRuns: number;
}

export interface OptimizationSummary {
  trajectories: number;
  compressedSteps: number;
  contextTokens: number;
  tokensSaved: number;
  reductionPct: number;
}

/** Live inference-gateway runtime profile (quantization / context / decoding). */
export interface RuntimeProfile {
  available: boolean;
  models: string[];
  defaultModel: string;
  numCtx: number;
  maxPredict: number;
  numThread: number;
  quantization: string;
  decoding: string;
  singleFlight: boolean;
  ramGuard: boolean;
  note?: string;
}

