import { useEffect, useRef, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { useSearchParams } from "react-router-dom";
import { Button } from "../components/Button";
import { Card } from "../components/Card";
import { CodeBlock } from "../components/CodeBlock";
import { EmptyState } from "../components/EmptyState";
import { ErrorState } from "../components/ErrorState";
import { Icon } from "../components/Icon";
import { PageHeader } from "../components/PageHeader";
import { Select } from "../components/Select";
import { Skeleton, SkeletonField, SkeletonListRow } from "../components/Skeleton";
import { Tabs } from "../components/Tabs";
import { QueryError } from "../components/ErrorState";
import { useToast } from "../components/Toast";
import { ApiError, apiPost, errorMessage, streamPost } from "../api/client";
import { useCoverage, usePulls, useRepoTree, useTests } from "../api/queries";
import { useActiveRepo, useActiveRepoPending } from "../lib/useActiveRepo";
import { collectPythonFiles } from "../lib/tree";
import type { TestRunResult } from "../api/types";

const TABS = ["unit", "integration", "api", "regression"] as const;
type Tab = (typeof TABS)[number];

/** Validate the persisted last-run payload from GET /api/tests; a suite that
 *  was generated but never run (or a legacy `{}` row) yields null, not zeros. */
function toTestRunResult(raw: unknown): TestRunResult | null {
  if (typeof raw !== "object" || raw === null) return null;
  const r = raw as Record<string, unknown>;
  if (typeof r.passed !== "number" || typeof r.failed !== "number") return null;
  return {
    passed: r.passed,
    failed: r.failed,
    coverage: r.coverage == null ? null : Number(r.coverage),
    assertions: Number(r.assertions ?? 0),
    runtimeMs: Number(r.runtimeMs ?? 0),
    sandboxed: Boolean(r.sandboxed),
    output: typeof r.output === "string" ? r.output : undefined,
    errors: Number(r.errors ?? 0),
    collectionError: Boolean(r.collectionError),
  };
}

export default function Tests() {
  const [searchParams, setSearchParams] = useSearchParams();
  const initialTabRaw = searchParams.get("tab") ?? "unit";
  const initialTab: Tab = (TABS as readonly string[]).includes(initialTabRaw)
    ? (initialTabRaw as Tab)
    : "unit";
  const initialPrRaw = searchParams.get("pr");
  const initialPr = initialPrRaw && /^\d+$/.test(initialPrRaw) ? Number(initialPrRaw) : null;

  const [tab, setTab] = useState<Tab>(initialTab);
  const [expanded, setExpanded] = useState<string | null>(null);
  const [generating, setGenerating] = useState(false);
  const [committing, setCommitting] = useState(false);
  const [running, setRunning] = useState(false);
  const [progress, setProgress] = useState(0);
  const [step, setStep] = useState("");
  const [freshGate, setFreshGate] = useState<TestRunResult | null>(null);
  const [runError, setRunError] = useState<ApiError | null>(null);
  const [logs, setLogs] = useState<string[]>([]);
  const [logExpanded, setLogExpanded] = useState(false);
  const [selectedPr, setSelectedPr] = useState<number | null>(initialPr);
  const logPreRef = useRef<HTMLPreElement | null>(null);
  // Keep the log pinned to the latest line while streaming, unless the user
  // scrolled up to read earlier output.
  const logStickRef = useRef(true);
  const toast = useToast();
  const qc = useQueryClient();
  const abortRef = useRef<AbortController | null>(null);

  const repo = useActiveRepo();
  const repoPending = useActiveRepoPending();
  const repoName = repo?.fullName ?? "";
  const treeQuery = useRepoTree(repo?.id, repo?.defaultBranch);
  const tree = treeQuery.data;
  const treeError = treeQuery.error;
  const treePending = repoPending || treeQuery.isPending;
  const pullsQuery = usePulls(repo?.id, 20);
  const pulls = pullsQuery.data ?? [];
  const pythonFiles = tree ? collectPythonFiles(tree) : [];
  const [path, setPath] = useState(searchParams.get("path") ?? "");

  // Keep the selected file valid for the current repository.
  useEffect(() => {
    if (!pythonFiles.length) return;
    if (!path || !pythonFiles.some((f) => f.path === path)) {
      setPath(pythonFiles[0].path);
    }
  }, [pythonFiles, path]);

  // Persist tab/path/pr in the URL so refresh restores the exact suite view.
  useEffect(() => {
    const next = new URLSearchParams(searchParams);
    next.set("tab", tab);
    if (path) next.set("path", path);
    else next.delete("path");
    if (tab === "regression" && selectedPr != null) next.set("pr", String(selectedPr));
    else next.delete("pr");
    if (next.toString() !== searchParams.toString()) {
      setSearchParams(next, { replace: true });
    }
  }, [tab, path, selectedPr, searchParams, setSearchParams]);

  useEffect(() => {
    setFreshGate(null);
    setRunError(null);
    setLogs([]);
    setLogExpanded(false);
    logStickRef.current = true;
    setExpanded(null);
  }, [repo?.id, path, tab]);

  useEffect(() => {
    const el = logPreRef.current;
    if (el && logStickRef.current) el.scrollTop = el.scrollHeight;
  }, [logs, logExpanded]);

  const { data, isError: testsError, error: testsErr, isFetching } = useTests(repoName, path, tab);
  // Hydrate the result panel from the persisted last run so assertions,
  // runtime and pass/fail survive a page reload; a fresh RUN ALL in this
  // session takes precedence while it is streaming/showing.
  const gate = freshGate ?? toTestRunResult(data?.lastResult);
  // Live streamed lines win; after a reload the persisted last-run output is
  // the log. Either way the complete output is shown, not a capped excerpt.
  const displayLog = logs.length ? logs.join("\n") : (gate?.output ?? "");
  const displayLogLines = displayLog ? displayLog.split("\n").length : 0;

  async function copyLog() {
    try {
      await navigator.clipboard.writeText(displayLog);
      toast("Test output copied", "success");
    } catch {
      toast("Could not copy test output", "error");
    }
  }
  const coverageQuery = useCoverage(repoName, path);
  const coverage = coverageQuery.data;
  const coveragePending = !!path && coverageQuery.isPending && !gate;

  const coverageValue = gate?.coverage ?? coverage?.coverage ?? null;
  const coveragePct = coverageValue != null ? coverageValue * 100 : null;

  useEffect(() => () => abortRef.current?.abort(), []);

  async function generate(temperature: number) {
    if (!repoName || !path) return;
    setGenerating(true);
    try {
      await apiPost("/api/tests/generate", {
        repo: repoName,
        path,
        type: tab,
        temperature,
        pr: tab === "regression" && selectedPr != null ? selectedPr : undefined,
      });
      setFreshGate(null);
      await qc.invalidateQueries({ queryKey: ["tests", repoName, path, tab] });
      await qc.invalidateQueries({ queryKey: ["coverage", repoName, path] });
      await qc.invalidateQueries({ queryKey: ["dashboard"] });
      await qc.invalidateQueries({ queryKey: ["metrics"] });
      await qc.invalidateQueries({ queryKey: ["audit"] });
      toast(`Tests generated for ${path}`, "success");
    } catch (err) {
      toast(errorMessage(err), "error");
    } finally {
      setGenerating(false);
    }
  }

  async function onCommit() {
    if (!repoName || !path || committing) return;
    setCommitting(true);
    try {
      const res = await apiPost<{ sha: string; branch: string }>("/api/tests/commit", { repo: repoName, path, type: tab });
      void qc.invalidateQueries({ queryKey: ["branches", repo?.id] });
      void qc.invalidateQueries({ queryKey: ["audit"] });
      void qc.invalidateQueries({ queryKey: ["dashboard"] });
      toast(`Committed to ${res.branch} (${res.sha})`, "success");
    } catch (err) {
      toast(errorMessage(err), "error");
    } finally {
      setCommitting(false);
    }
  }

  async function onRun() {
    if (running || !repoName || !path) return;
    setRunning(true);
    setProgress(0);
    setStep("");
    setRunError(null);
    setLogs([]);
    const controller = new AbortController();
    abortRef.current = controller;
    try {
      await streamPost(
        "/api/tests/run/stream",
        { repo: repoName, path, type: tab },
        (ev) => {
          if (typeof ev !== "object" || ev === null) return;
          const e = ev as Record<string, unknown>;
          if (typeof e.step === "string") {
            setStep(e.step);
            setLogs((prev) => [...prev, e.step as string]);
          }
          if (typeof e.progress === "number") setProgress(e.progress);
          if (e.done) {
            const result: TestRunResult = {
              passed: Number(e.passed ?? 0),
              failed: Number(e.failed ?? 0),
              coverage: e.coverage == null ? null : Number(e.coverage),
              assertions: Number(e.assertions ?? 0),
              runtimeMs: Number(e.runtimeMs ?? 0),
              sandboxed: Boolean(e.sandboxed),
              output: typeof e.output === "string" ? e.output : undefined,
              errors: Number(e.errors ?? 0),
              collectionError: Boolean(e.collectionError),
            };
            setFreshGate(result);
            setProgress(100);
            // The streamed lines and the final output are the same text;
            // replace (not append) so the log panel shows it exactly once.
            if (result.output) {
              setLogs(result.output.split("\n"));
              logStickRef.current = true;
            }
            if (result.collectionError || (result.errors ?? 0) > 0) {
              toast(
                `Suite did not run: ${result.errors ?? 1} collection error(s) — see output below`,
                "error",
              );
            } else {
              toast(
                `Ran: ${result.passed} passed, ${result.failed} failed${result.sandboxed ? " (sandbox)" : " (host)"}`,
                result.failed ? "error" : "success",
              );
            }
          }
        },
        controller.signal,
      );
      await qc.invalidateQueries({ queryKey: ["coverage", repoName, path] });
      await qc.invalidateQueries({ queryKey: ["tests", repoName, path, tab] });
      await qc.invalidateQueries({ queryKey: ["dashboard"] });
      await qc.invalidateQueries({ queryKey: ["audit"] });
    } catch (err) {
      if (!controller.signal.aborted) {
        setRunError(err instanceof ApiError ? err : new ApiError(String(err), "INTERNAL", 0));
      }
    } finally {
      setRunning(false);
    }
  }

  return (
    <div className="flex flex-col gap-6 lg:gap-8">
      <PageHeader
        title="Tests"
        description="Generate, run and commit test suites. Actions live with the page title; the run gate and live log follow the results in the side rail."
        actions={
          <>
            <Button size="sm" variant="secondary" uppercase icon="sparkles" onClick={() => generate(0.2)} disabled={generating || running || !path}>
              {generating ? "GENERATING…" : "GENERATE"}
            </Button>
            <Button size="sm" variant="secondary" uppercase icon="refresh" onClick={() => generate(0.4)} disabled={generating || running || !path}>
              REGENERATE
            </Button>
            <Button size="sm" variant="secondary" uppercase icon="play" onClick={onRun} disabled={running || !data?.tests.length}>
              {running ? "RUNNING…" : "RUN ALL"}
            </Button>
            <Button size="sm" variant="primary" uppercase icon="git-branch" loading={committing} onClick={onCommit} disabled={committing || !data?.tests.length}>
              {committing ? "COMMITTING…" : "COMMIT TESTS"}
            </Button>
          </>
        }
      />

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
      <Card
        title="Coverage"
        subtitle={`${path || "no file selected"} · target ${Math.round((coverage?.target ?? 0.8) * 100)}%`}
        icon="gauge"
        className="lg:col-span-12"
      >
        {coveragePending ? (
          <Skeleton className="h-2.5 w-full rounded-full" />
        ) : (
        <div className="relative h-2.5 w-full rounded-full bg-white/[0.08]">
          <div
            className="h-2.5 rounded-full bg-brand-400 transition-all"
            style={{ width: `${Math.min(100, coveragePct ?? 0)}%` }}
          />
          <div className="absolute top-[-5px] h-5 w-px bg-warn" style={{ left: `${(coverage?.target ?? 0.8) * 100}%` }} />
        </div>
        )}
        <div className="mt-3 text-xs text-slate-400">
          {coveragePending ? (
            <Skeleton className="h-3.5 w-56" />
          ) : coveragePct != null ? (
            <>
              <span className="font-semibold tabular-nums text-slate-300">{Math.round(coveragePct)}%</span> lines
              covered · measured by the sandbox
            </>
          ) : (
            "No coverage measured yet — generate and run a suite."
          )}
        </div>
      </Card>

      <Card
        title="Test suites"
        subtitle={repoName || "no repository"}
        icon="flask"
        className="min-w-0 overflow-hidden lg:col-span-8"
        actions={
          <div className="flex flex-wrap items-center gap-2">
            {treePending ? (
              <SkeletonField className="h-9 w-48 sm:w-64" />
            ) : (
            <Select className="w-48 sm:w-64" value={path} onChange={(e) => setPath(e.target.value)} disabled={!pythonFiles.length}>
              {!pythonFiles.length && <option value="">No Python files</option>}
              {pythonFiles.map((f) => (
                <option key={f.path} value={f.path}>
                  {f.path}
                </option>
              ))}
            </Select>
            )}
            {tab === "regression" && (
              <Select
                className="w-44"
                value={selectedPr ?? ""}
                onChange={(e) => setSelectedPr(e.target.value ? Number(e.target.value) : null)}
                disabled={!pulls.length}
                title={pulls.length ? "Pin regression tests to a PR diff" : "No pull requests available"}
              >
                <option value="">{pulls.length ? "PR diff (optional)" : "No PRs"}</option>
                {pulls.map((p) => (
                  <option key={p.id} value={p.number}>
                    #{p.number} · {p.title.slice(0, 22)}
                  </option>
                ))}
              </Select>
            )}
          </div>
        }
      >
        {treeError && (
          <div className="mb-3">
            <QueryError error={treeError} onRetry={() => void treeQuery.refetch()} title="Couldn't load the file tree" />
          </div>
        )}
        {runError && (
          <div className="mb-3">
            <ErrorState error={runError} onRetry={onRun} log={logs.join("\n")} />
          </div>
        )}
        {running && (
          <div className="mb-3">
            <div className="relative h-1.5 w-full overflow-hidden rounded-full bg-white/[0.08]">
              <div
                className="h-1.5 rounded-full bg-brand-400 transition-all"
                style={{ width: `${progress}%` }}
              />
            </div>
            <div className="mt-1 text-[10px] uppercase tracking-[0.12em] text-slate-500">
              {step || "starting"} · {progress}%
            </div>
          </div>
        )}

        <Tabs
          className="mb-4"
          value={tab}
          onChange={(id) => setTab(id as Tab)}
          tabs={TABS.map((t) => ({ id: t, label: t.charAt(0).toUpperCase() + t.slice(1) }))}
        />

        {!path &&
          (treePending ? (
            <div className="flex flex-col gap-2" role="status" aria-label="Loading">
              <span className="sr-only">Loading files…</span>
              {Array.from({ length: 3 }).map((_, i) => (
                <SkeletonListRow key={i} pill={false} />
              ))}
            </div>
          ) : (
            <EmptyState title="Select a file" hint="Pick a Python file from this repository." icon="flask" />
          ))}
        {path && (isFetching && !data ? (
          <div className="divide-y divide-line" role="status" aria-label="Loading">
            <span className="sr-only">Loading tests…</span>
            {Array.from({ length: 4 }).map((_, i) => (
              <SkeletonListRow key={i} pill={false} icon={false} />
            ))}
          </div>
        ) : (
          <ul className="divide-y divide-line">
            {(data?.tests ?? []).map((t) => (
              <li key={t.id} className="py-2">
                <button
                  className="flex w-full items-center justify-between text-left text-sm"
                  onClick={() => setExpanded(expanded === t.id ? null : t.id)}
                >
                  <span className="flex items-center gap-2">
                    <Icon name="flask" size={14} className="text-slate-600" />
                    <span className="font-medium text-slate-300">{t.name}</span>
                  </span>
                  <span className="flex items-center gap-1 text-xs text-slate-500">
                    {expanded === t.id ? "hide" : "code"}
                    <Icon name={expanded === t.id ? "chevron-down" : "chevron-right"} size={13} />
                  </span>
                </button>
                {expanded === t.id && <CodeBlock code={t.code} />}
              </li>
            ))}
            {data && !data.tests.length && !isFetching && (
              <li className="py-8">
                <EmptyState
                  title={`No ${tab} tests yet`}
                  hint={testsError ? errorMessage(testsErr) : "Generate tests from this real file to get started."}
                  icon="flask"
                />
              </li>
            )}
          </ul>
        ))}

      </Card>

      <div className="flex min-w-0 flex-col gap-6 lg:col-span-4">
        <Card
          title="Run gate"
          subtitle={gate ? (gate.collectionError ? "collection error" : gate.failed ? "failing" : "passing") : "no run"}
          icon="play"
        >
          {gate ? (
            <div className="flex flex-col gap-3 text-xs">
              {gate.collectionError ? (
                <span className="font-medium text-danger">
                  Suite did not run — {gate.errors ?? 1} collection error(s), no tests executed
                </span>
              ) : (
                <div className="flex flex-wrap items-center gap-3">
                  <span className="text-success">{gate.passed} passed</span>
                  <span className={gate.failed ? "text-danger" : "text-slate-400"}>{gate.failed} failed</span>
                </div>
              )}
              <div className="flex flex-col divide-y divide-line">
                <div className="flex items-center justify-between py-2">
                  <span className="text-slate-500">Assertions</span>
                  <span className="tabular-nums text-slate-200">{gate.assertions} assertions</span>
                </div>
                <div className="flex items-center justify-between py-2">
                  <span className="text-slate-500">Runtime</span>
                  <span className="tabular-nums text-slate-200">{gate.runtimeMs} ms</span>
                </div>
                <div className="flex items-center justify-between py-2">
                  <span className="text-slate-500">Execution</span>
                  <span className="text-slate-200">{gate.sandboxed ? "docker sandbox" : "host interpreter"}</span>
                </div>
                {gate.coverage != null && (
                  <div className="flex items-center justify-between py-2">
                    <span className="text-slate-500">Coverage</span>
                    <span className="tabular-nums text-slate-200">{Math.round(gate.coverage * 100)}% coverage</span>
                  </div>
                )}
              </div>
            </div>
          ) : (
            <p className="text-xs text-slate-500">Run a suite to see the gate result.</p>
          )}
        </Card>

        {(running || displayLog) && (
          <Card title="Live log" icon="terminal" subtitle={running ? "streaming…" : undefined}>
            <div className="flex items-center justify-between gap-3 text-xs">
              {displayLogLines > 0 ? (
                <span className="text-slate-500">
                  {displayLogLines} {displayLogLines === 1 ? "line" : "lines"}
                </span>
              ) : (
                <span className="text-slate-500">Waiting for output…</span>
              )}
              <span className="flex items-center gap-1">
                <button
                  className="flex items-center gap-1 rounded-md px-1.5 py-0.5 text-slate-400 transition-colors hover:text-slate-200"
                  onClick={() => void copyLog()}
                  disabled={!displayLog}
                >
                  <Icon name="copy" size={12} />
                  Copy
                </button>
                <button
                  className="flex items-center gap-1 rounded-md px-1.5 py-0.5 text-slate-400 transition-colors hover:text-slate-200"
                  onClick={() => setLogExpanded((v) => !v)}
                >
                  <Icon name={logExpanded ? "chevron-down" : "chevron-right"} size={12} />
                  {logExpanded ? "Collapse" : "Expand"}
                </button>
              </span>
            </div>
            <pre
              ref={logPreRef}
              onScroll={(e) => {
                const el = e.currentTarget;
                logStickRef.current = el.scrollHeight - el.scrollTop - el.clientHeight < 40;
              }}
              className={`mt-2 overflow-auto whitespace-pre-wrap rounded-lg border border-line bg-raised/70 p-3 font-mono text-[11px] leading-relaxed text-slate-200 ${
                logExpanded ? "max-h-[32rem]" : "max-h-64"
              }`}
            >
              {displayLog || "Waiting for pytest output…"}
            </pre>
          </Card>
        )}
        </div>
      </div>
    </div>
  );
}
