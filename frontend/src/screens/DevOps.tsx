import { useEffect, useRef, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { useSearchParams } from "react-router-dom";
import { Button } from "../components/Button";
import { Card } from "../components/Card";
import { CodeBlock, Prose } from "../components/CodeBlock";
import { EmptyState } from "../components/EmptyState";
import { Icon } from "../components/Icon";
import { Modal } from "../components/Modal";
import { PageHeader } from "../components/PageHeader";
import { Pill } from "../components/Pill";
import { Skeleton, SkeletonTable } from "../components/Skeleton";
import { ErrorState, QueryError } from "../components/ErrorState";
import { Toggle } from "../components/Toggle";
import { useToast } from "../components/Toast";
import { ApiError, apiPost, apiPut, errorMessage, sseUrl, streamPost } from "../api/client";
import { useCiDebug, useCiRuns, useDeployHistory, useEnvironments, usePipeline } from "../api/queries";
import { useActiveRepo, useActiveRepoPending } from "../lib/useActiveRepo";
import { useSSE } from "../lib/sse";
import type { CiFailedStep, CiRun } from "../api/types";

export default function DevOps() {
  const [searchParams, setSearchParams] = useSearchParams();
  const repo = useActiveRepo();
  const repoPending = useActiveRepoPending();
  const repoName = repo?.fullName ?? "";
  const [runId, setRunId] = useState<string | null>(searchParams.get("run") ?? null);
  const [step, setStep] = useState("");
  const [detail, setDetail] = useState<CiRun | null>(null);
  const [deploying, setDeploying] = useState<string | null>(null);
  const [debugPhase, setDebugPhase] = useState<"idle" | "running" | "done" | "error">("idle");
  const [debugText, setDebugText] = useState("");
  const [debugError, setDebugError] = useState<ApiError | null>(null);
  const [debugFailedSteps, setDebugFailedSteps] = useState<CiFailedStep[]>([]);
  const [rerunning, setRerunning] = useState(false);
  const debugAbortRef = useRef<AbortController | null>(null);
  const toast = useToast();
  const qc = useQueryClient();

  const runsQuery = useCiRuns(repoName);
  const runsData = runsQuery.data;
  const runsError = runsQuery.isError;
  const runsErr = runsQuery.error;
  // Initial-load only: refetch/poll keeps the table (this query polls every 5s).
  const runsPending = runsQuery.isPending;
  const runs = runsData?.runs ?? [];

  useEffect(() => {
    if (!runs.length) {
      setRunId(null);
      return;
    }
    if (!runId || !runs.some((r) => r.id === runId)) setRunId(runs[0].id);
  }, [runs, runId]);

  const pipelineQuery = usePipeline(repoName, runId);
  const pipeline = pipelineQuery.data;
  const pipelineError = pipelineQuery.isError;
  const pipelineErr = pipelineQuery.error;
  const pipelinePending = pipelineQuery.isPending && !!runId;
  const steps = pipeline?.steps ?? [];

  useEffect(() => {
    if (!steps.length) {
      setStep("");
      return;
    }
    if (!step || !steps.some((s) => s.name === step)) setStep(steps[0].name);
  }, [steps, step]);

  const logPath =
    repoName && runId && step
      ? sseUrl(`/api/ci/runs/${runId}/logs?${new URLSearchParams({ repo: repoName, step }).toString()}`)
      : null;
  useEffect(() => {
    const next = new URLSearchParams(searchParams);
    if (runId) next.set("run", runId);
    else next.delete("run");
    if (next.toString() !== searchParams.toString()) {
      setSearchParams(next, { replace: true });
    }
  }, [runId, searchParams, setSearchParams]);

  const { events, done: logDone, error: logStreamError } = useSSE(logPath);
  const logRef = useRef<HTMLPreElement>(null);
  const lines = (events as Array<{ line?: string }>).filter((e) => e?.line).map((e) => e.line as string);
  const logErrorEvent = (events as Array<{ error?: { message?: string; code?: string } }>).find((e) => e?.error);
  const logErrorMsg = logErrorEvent?.error?.message ?? logErrorEvent?.error?.code ?? logStreamError;

  useEffect(() => {
    logRef.current?.scrollTo({ top: logRef.current.scrollHeight });
  }, [lines.length]);

  const envsQuery = useEnvironments();
  const envsData = envsQuery.data;
  const deployQuery = useDeployHistory(repoName);
  const deployHistory = deployQuery.data;

  const doneCount = steps.filter((s) => s.state === "done").length;
  const activeIdx = steps.findIndex((s) => s.state === "active");
  const progressPct = steps.length ? ((doneCount + (activeIdx >= 0 ? 0.5 : 0)) / steps.length) * 100 : 0;

  const debugQuery = useCiDebug(repoName, runId);
  const persistedDiagnosis = debugQuery.data?.diagnosis ?? "";
  const selectedRun = runs.find((r) => r.id === runId) ?? null;
  const isFailed = selectedRun?.conclusion === "failure";

  // A different run means a fresh failure context — drop the previous stream.
  useEffect(() => {
    debugAbortRef.current?.abort();
    debugAbortRef.current = null;
    setDebugPhase("idle");
    setDebugText("");
    setDebugError(null);
    setDebugFailedSteps([]);
  }, [runId]);

  async function promote(env: string) {
    if (!repo || deploying) return;
    setDeploying(`promote:${env}`);
    try {
      const res = await apiPost<{ approvalId: number }>("/api/deploy/promote", {
        env,
        repo: repo.fullName,
        ref: repo.defaultBranch,
      });
      await Promise.all([
        qc.invalidateQueries({ queryKey: ["approvals"] }),
        qc.invalidateQueries({ queryKey: ["security-counts"] }),
        qc.invalidateQueries({ queryKey: ["audit"] }),
        qc.invalidateQueries({ queryKey: ["dashboard"] }),
      ]);
      toast(`Promotion pending approval #${res.approvalId} — check Security`, "success");
    } catch (err) {
      toast(errorMessage(err), "error");
    } finally {
      setDeploying(null);
    }
  }

  async function rollback(env: string) {
    if (!repo || deploying) return;
    setDeploying(`rollback:${env}`);
    try {
      const res = await apiPost<{ approvalId: number }>("/api/deploy/rollback", {
        env,
        repo: repo.fullName,
        ref: repo.defaultBranch,
      });
      await Promise.all([
        qc.invalidateQueries({ queryKey: ["approvals"] }),
        qc.invalidateQueries({ queryKey: ["security-counts"] }),
        qc.invalidateQueries({ queryKey: ["audit"] }),
        qc.invalidateQueries({ queryKey: ["dashboard"] }),
      ]);
      toast(`Rollback pending approval #${res.approvalId} — check Security`, "success");
    } catch (err) {
      toast(errorMessage(err), "error");
    } finally {
      setDeploying(null);
    }
  }

  async function toggleAutoDebug(enabled: boolean) {
    if (!repo) return;
    try {
      await apiPut(`/api/repos/${repo.id}/settings/auto-debug`, { enabled });
      await qc.invalidateQueries({ queryKey: ["repos"] });
      toast(`Auto-debug ${enabled ? "enabled" : "disabled"}`);
    } catch (err) {
      toast(errorMessage(err), "error");
    }
  }

  async function runDebug() {
    if (!repoName || !runId || debugPhase === "running") return;
    setDebugPhase("running");
    setDebugText("");
    setDebugError(null);
    setDebugFailedSteps([]);
    const controller = new AbortController();
    debugAbortRef.current = controller;
    try {
      await streamPost(
        `/api/ci/runs/${runId}/debug`,
        { repo: repoName },
        (ev) => {
          if (ev === "[DONE]") return;
          const e = ev as { phase?: string; failedSteps?: CiFailedStep[]; delta?: string };
          if (e.phase === "context") {
            setDebugFailedSteps(e.failedSteps ?? []);
            return;
          }
          if (typeof e.delta === "string") setDebugText((prev) => prev + e.delta);
        },
        controller.signal,
      );
      setDebugPhase((p) => (p === "running" ? "done" : p));
    } catch (err) {
      if (controller.signal.aborted) {
        setDebugPhase("idle");
        return;
      }
      setDebugError(err instanceof ApiError ? err : new ApiError(errorMessage(err), "INTERNAL", 0));
      setDebugPhase("error");
    } finally {
      debugAbortRef.current = null;
      void qc.invalidateQueries({ queryKey: ["ci-debug", repoName, runId] });
      void qc.invalidateQueries({ queryKey: ["agent-status"] });
      void qc.invalidateQueries({ queryKey: ["dashboard"] });
    }
  }

  function stopDebug() {
    debugAbortRef.current?.abort();
    debugAbortRef.current = null;
    setDebugPhase("idle");
  }

  async function rerun() {
    if (!repoName || !runId || rerunning) return;
    setRerunning(true);
    try {
      await apiPost(`/api/ci/runs/${runId}/rerun`, { repo: repoName });
      toast("Re-run requested on GitHub Actions", "success");
      void qc.invalidateQueries({ queryKey: ["ci-runs", repoName] });
    } catch (err) {
      toast(errorMessage(err), "error");
    } finally {
      setRerunning(false);
    }
  }

  return (
    <div className="flex flex-col gap-6 lg:gap-8">
      <PageHeader
        title="DevOps"
        description="Pipeline progress, automated debugging and deployment history. The stepper leads; environments, automation and run history follow in a side rail."
      />

      <Card
        title="Pipeline"
        subtitle={runId ? `${runId} · ${pipeline?.run.branch ?? ""}` : repoName || "no repository"}
        icon="rocket"
      >
        {!repoName &&
          (repoPending ? (
            <Skeleton className="h-9 w-3/4 rounded-lg" />
          ) : (
            <EmptyState title="No repository" hint="Connect GitHub from the Dashboard." icon="git-branch" />
          ))}
        {repoName && runsPending && (
          <div role="status" aria-label="Loading">
            <span className="sr-only">Loading pipeline…</span>
            <div className="flex flex-wrap items-center gap-1.5">
              {Array.from({ length: 4 }).map((_, i) => (
                <Skeleton key={i} className="h-8 w-24 rounded-lg" />
              ))}
            </div>
            <Skeleton className="mt-3 h-1 w-full rounded-full" />
          </div>
        )}
        {repoName && runsError && (
          <QueryError error={runsErr} onRetry={() => void runsQuery.refetch()} title="Couldn't load pipeline runs" />
        )}
        {repoName && !runsPending && !runsError && !runs.length && (
          <EmptyState
            title="No GitHub Actions runs"
            hint={`${repoName} has no workflow runs recorded by GitHub yet.`}
            icon="rocket"
          />
        )}
        {pipelineError && (
          <div className="mt-2">
            <QueryError error={pipelineErr} onRetry={() => void pipelineQuery.refetch()} title="Couldn't load pipeline steps" />
          </div>
        )}
        {repoName && pipelinePending && !steps.length && !pipelineError && (
          <div className="mt-2" role="status" aria-label="Loading">
            <span className="sr-only">Loading pipeline steps…</span>
            <div className="flex flex-wrap items-center gap-1.5">
              {Array.from({ length: 4 }).map((_, i) => (
                <Skeleton key={i} className="h-8 w-24 rounded-lg" />
              ))}
            </div>
            <Skeleton className="mt-3 h-1 w-full rounded-full" />
          </div>
        )}
        {!!steps.length && (
          <>
            <div className="flex flex-wrap items-center gap-1">
              {steps.map((s, i) => (
                <div key={s.name} className="flex items-center gap-1">
                  <button
                    onClick={() => setStep(s.name)}
                    className={`flex items-center gap-2 rounded-lg border px-3 py-1.5 text-xs font-medium ${
                      step === s.name ? "border-alav/40 bg-alav font-semibold text-ink" : "border-line bg-raised/40 text-slate-300 hover:bg-hover hover:text-fg"
                    }`}
                  >
                    <span
                      className={`flex h-4 w-4 items-center justify-center rounded-full text-white ${
                        s.state === "done"
                          ? "bg-success"
                          : s.state === "active"
                            ? "bg-warn animate-pulse"
                            : "bg-press"
                      }`}
                    >
                      {s.state === "done" ? (
                        <Icon name="check" size={10} strokeWidth={3} />
                      ) : s.state === "active" ? (
                        <Icon name="loader" size={10} strokeWidth={3} className="animate-spin" />
                      ) : null}
                    </span>
                    {s.name}
                  </button>
                  {i < steps.length - 1 && <Icon name="chevron-right" size={13} className="text-slate-600" />}
                </div>
              ))}
            </div>
            <div className="mt-3 h-1 w-full overflow-hidden rounded-full bg-white/[0.08]">
              <div className={`h-1 rounded-full ${activeIdx >= 0 ? "bg-warn" : "bg-success"}`} style={{ width: `${progressPct}%` }} />
            </div>
          </>
        )}
      </Card>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <div className="flex min-w-0 flex-col gap-6 lg:col-span-8">
          <Card title="Step output" subtitle={step || "no step"} icon="terminal">
            <pre
              ref={logRef}
              className="h-48 overflow-auto rounded-xl border border-line bg-raised/60 p-3 font-mono text-xs leading-relaxed text-slate-100"
            >
              {lines.length
                ? lines.join("\n")
                : logErrorMsg
                  ? `[error] ${logErrorMsg}`
                  : step
                    ? logDone
                      ? "No log output returned for this step."
                      : "streaming…"
                    : "No GitHub Actions job selected."}
            </pre>
          </Card>

          <Card
            title="Automated debugging"
            subtitle={
              runId
                ? `${runId} · ${selectedRun?.conclusion ?? selectedRun?.status ?? ""}`
                : repoName || "no repository"
            }
            icon="sparkles"
          >
            {!repoName && (
              repoPending ? (
                <Skeleton className="h-16 w-full rounded-xl" />
              ) : (
                <EmptyState title="No repository" hint="Connect GitHub from the Dashboard." icon="git-branch" />
              )
            )}
            {repoName && !runId && (
              <EmptyState
                title="No run selected"
                hint="Select a workflow run in the rail to diagnose a failure or re-run the pipeline."
                icon="sparkles"
              />
            )}
            {repoName && !!runId && (
              <div className="flex flex-col gap-3">
                <div className="flex flex-wrap items-center gap-2">
                  {debugPhase === "running" ? (
                    <Button variant="danger" size="sm" icon="x" onClick={stopDebug}>
                      Stop
                    </Button>
                  ) : (
                    <Button
                      variant="primary"
                      size="sm"
                      icon="sparkles"
                      onClick={() => void runDebug()}
                      disabled={!isFailed}
                    >
                      Diagnose failure
                    </Button>
                  )}
                  <Button
                    variant="secondary"
                    size="sm"
                    icon="rotate-ccw"
                    loading={rerunning}
                    disabled={rerunning}
                    onClick={() => void rerun()}
                  >
                    Re-run pipeline
                  </Button>
                  {debugPhase === "running" && (
                    <span className="flex items-center gap-1.5 text-xs text-slate-400">
                      <Icon name="loader" size={12} className="animate-spin" /> Debugging agent working…
                    </span>
                  )}
                </div>

                {!isFailed && debugPhase !== "running" && !persistedDiagnosis && (
                  <p className="text-xs text-slate-500">
                    This run did not fail — automated debugging is triggered by failed runs. You can still re-run the pipeline.
                  </p>
                )}

                {!!debugFailedSteps.length && (
                  <div className="flex flex-wrap gap-1.5">
                    {debugFailedSteps.map((f, i) => (
                      <Pill key={`${f.jobId}-${i}`} label={`${f.jobName} / ${f.stepName} · ${f.conclusion}`} tone="danger" />
                    ))}
                  </div>
                )}

                {debugPhase === "error" && debugError && (
                  <ErrorState error={debugError} onRetry={() => void runDebug()} />
                )}

                {(() => {
                  const content = debugText || persistedDiagnosis;
                  if (content) return <Diagnosis content={content} />;
                  if (debugPhase === "running") {
                    return <p className="text-xs text-slate-400">Streaming diagnosis…</p>;
                  }
                  if (debugPhase === "error") return null;
                  if (debugQuery.isError) {
                    return (
                      <QueryError
                        error={debugQuery.error}
                        onRetry={() => void debugQuery.refetch()}
                        title="Couldn't load saved diagnosis"
                      />
                    );
                  }
                  if (isFailed) {
                    return (
                      <p className="text-xs text-slate-500">
                        Failure detected. Run the Debugging Agent to get the root cause, evidence, and a proposed fix.
                      </p>
                    );
                  }
                  return null;
                })()}

                {debugPhase === "done" && (
                  <p className="text-[11px] text-slate-500">
                    Diagnosis saved{debugQuery.data?.model ? ` · ${debugQuery.data.model}` : ""} — re-read from storage on reload.
                  </p>
                )}
              </div>
            )}
          </Card>
        </div>

        <div className="flex min-w-0 flex-col gap-6 lg:col-span-4">
          <Card title="Environments" icon="layers">
            {envsQuery.isPending ? (
              <div className="flex flex-col gap-2" role="status" aria-label="Loading">
                <span className="sr-only">Loading environments…</span>
                {Array.from({ length: 3 }).map((_, i) => (
                  <div key={i} className="rounded-xl border border-line bg-raised/40 p-3">
                    <div className="flex items-center justify-between">
                      <Skeleton className="h-4 w-24" />
                      <Skeleton className="h-4 w-14" />
                    </div>
                    <Skeleton className="mt-2 h-3.5 w-32" />
                    <Skeleton className="mt-2 flex h-6 w-36 rounded-md" />
                  </div>
                ))}
              </div>
            ) : envsQuery.isError ? (
              <QueryError error={envsQuery.error} onRetry={() => void envsQuery.refetch()} title="Couldn't load environments" />
            ) : (
            <ul className="flex flex-col gap-2">
              {(envsData?.environments ?? []).map((e) => (
                <li key={e.name} className="rounded-xl border border-line bg-raised/50 p-3 text-xs">
                  <div className="flex items-center justify-between">
                    <span className="font-semibold text-slate-200">{e.name}</span>
                    <span className={e.health === "healthy" ? "text-success" : e.health === "degraded" ? "text-warn" : "text-slate-400"}>
                      {e.health}
                    </span>
                  </div>
                  <div className="mt-1 font-mono text-slate-400">{e.version || "—"}</div>
                  {e.url ? (
                    <a
                      href={e.url}
                      target="_blank"
                      rel="noreferrer"
                      className="mt-1.5 inline-flex max-w-full items-center gap-1 font-medium text-brand-300 hover:text-brand-200"
                      title={`Open deployed ${e.name} app`}
                    >
                      <Icon name="arrow-up-right" size={12} className="shrink-0" />
                      <span className="break-all">{e.url}</span>
                    </a>
                  ) : (
                    <div className="mt-1.5 text-slate-500">No deployed URL configured</div>
                  )}
                  <div className="mt-2 flex flex-wrap gap-2">
                    <Button
                      size="xs"
                      variant="secondary"
                      loading={deploying === `rollback:${e.name}`}
                      disabled={!repo || !!deploying}
                      onClick={() => rollback(e.name)}
                    >
                      Rollback
                    </Button>
                    {e.name === "production" && (
                      <Button
                        size="xs"
                        variant="primary"
                        icon="rocket"
                        loading={deploying === `promote:${e.name}`}
                        disabled={!repo || !!deploying}
                        onClick={() => promote(e.name)}
                      >
                        Promote
                      </Button>
                    )}
                  </div>
                </li>
              ))}
              {!envsData?.environments.length && (
                <li>
                  <EmptyState title="No environments" icon="layers" />
                </li>
              )}
            </ul>
            )}
          </Card>

          <Card title="Automation" icon="zap">
            <div className="flex items-center justify-between text-xs">
              <span className="text-slate-300">Auto-trigger Debugging Agent on failure</span>
              {repoPending ? (
                <Skeleton className="h-5 w-9 shrink-0 rounded-full" />
              ) : (
                <Toggle checked={repo?.autoDebug ?? false} onChange={toggleAutoDebug} label="auto-debug" />
              )}
            </div>
            <p className="mt-2 text-xs text-slate-500">
              {repoPending ? "Loading repository…" : <>Persists per repo · {repo?.fullName ?? "no repo"}</>}
            </p>
          </Card>

          <Card title="Recent runs" icon="clock">
            {runsPending && <SkeletonTable rows={4} colWidths="2fr 1fr 1fr 1fr" />}
            {runsError && (
              <QueryError error={runsErr} onRetry={() => void runsQuery.refetch()} title="Couldn't load recent runs" />
            )}
            <div className={`overflow-x-auto ${runsPending ? "hidden" : ""}`}>
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="text-[10px] uppercase tracking-[0.16em] text-slate-400">
                  <th className="py-2">Workflow</th>
                  <th>Branch</th>
                  <th>SHA</th>
                  <th>Conclusion</th>
                </tr>
              </thead>
              <tbody>
                {runs.map((r) => (
                  <tr
                    key={r.id}
                    className={`cursor-pointer border-t border-line text-slate-300 hover:bg-hover/60 ${
                      r.id === runId ? "bg-slate-500/10" : ""
                    }`}
                    onClick={() => {
                      setRunId(r.id);
                      setDetail(r);
                    }}
                  >
                    <td className="py-2 font-medium text-slate-100">{r.name}</td>
                    <td>{r.branch}</td>
                    <td className="font-mono text-xs text-slate-400">{r.sha}</td>
                    <td
                      className={`font-medium ${
                        r.conclusion === "success" ? "text-success" : r.conclusion === "failure" ? "text-danger" : "text-slate-400"
                      }`}
                    >
                      {r.conclusion ?? r.status}
                    </td>
                  </tr>
                ))}
                {!runsPending && !runs.length && (
                  <tr>
                    <td colSpan={4} className="py-6">
                      <EmptyState title="No recent runs" hint={repoName ? `${repoName} has no workflow runs.` : undefined} icon="rocket" />
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
            </div>
          </Card>
        </div>
      </div>

      <Card
        title="Deployment history"
        subtitle={repoName ? (deployHistory ? `${deployHistory.length} records · persisted` : "…") : "no repository"}
        icon="rocket"
      >
        {!repoName &&
          (repoPending ? (
            <SkeletonTable rows={3} colWidths="2fr 0.8fr 1fr 1fr 1fr 0.9fr" />
          ) : (
            <EmptyState title="No repository" hint="Select a repository to see its promotion/rollback history." icon="git-branch" />
          ))}
        {repoName && deployQuery.isError && (
          <QueryError error={deployQuery.error} onRetry={() => void deployQuery.refetch()} title="Couldn't load deployment history" />
        )}
        {repoName && deployHistory == null && !deployQuery.isError && (
          <SkeletonTable rows={3} colWidths="2fr 0.8fr 1fr 1fr 1fr 0.9fr" />
        )}
        {repoName && deployHistory != null && !deployHistory.length && (
          <EmptyState
            title="No deployments yet"
            hint="Promote an environment (then approve it on Security) — every deployment is recorded here."
            icon="rocket"
          />
        )}
        {repoName && !!deployHistory?.length && (
          <div className="overflow-auto rounded-xl border border-line">
            <table className="w-full text-left text-xs">
              <thead className="bg-raised/60">
                <tr className="text-[10px] uppercase tracking-[0.14em] text-slate-400">
                  <th className="px-3 py-2">When</th>
                  <th className="px-3 py-2">Env</th>
                  <th className="px-3 py-2">Action</th>
                  <th className="px-3 py-2">Version</th>
                  <th className="px-3 py-2">Ref</th>
                  <th className="px-3 py-2">Status</th>
                </tr>
              </thead>
              <tbody>
                {deployHistory.map((d) => (
                  <tr key={d.id} className="border-t border-line">
                    <td className="px-3 py-2 font-mono text-slate-500">{d.createdAt.slice(0, 19).replace("T", " ")}</td>
                    <td className="px-3 py-2 text-slate-300">{d.env}</td>
                    <td className="px-3 py-2 text-slate-300">{d.action}</td>
                    <td className="px-3 py-2 font-mono text-slate-400">{d.version || "—"}</td>
                    <td className="px-3 py-2 font-mono text-slate-400">{d.ref || "—"}</td>
                    <td className="px-3 py-2">
                      <Pill label={d.status} tone={d.status === "deployed" ? "success" : "danger"} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      <Modal
        open={detail != null}
        title={`Run ${detail?.id ?? ""} · ${detail?.conclusion ?? detail?.status ?? ""}`}
        onClose={() => setDetail(null)}
      >
        <div className="flex flex-col gap-2 text-xs">
          <DetailRow k="Workflow" v={detail?.name} />
          <DetailRow k="Branch" v={detail?.branch} />
          <DetailRow k="SHA" v={detail?.sha} />
          <DetailRow k="Status" v={detail?.status} />
          <DetailRow k="Conclusion" v={detail?.conclusion ?? "—"} />
          <DetailRow k="Created" v={detail?.createdAt} />
          {detail?.url && (
            <a
              href={detail.url}
              target="_blank"
              rel="noreferrer"
              className="mt-2 inline-flex items-center gap-1 hover:text-brand-300 text-brand-300"
            >
              Open on GitHub <Icon name="arrow-up-right" size={12} />
            </a>
          )}
        </div>
      </Modal>
    </div>
  );
}

function DetailRow({ k, v }: { k: string; v?: string }) {
  return (
    <div className="flex items-center justify-between border-b border-line py-1.5">
      <span className="uppercase tracking-[0.14em] text-slate-500">{k}</span>
      <span className="text-slate-300">{v ?? "—"}</span>
    </div>
  );
}

/** Render the debug diagnosis: prose as text, fenced blocks as code. */
function Diagnosis({ content }: { content: string }) {
  const parts = content.split(/```(?:[a-zA-Z0-9_-]*)\n?/);
  return (
    <div className="flex flex-col gap-2 rounded-xl border border-line bg-raised/50 p-3.5">
      {parts.map((part, i) =>
        i % 2 === 1 ? (
          <CodeBlock key={i} code={part.replace(/\n$/, "")} />
        ) : part.trim() ? (
          <Prose key={i}>{part}</Prose>
        ) : null,
      )}
    </div>
  );
}
