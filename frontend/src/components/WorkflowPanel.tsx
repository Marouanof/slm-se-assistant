import { useEffect, useMemo, useRef, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { Button } from "./Button";
import { EmptyState } from "./EmptyState";
import { ErrorState } from "./ErrorState";
import { Icon } from "./Icon";
import { Skeleton, SkeletonText } from "./Skeleton";
import { useRepoBranches, useTrajectories, useWorkflowGraph } from "../api/queries";
import { ApiError, errorMessage, streamPost } from "../api/client";
import type { Agent, Repo, TrajectoryStep, WorkflowDoneEvent } from "../api/types";

type Phase = "idle" | "running" | "done" | "error";

interface Frame {
  node: string;
  agent: string;
  step?: TrajectoryStep;
}

/** `68` -> `1m 8s`; `4` -> `4s`. */
function fmtSeconds(s: number): string {
  if (!Number.isFinite(s) || s <= 0) return "0s";
  if (s < 60) return `${Math.round(s)}s`;
  return `${Math.floor(s / 60)}m ${Math.round(s % 60)}s`;
}

function fmtWhen(iso: string): string {
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? iso : d.toLocaleString();
}

const STATUS_TONE: Record<string, string> = {
  done: "text-success border-success/30 bg-success/10",
  stopped: "text-warn border-warn/30 bg-warn/10",
  error: "text-danger border-danger/30 bg-danger/10",
  running: "text-alav border-alav/30 bg-alav/10",
};

/**
 * Multi-Agent Workflow + Execution Results (imp.md AI Agents §4–5).
 *
 * Streams POST /api/agents/workflow/run and renders the real LangGraph
 * execution: the compiled graph topology (from /api/agents/workflow/graph),
 * which agent is executing, each transition, every agent's own output and the
 * errors — then the derived execution results from the run's real artifacts.
 */
export function WorkflowPanel({
  repos,
  agents,
  activeRepoName,
}: {
  repos: Repo[] | undefined;
  agents: Agent[] | undefined;
  activeRepoName: string;
}) {
  const qc = useQueryClient();
  const graphQuery = useWorkflowGraph();
  const graph = graphQuery.data;
  const history = useTrajectories(10);

  const [repoName, setRepoName] = useState(activeRepoName);
  const [head, setHead] = useState("");
  const [phase, setPhase] = useState<Phase>("idle");
  const [frames, setFrames] = useState<Frame[]>([]);
  const [activeNodes, setActiveNodes] = useState<string[]>([]);
  const [done, setDone] = useState<WorkflowDoneEvent | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [elapsed, setElapsed] = useState(0);
  const abortRef = useRef<AbortController | null>(null);
  const startRef = useRef<number | null>(null);

  const agentName = (id: string) => agents?.find((a) => a.id === id)?.name ?? id;

  // Follow the app's active repository until a run is in flight.
  useEffect(() => {
    if (phase === "idle") setRepoName(activeRepoName);
  }, [activeRepoName, phase]);

  const repo = repos?.find((r) => r.fullName === repoName) ?? repos?.[0];
  const branchesQuery = useRepoBranches(repo?.id);
  const base = repo?.defaultBranch ?? "main";
  const sourceBranches = useMemo(
    () => (branchesQuery.data ?? []).filter((b) => b.name !== base),
    [branchesQuery.data, base],
  );

  // Keep a valid source branch selected for the chosen repository.
  useEffect(() => {
    if (!sourceBranches.length) {
      setHead("");
      return;
    }
    if (!sourceBranches.some((b) => b.name === head)) setHead(sourceBranches[0].name);
  }, [sourceBranches, head]);

  useEffect(() => () => abortRef.current?.abort(), []);

  useEffect(() => {
    if (phase !== "running") return;
    const id = setInterval(() => {
      if (startRef.current) setElapsed((Date.now() - startRef.current) / 1000);
    }, 500);
    return () => clearInterval(id);
  }, [phase]);

  const successors = (node: string): string[] => {
    if (!graph) return [];
    const next = graph.edges.filter(([a]) => a === node).map(([, b]) => b);
    if (graph.fixEdge[0] === node) next.unshift(graph.fixEdge[1]);
    return next;
  };

  async function run() {
    if (!repo || !head || phase === "running") return;
    setPhase("running");
    setFrames([]);
    setDone(null);
    setError(null);
    setActiveNodes([graph?.entry ?? "plan"]);
    startRef.current = Date.now();
    setElapsed(0);
    const controller = new AbortController();
    abortRef.current = controller;
    try {
      await streamPost(
        "/api/agents/workflow/run",
        { repo: repo.fullName, base, head },
        (ev) => {
          if (ev === "[DONE]") return;
          const e = ev as Partial<WorkflowDoneEvent> & { node?: string; trajectory?: TrajectoryStep[] };
          const node = e.node;
          if (!node) return;
          if (node === "done") {
            const final = ev as WorkflowDoneEvent;
            setDone(final);
            setActiveNodes([]);
            setPhase("done");
            return;
          }
          const step = [...(e.trajectory ?? [])].reverse().find((s) => s.node === node);
          setFrames((prev) => [
            ...prev,
            { node, agent: graph?.agents[node] ?? "", step },
          ]);
          // The node just finished; the next node is now executing.
          setActiveNodes(successors(node).filter((n) => n !== undefined));
        },
        controller.signal,
      );
      setPhase((p) => (p === "running" ? "done" : p));
    } catch (err) {
      if (controller.signal.aborted) {
        setPhase("idle");
        setActiveNodes([]);
        return;
      }
      setError(err instanceof ApiError ? err : new ApiError(errorMessage(err), "INTERNAL", 0));
      setPhase("error");
    } finally {
      abortRef.current = null;
      void qc.invalidateQueries({ queryKey: ["ops-trajectories"] });
      void qc.invalidateQueries({ queryKey: ["agent-status"] });
      void qc.invalidateQueries({ queryKey: ["dashboard"] });
    }
  }

  function stop() {
    abortRef.current?.abort();
    setPhase("idle");
    setActiveNodes([]);
  }

  const stepFor = (node: string): TrajectoryStep | undefined => {
    const steps = done?.trajectory ?? frames.map((f) => f.step).filter(Boolean);
    return [...(steps as TrajectoryStep[])].reverse().find((s) => s.node === node);
  };
  const outputFor = (node: string): string | undefined =>
    done?.outputs.find((o) => o.node === node)?.text;
  const isDone = (node: string) => frames.some((f) => f.node === node);
  const isActive = (node: string) => activeNodes.includes(node);

  return (
    <div className="flex min-h-0 flex-1 flex-col gap-4 overflow-y-auto pr-1">
      {/* Launcher */}
      <div className="rounded-xl border border-line bg-raised/60 p-3.5">
        <div className="flex flex-wrap items-end gap-3">
          <label className="flex min-w-[180px] flex-1 flex-col gap-1">
            <span className="text-[10px] font-medium uppercase tracking-[0.14em] text-slate-500">Repository</span>
            <select
              aria-label="Workflow repository"
              className="h-9 rounded-[10px] border border-line bg-white/[0.035] px-3 text-sm text-slate-200 focus:border-alav/60 focus:outline-none disabled:opacity-50"
              value={repo?.fullName ?? ""}
              disabled={phase === "running" || !repos?.length}
              onChange={(e) => setRepoName(e.target.value)}
            >
              {(repos ?? []).map((r) => (
                <option key={r.id} value={r.fullName}>
                  {r.fullName}
                </option>
              ))}
            </select>
          </label>
          <label className="flex min-w-[180px] flex-1 flex-col gap-1">
            <span className="text-[10px] font-medium uppercase tracking-[0.14em] text-slate-500">
              Source branch (vs {base})
            </span>
            <select
              aria-label="Workflow source branch"
              className="h-9 rounded-[10px] border border-line bg-white/[0.035] px-3 text-sm text-slate-200 focus:border-alav/60 focus:outline-none disabled:opacity-50"
              value={head}
              disabled={phase === "running" || !sourceBranches.length}
              onChange={(e) => setHead(e.target.value)}
            >
              {sourceBranches.length ? (
                sourceBranches.map((b) => (
                  <option key={b.name} value={b.name}>
                    {b.name}
                  </option>
                ))
              ) : (
                <option value="">{branchesQuery.isPending ? "Loading branches…" : "No source branches"}</option>
              )}
            </select>
          </label>
          {phase === "running" ? (
            <Button variant="danger" size="md" icon="x" onClick={stop}>
              Stop
            </Button>
          ) : (
            <Button
              variant="primary"
              size="md"
              icon="play"
              onClick={() => void run()}
              disabled={!repo || !head}
            >
              Run workflow
            </Button>
          )}
        </div>
        {phase === "running" && (
          <p className="mt-2 flex items-center gap-2 text-xs text-slate-400" role="status">
            <Icon name="loader" size={13} className="animate-spin text-alav" />
            Running LangGraph workflow… {fmtSeconds(elapsed)}
          </p>
        )}
      </div>

      {/* Graph */}
      <div className="rounded-xl border border-line bg-raised/40 p-3.5">
        <div className="mb-2.5 flex items-center justify-between">
          <span className="text-[10px] font-medium uppercase tracking-[0.14em] text-slate-500">
            LangGraph execution
          </span>
          {phase === "running" && activeNodes[0] && (
            <span className="text-[11px] text-alav" aria-live="polite">
              executing: {agentName(graph?.agents[activeNodes[0]] ?? "")}
            </span>
          )}
        </div>
        {graphQuery.isError ? (
          <p className="text-xs text-danger">{errorMessage(graphQuery.error)}</p>
        ) : !graph ? (
          <Skeleton className="h-14 w-full" />
        ) : (
          <div className="flex flex-wrap items-stretch gap-1.5">
            {graph.nodes.map((node, i) => {
              const state = isActive(node) ? "active" : isDone(node) ? "done" : "pending";
              const s = stepFor(node);
              return (
                <div key={node} className="flex items-center gap-1.5">
                  <div
                    data-node={node}
                    data-state={state}
                    className={`flex min-w-[104px] flex-col rounded-lg border px-2.5 py-1.5 ${
                      state === "active"
                        ? "border-alav bg-alav/15 ring-2 ring-alav/40"
                        : state === "done"
                          ? "border-success/30 bg-success/10"
                          : "border-line bg-surface/70"
                    }`}
                  >
                    <span className="flex items-center gap-1.5 text-[11px] font-semibold text-slate-200">
                      {state === "done" ? (
                        <Icon name="check" size={11} className="text-success" />
                      ) : state === "active" ? (
                        <Icon name="loader" size={11} className="animate-spin text-alav" />
                      ) : (
                        <Icon name="dot" size={9} className="text-slate-600" />
                      )}
                      {node}
                    </span>
                    <span className="mt-0.5 truncate text-[10px] text-slate-500">
                      {agentName(graph.agents[node])}
                    </span>
                    {s?.tokens != null && (
                      <span className="mt-0.5 font-mono text-[9px] text-slate-500">
                        {s.tokens} tok · {fmtSeconds((s.latencyMs ?? 0) / 1000)}
                      </span>
                    )}
                  </div>
                  {i < graph.nodes.length - 1 && (
                    <Icon name="arrow-right" size={13} className="shrink-0 text-slate-600" />
                  )}
                </div>
              );
            })}
          </div>
        )}
        {graph && (
          <p className="mt-2 text-[10px] text-slate-500">
            Conditional edge: <span className="font-mono text-slate-400">{graph.fixEdge[0]}</span> →{" "}
            <span className="font-mono text-slate-400">{graph.fixEdge[1]}</span> taken when the review
            flags a defect (bounded fix loop).
          </p>
        )}
      </div>

      {error && <ErrorState error={error} onRetry={() => void run()} />}

      {done && (
        <>
          {done.stoppedReason && (
            <div className="rounded-xl border border-warn/30 bg-warn/[0.08] px-3.5 py-2.5 text-xs text-warn">
              Run stopped: {done.stoppedReason}
            </div>
          )}
          {done.target?.kind === "branch" && (
            <p className="text-xs text-slate-400">
              Change set:{" "}
              <span className="font-mono text-[11px] text-slate-300">
                {done.target.base}...{done.target.head}
              </span>{" "}
              ({done.target.aheadBy} commit{done.target.aheadBy === 1 ? "" : "s"} ahead)
            </p>
          )}

          {/* Execution results */}
          <div>
            <h3 className="mb-2 text-[10px] font-medium uppercase tracking-[0.14em] text-slate-500">
              Execution results
            </h3>
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
              {[
                { label: "Steps completed", value: `${done.execution.stepsCompleted}/${done.execution.totalNodes}` },
                { label: "Files analyzed", value: String(done.changedFiles.length) },
                { label: "Tests generated", value: String(done.execution.testsGenerated) },
                { label: "Issues discovered", value: String(done.execution.issuesDiscovered) },
                { label: "Fixes proposed", value: String(done.execution.fixesProposed) },
                { label: "Autonomous tools", value: String(done.execution.toolsInvoked) },
                { label: "Tokens", value: done.budget.tokens.toLocaleString() },
                { label: "Duration", value: fmtSeconds(done.budget.elapsedS) },
              ].map((m) => (
                <div key={m.label} className="rounded-lg border border-line bg-raised/60 px-3 py-2">
                  <p className="text-[10px] uppercase tracking-[0.1em] text-slate-500">{m.label}</p>
                  <p className="mt-0.5 font-mono text-sm text-slate-100">{m.value}</p>
                </div>
              ))}
            </div>
            {done.changedFiles.length > 0 && (
              <ul className="mt-2 flex flex-col gap-1">
                {done.changedFiles.map((f) => (
                  <li key={f.filename} className="flex items-center gap-2 text-[11px] text-slate-400">
                    <span className="rounded border border-line px-1 font-mono text-[9px] uppercase text-slate-500">
                      {f.status}
                    </span>
                    <span className="truncate font-mono text-slate-300">{f.filename}</span>
                    <span className="ml-auto shrink-0 text-success">+{f.additions}</span>
                    <span className="shrink-0 text-danger">-{f.deletions}</span>
                  </li>
                ))}
              </ul>
            )}
            {done.execution.issueLines.length > 0 && (
              <details className="mt-2 rounded-lg border border-line bg-surface/60">
                <summary className="cursor-pointer px-2.5 py-1.5 text-[10px] font-medium uppercase tracking-[0.14em] text-slate-400 hover:text-slate-300">
                  Issues flagged in agent analysis
                </summary>
                <ul className="flex flex-col gap-1 border-t border-line px-3 py-2">
                  {done.execution.issueLines.map((line, i) => (
                    <li key={i} className="text-[11px] text-slate-300">
                      {line}
                    </li>
                  ))}
                </ul>
              </details>
            )}
          </div>

          {/* Per-agent output */}
          <div>
            <h3 className="mb-2 text-[10px] font-medium uppercase tracking-[0.14em] text-slate-500">
              Agent outputs
            </h3>
            <div className="flex flex-col gap-2">
              {(graph?.nodes ?? done.execution.nodes).map((node) => {
                const text = outputFor(node);
                if (!text) return null;
                const s = stepFor(node);
                return (
                  <details key={node} className="rounded-lg border border-line bg-raised/50">
                    <summary className="flex cursor-pointer items-center gap-2 px-3 py-2 text-xs text-slate-300">
                      <Icon name="bot" size={13} className="text-slate-500" />
                      <span className="font-semibold text-slate-200">
                        {agentName(graph?.agents[node] ?? "")}
                      </span>
                      <span className="text-slate-500">· {node}</span>
                      {s?.tokens != null && (
                        <span className="ml-auto font-mono text-[10px] text-slate-500">
                          {s.tokens} tok · {fmtSeconds((s.latencyMs ?? 0) / 1000)}
                        </span>
                      )}
                    </summary>
                    <pre className="overflow-auto whitespace-pre-wrap border-t border-line px-3 py-2 text-[11px] leading-relaxed text-slate-300">
                      {text}
                    </pre>
                  </details>
                );
              })}
            </div>
          </div>
        </>
      )}

      {/* Transitions log */}
      {frames.length > 0 && (
        <div>
          <h3 className="mb-2 text-[10px] font-medium uppercase tracking-[0.14em] text-slate-500">
            Transitions
          </h3>
          <ol className="flex flex-col gap-1">
            {frames.map((f, i) => (
              <li key={i} className="flex items-center gap-2 text-[11px] text-slate-400">
                <Icon name="check" size={11} className="shrink-0 text-success" />
                <span className="font-mono text-slate-300">{f.node}</span>
                <span>→</span>
                <span>{agentName(f.agent)}</span>
                {f.step?.summary && (
                  <span className="truncate text-slate-500">— {f.step.summary}</span>
                )}
              </li>
            ))}
          </ol>
        </div>
      )}

      {phase === "idle" && !done && (
        <EmptyState
          title="No workflow run yet"
          hint={
            sourceBranches.length
              ? "Pick a source branch and run the multi-agent workflow."
              : "Select a repository that has more than one branch to run a workflow."
          }
          icon="zap"
        />
      )}

      {/* History */}
      <div>
        <h3 className="mb-2 text-[10px] font-medium uppercase tracking-[0.14em] text-slate-500">
          Recent workflow runs
        </h3>
        {history.isPending ? (
          <SkeletonText lines={3} />
        ) : !history.data?.trajectories.length ? (
          <p className="text-xs text-slate-500">No workflow runs recorded yet.</p>
        ) : (
          <ul className="flex flex-col gap-1">
            {history.data.trajectories.map((t) => (
              <li
                key={t.id}
                className="flex flex-wrap items-center gap-x-3 gap-y-1 rounded-lg border border-line bg-raised/50 px-3 py-2 text-[11px]"
              >
                <span
                  className={`rounded border px-1.5 py-0.5 text-[9px] font-semibold uppercase ${
                    STATUS_TONE[t.status] ?? "text-slate-400 border-line bg-hover"
                  }`}
                >
                  {t.status}
                </span>
                <span className="font-mono text-slate-300">{t.threadId.replace(/^workflow:/, "")}</span>
                <span className="text-slate-500">{t.steps.length} steps</span>
                <span className="text-slate-500">{t.tokens} tokens</span>
                <span className="ml-auto text-slate-500">{fmtWhen(t.createdAt)}</span>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}
