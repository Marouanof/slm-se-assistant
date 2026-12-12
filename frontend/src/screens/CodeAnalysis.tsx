import { useEffect, useMemo, useRef, useState } from "react";
import type { KeyboardEvent as ReactKeyboardEvent } from "react";
import { useQuery } from "@tanstack/react-query";
import { useLocation } from "react-router-dom";
import Editor, { DiffEditor } from "@monaco-editor/react";
import { Button } from "../components/Button";
import { Card } from "../components/Card";
import { EmptyState } from "../components/EmptyState";
import { ErrorState } from "../components/ErrorState";
import { Icon } from "../components/Icon";
import { Modal } from "../components/Modal";
import { Pill } from "../components/Pill";
import { Select } from "../components/Select";
import { SkeletonRows } from "../components/Skeleton";
import { useToast } from "../components/Toast";
import { ApiError, apiGet, apiPost, devFail, sseUrl } from "../api/client";
import { useFileContent, usePullDiff, usePulls, useRepos, useRepoTree } from "../api/queries";
import { useAppStore } from "../store/useAppStore";
import { useSSE } from "../lib/sse";
import { parseUnifiedDiff } from "../lib/diff";
import type { Finding, QualityAdapter, QualitySummary, TreeNode } from "../api/types";

function collectDirKeys(node: TreeNode, prefix = ""): string[] {
  const key = prefix ? `${prefix}/${node.name}` : node.name;
  if (node.type === "file") return [];
  return [key, ...(node.children ?? []).flatMap((c) => collectDirKeys(c, key))];
}

function flattenFiles(node: TreeNode, expanded: Set<string>, prefix = ""): { path: string; name: string }[] {
  const key = prefix ? `${prefix}/${node.name}` : node.name;
  if (node.type === "file") return [{ path: node.path ?? key, name: node.name }];
  if (!expanded.has(key)) return [];
  return (node.children ?? []).flatMap((c) => flattenFiles(c, expanded, key));
}

function TreeBranch({
  node,
  depth,
  prefix,
  expanded,
  onToggle,
  selectedFile,
  cursorPath,
  onSelect,
  registerRef,
}: {
  node: TreeNode;
  depth: number;
  prefix: string;
  expanded: Set<string>;
  onToggle: (key: string) => void;
  selectedFile: string | null;
  cursorPath?: string;
  onSelect: (path: string) => void;
  registerRef: (path: string, el: HTMLButtonElement | null) => void;
}) {
  const key = prefix ? `${prefix}/${node.name}` : node.name;
  const pad = 8 + depth * 12;

  if (node.type === "file") {
    const path = node.path ?? key;
    const active = selectedFile === path;
    const isCursor = cursorPath === path;
    return (
      <button
        ref={(el) => registerRef(path, el)}
        className={`flex w-full items-center gap-1.5 truncate rounded-md px-2 py-1 text-left text-xs ${
          active
            ? "bg-brand-600 font-medium text-white"
            : isCursor
              ? "bg-slate-100 text-slate-900 ring-1 ring-inset ring-slate-300 dark:bg-slate-800 dark:text-slate-100"
              : "text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800"
        }`}
        style={{ paddingLeft: pad }}
        onClick={() => onSelect(path)}
      >
        <Icon name="file-code" size={12} className={active ? "text-white/80" : "text-slate-400 dark:text-slate-500"} />
        <span className="truncate">{node.name}</span>
      </button>
    );
  }

  const open = expanded.has(key);
  return (
    <div>
      <button
        className="flex w-full items-center gap-1 rounded-md px-2 py-1 text-left text-xs font-medium text-slate-500 hover:bg-slate-100 dark:text-slate-400 dark:hover:bg-slate-800"
        style={{ paddingLeft: pad }}
        onClick={() => onToggle(key)}
      >
        <Icon name={open ? "chevron-down" : "chevron-right"} size={12} className="shrink-0 text-slate-400 dark:text-slate-500" />
        {node.name}
      </button>
      {open &&
        (node.children ?? []).map((c) => (
          <TreeBranch
            key={c.name + (c.path ?? "")}
            node={c}
            depth={depth + 1}
            prefix={key}
            expanded={expanded}
            onToggle={onToggle}
            selectedFile={selectedFile}
            cursorPath={cursorPath}
            onSelect={onSelect}
            registerRef={registerRef}
          />
        ))}
    </div>
  );
}

function parsePr(value?: string): number | undefined {
  if (!value) return undefined;
  const n = parseInt(value.replace(/[^0-9]/g, ""), 10);
  return Number.isFinite(n) ? n : undefined;
}

export default function CodeAnalysis() {
  const location = useLocation();
  const toast = useToast();
  const { selectedFile, setSelectedFile, activeRepo } = useAppStore();
  const state = (location.state as { pr?: string; repoId?: number } | null) ?? null;
  const initialPr = state?.pr ? parsePr(state.pr) : undefined;
  const [selectedPr, setSelectedPr] = useState<{ repoId: number; pr: number } | null>(
    state?.repoId != null && initialPr != null ? { repoId: state!.repoId!, pr: initialPr } : null,
  );

  const { data: repos } = useRepos();
  const repo = repos?.find((r) => r.id === state?.repoId) ?? repos?.find((r) => r.fullName === activeRepo) ?? repos?.[0];
  const repoId = repo?.id;
  const pr = selectedPr && selectedPr.repoId === repoId ? selectedPr.pr : null;

  const prevRepoId = useRef<number | undefined>(undefined);
  useEffect(() => {
    if (repoId == null) return;
    if (prevRepoId.current != null && prevRepoId.current !== repoId) setSelectedPr(null);
    prevRepoId.current = repoId;
  }, [repoId]);

  const { data: tree } = useRepoTree(repoId);
  const { data: pulls } = usePulls(repoId, 10);
  const { data: diff } = usePullDiff(repoId, pr);

  const diffFiles = useMemo(() => (diff ? parseUnifiedDiff(diff.diff) : []), [diff]);

  const [expanded, setExpanded] = useState<Set<string>>(new Set());
  useEffect(() => {
    if (tree) setExpanded(new Set(collectDirKeys(tree)));
  }, [tree]);

  const visibleFiles = useMemo(() => (tree ? flattenFiles(tree, expanded) : []), [tree, expanded]);
  const [cursor, setCursor] = useState(0);
  const fileRefs = useRef<Map<string, HTMLButtonElement>>(new Map());
  const registerRef = (path: string, el: HTMLButtonElement | null) => {
    if (el) fileRefs.current.set(path, el);
    else fileRefs.current.delete(path);
  };

  // Sync cursor to the selected file; scroll it into view.
  useEffect(() => {
    const i = visibleFiles.findIndex((f) => f.path === selectedFile);
    if (i >= 0) setCursor(i);
  }, [selectedFile, visibleFiles]);
  useEffect(() => {
    const path = visibleFiles[cursor]?.path;
    if (path) fileRefs.current.get(path)?.scrollIntoView({ block: "nearest" });
  }, [cursor, visibleFiles]);

  // On a PR view, preselect the first changed file.
  useEffect(() => {
    if (!selectedFile && diffFiles.length) setSelectedFile(diffFiles[0].path);
  }, [diffFiles, selectedFile, setSelectedFile]);

  const toggleDir = (key: string) =>
    setExpanded((prev) => {
      const next = new Set(prev);
      if (next.has(key)) next.delete(key);
      else next.add(key);
      return next;
    });

  const onTreeKeyDown = (e: ReactKeyboardEvent) => {
    if (!visibleFiles.length) return;
    if (e.key === "ArrowDown") {
      e.preventDefault();
      setCursor((c) => Math.min(visibleFiles.length - 1, c + 1));
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setCursor((c) => Math.max(0, c - 1));
    } else if (e.key === "Enter") {
      e.preventDefault();
      const f = visibleFiles[cursor];
      if (f) setSelectedFile(f.path);
    }
  };

  const [staticRuns, setStaticRuns] = useState<Record<number, number>>({});
  const [qualityRuns, setQualityRuns] = useState<Record<number, number>>({});
  const staticToken = pr != null ? staticRuns[pr] ?? 0 : 0;
  const qualityToken = pr != null ? qualityRuns[pr] ?? 0 : 0;

  const staticQuery = useQuery({
    queryKey: ["quality-adapters", pr, staticToken],
    queryFn: () => apiGet<QualityAdapter[]>("/api/quality/adapters"),
    enabled: staticToken > 0,
    staleTime: Infinity,
    retry: false,
  });
  const qualityQuery = useQuery({
    queryKey: ["quality-summary", pr, qualityToken],
    queryFn: async () => {
      await apiGet<{ jobId: string; status: string }>("/api/quality/scan");
      return apiGet<QualitySummary>("/api/quality/summary");
    },
    enabled: qualityToken > 0,
    staleTime: Infinity,
    retry: false,
  });
  const runStatic = () => {
    if (pr != null) setStaticRuns((prev) => ({ ...prev, [pr]: (prev[pr] ?? 0) + 1 }));
  };
  const runQuality = () => {
    if (pr != null) setQualityRuns((prev) => ({ ...prev, [pr]: (prev[pr] ?? 0) + 1 }));
  };

  const [reviewRuns, setReviewRuns] = useState<Record<number, number>>({});
  const [activeReview, setActiveReview] = useState<{ pr: number; token: number } | null>(null);
  const fail = devFail();
  const reviewPath = activeReview
    ? sseUrl(`/api/analyze/stream?pr=${activeReview.pr}${fail ? `&fail=${fail}` : ""}&r=${activeReview.token}`)
    : null;
  const { events: streamEvents, done: findingsDone } = useSSE(reviewPath);
  const streamError = useMemo(() => {
    const hit = (streamEvents as Array<{ error?: { code: string; message: string; retryAfterMs?: number } }>).find(
      (e) => e?.error,
    );
    return hit?.error ? new ApiError(hit.error.message, hit.error.code, 0, hit.error.retryAfterMs) : null;
  }, [streamEvents]);
  const liveFindings = useMemo(
    () => (streamEvents as Array<Finding | { done: boolean }>).filter((f) => "severity" in (f as Finding)) as Finding[],
    [streamEvents],
  );

  const startReviewFor = (targetPr: number) => {
    const token = (reviewRuns[targetPr] ?? 0) + 1;
    setReviewRuns((prev) => ({ ...prev, [targetPr]: token }));
    setActiveReview({ pr: targetPr, token });
  };
  const startReview = () => {
    if (pr != null) startReviewFor(pr);
  };

  const reviewMatchesPr = activeReview?.pr === pr;
  const findingList = reviewMatchesPr ? liveFindings : [];
  const reviewError = reviewMatchesPr ? streamError : null;
  const reviewDone = reviewMatchesPr && findingsDone;
  const reviewRunning = reviewMatchesPr && !findingsDone && !streamError;

  const fileContent = useFileContent(repoId, selectedFile);
  const diffEntry = selectedFile ? diffFiles.find((f) => f.path === selectedFile) : undefined;

  const [patchFinding, setPatchFinding] = useState<Finding | null>(null);
  const [applying, setApplying] = useState(false);
  const [reportOpen, setReportOpen] = useState(false);
  const [activeAdapter, setActiveAdapter] = useState<QualityAdapter | null>(null);

  const applyPatch = async () => {
    if (!patchFinding) return;
    setApplying(true);
    try {
      const res = await apiPost<{ sha: string; branch: string }>("/api/fixes/apply", {
        finding_id: patchFinding.id,
        target_file: patchFinding.path,
      });
      toast(`Fix applied to branch ${res.branch}`, "success");
      setPatchFinding(null);
    } catch {
      toast("Failed to apply patch", "error");
    } finally {
      setApplying(false);
    }
  };

  const quality = qualityQuery.data;
  const tiles: { label: string; value: string; danger?: boolean }[] = [
    { label: "Coverage", value: quality ? `${Math.round(quality.coverage * 100)}%` : "—" },
    { label: "Complexity", value: quality ? `${quality.complexity}` : "—" },
    { label: "Maintainability", value: quality?.maintainability ?? "—" },
    { label: "Vulns", value: quality ? `${quality.vulnCount}` : "—", danger: true },
  ];

  return (
    <div className="grid grid-cols-4 gap-4">
      <Card
        title="Files"
        subtitle={repo?.fullName ?? "—"}
        className="col-span-1 overflow-hidden"
        icon="layers"
        actions={<span className="text-[10px] uppercase tracking-[0.12em] text-slate-400 dark:text-slate-500">↑↓ · ⏎</span>}
      >
        <div
          className="max-h-[560px] overflow-auto rounded-lg outline-none focus-visible:ring-2 focus-visible:ring-brand-500/40"
          tabIndex={0}
          onKeyDown={onTreeKeyDown}
        >
          {tree == null && <SkeletonRows rows={8} className="h-6" />}
          {tree && (
            <TreeBranch
              node={tree}
              depth={0}
              prefix=""
              expanded={expanded}
              onToggle={toggleDir}
              selectedFile={selectedFile}
              cursorPath={visibleFiles[cursor]?.path}
              onSelect={setSelectedFile}
              registerRef={registerRef}
            />
          )}
        </div>
      </Card>

      <div className="col-span-2 flex flex-col gap-4">
        <Card
          title={diffEntry ? "Diff" : "Code"}
          subtitle={selectedFile ?? "select a file"}
          icon="code"
          actions={
            <Select
              className="w-28"
              value={pr ?? ""}
              onChange={(e) =>
                setSelectedPr(e.target.value && repoId != null ? { repoId, pr: Number(e.target.value) } : null)
              }
            >
              <option value="">Select a PR</option>
              {(pulls ?? []).map((p) => (
                <option key={p.id} value={p.number}>
                  #{p.number}
                </option>
              ))}
            </Select>
          }
        >
          <div className="h-[420px] overflow-hidden rounded-xl border border-slate-200 dark:border-slate-800">
            {diffEntry ? (
              <DiffEditor
                height="100%"
                original={diffEntry.original}
                modified={diffEntry.modified}
                language="python"
                options={{
                  readOnly: true,
                  renderSideBySide: true,
                  minimap: { enabled: false },
                  fontSize: 12,
                  scrollBeyondLastLine: false,
                }}
              />
            ) : (
              <Editor
                height="100%"
                defaultLanguage="python"
                theme="vs"
                value={fileContent.data?.content ?? "// select a file from the tree"}
                options={{ readOnly: true, minimap: { enabled: false }, fontSize: 12, scrollBeyondLastLine: false }}
              />
            )}
          </div>
        </Card>

        <div className="flex items-center justify-between gap-2">
          <span className="text-[10px] uppercase tracking-[0.16em] text-slate-400 dark:text-slate-500">
            {qualityQuery.isFetching
              ? "Analyzing…"
              : qualityQuery.isError
                ? "Analysis failed"
                : qualityToken > 0
                  ? `Analyzed · PR #${pr}`
                  : "Not analyzed yet"}
          </span>
          <Button
            size="xs"
            variant="secondary"
            uppercase
            icon="zap"
            disabled={pr == null || qualityQuery.isFetching}
            onClick={runQuality}
          >
            {qualityQuery.isFetching ? "Analyzing…" : "Analyze Quality"}
          </Button>
        </div>
        {qualityQuery.isError && (
          <div className="flex items-center justify-between gap-2 rounded-lg border border-red-200 bg-red-50/70 px-3 py-2 text-xs text-danger dark:border-red-500/30 dark:bg-red-500/10">
            <span>{qualityQuery.error?.message ?? "Quality analysis failed"}</span>
            <Button size="xs" variant="secondary" uppercase onClick={runQuality}>
              Retry
            </Button>
          </div>
        )}
        <div className="grid grid-cols-4 gap-3">
          {tiles.map((t) => (
            <button
              key={t.label}
              onClick={() => setReportOpen(true)}
              className="rounded-xl border border-slate-200 bg-white p-3 text-left shadow-card hover:border-brand-300 hover:shadow-card-hover dark:border-slate-800 dark:bg-slate-900 dark:hover:border-brand-500/40"
            >
              <div className="text-[10px] font-medium uppercase tracking-[0.16em] text-slate-500 dark:text-slate-400">{t.label}</div>
              <div className={`mt-1 text-lg font-semibold tabular-nums ${t.danger ? "text-danger" : "text-slate-900 dark:text-slate-100"}`}>
                {t.value}
              </div>
            </button>
          ))}
        </div>

        <Card
          title="Static analysis"
          subtitle={pr != null ? `PR #${pr}` : "select a PR"}
          icon="shield"
          actions={
            <Button
              size="xs"
              variant="secondary"
              uppercase
              disabled={pr == null || staticQuery.isFetching}
              onClick={runStatic}
            >
              {staticQuery.isFetching ? "Running…" : "Run Static Analysis"}
            </Button>
          }
        >
          {staticQuery.isError && (
            <div className="mb-2 flex items-center justify-between gap-2 rounded-lg border border-red-200 bg-red-50/70 px-3 py-2 text-xs text-danger dark:border-red-500/30 dark:bg-red-500/10">
              <span>{staticQuery.error?.message ?? "Static analysis failed"}</span>
              <Button size="xs" variant="secondary" uppercase onClick={runStatic}>
                Retry
              </Button>
            </div>
          )}
          {staticToken > 0 && !staticQuery.isFetching && !staticQuery.isError && (
            <p className="mb-1 text-[10px] uppercase tracking-[0.12em] text-slate-400 dark:text-slate-500">Analyzed · PR #{pr}</p>
          )}
          {staticQuery.isFetching && <SkeletonRows rows={3} />}
          {staticQuery.isSuccess && !staticQuery.data?.length && (
            <EmptyState title="No adapters" hint="No static analysis adapters are available." icon="shield" />
          )}
          {!staticToken && !staticQuery.isFetching && (
            <EmptyState title="Not analyzed yet" hint="Click Run Static Analysis to scan this PR." icon="shield" />
          )}
          {!!staticQuery.data?.length && (
            <ul className="divide-y divide-slate-100 dark:divide-slate-800">
              {staticQuery.data.map((a) => (
                <li key={a.tool}>
                  <button
                    className="group flex w-full items-center justify-between py-2 text-left text-xs"
                    onClick={() => setActiveAdapter(a)}
                  >
                    <span className="flex items-center gap-2 uppercase tracking-[0.12em] text-slate-500 dark:text-slate-400">
                      <Icon name="shield" size={13} className="text-slate-400 group-hover:text-brand-500 dark:text-slate-500" />
                      {a.tool}
                    </span>
                    <span className="flex items-center gap-2">
                      <span className="text-slate-700 dark:text-slate-300">
                        {a.available === false ? "unavailable" : `${a.issues?.length ?? 0} issues`}
                      </span>
                      <Icon name="chevron-right" size={13} className="text-slate-300 dark:text-slate-600" />
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>

      <Card
        title="AI review"
        subtitle={`${findingList.length} findings · pr ${pr ?? "—"}`}
        className="col-span-1 overflow-auto"
        icon="sparkles"
        actions={
          <Button
            size="xs"
            variant="primary"
            uppercase
            icon="sparkles"
            disabled={pr == null || reviewRunning}
            onClick={startReview}
          >
            {reviewRunning ? "Reviewing…" : "Start AI Review"}
          </Button>
        }
      >
        {reviewError && (
          <div className="mb-3">
            <ErrorState error={reviewError} onRetry={startReview} onNewThread={startReview} />
          </div>
        )}
        {reviewRunning && !findingList.length && !reviewError && (
          <p className="mb-2 text-[10px] uppercase tracking-[0.16em] text-slate-400 dark:text-slate-500">Reviewing PR #{pr}…</p>
        )}
        <ul className="flex max-h-[560px] flex-col gap-3 overflow-auto">
          {findingList.map((f) => (
            <li key={f.id} className="rounded-xl border border-slate-200 bg-white p-3 shadow-card dark:border-slate-800 dark:bg-slate-900">
              <div className="flex items-center justify-between">
                <span className="font-mono text-xs font-semibold text-slate-700 dark:text-slate-300">F-{f.id}</span>
                <Pill label={f.severity} tone={f.severity} />
              </div>
              <p className="mt-1.5 text-xs leading-relaxed text-slate-700 dark:text-slate-300">{f.message}</p>
              <p className="mt-1 flex items-center gap-1 font-mono text-[10px] text-slate-400 dark:text-slate-500">
                <Icon name="file-code" size={11} />
                {f.path}:{f.line} · {f.category}
              </p>
              <Button size="xs" variant="subtle" uppercase className="mt-2" onClick={() => setPatchFinding(f)}>
                Apply
              </Button>
            </li>
          ))}
          {!findingList.length && !reviewError && (
            <li>
              {reviewRunning ? (
                <SkeletonRows rows={4} />
              ) : (
                <EmptyState
                  title={reviewDone ? "No findings" : "Not reviewed yet"}
                  hint={
                    reviewDone
                      ? "This PR looks clean."
                      : pr != null
                        ? "Click Start AI Review to analyze this PR."
                        : "Select a PR first."
                  }
                  icon={reviewDone ? "check" : "sparkles"}
                />
              )}
            </li>
          )}
        </ul>
      </Card>

      <Modal
        open={!!patchFinding}
        title={`Apply fix · F-${patchFinding?.id ?? ""}`}
        onClose={() => setPatchFinding(null)}
        wide
        footer={
          <>
            <Button variant="secondary" size="sm" onClick={() => setPatchFinding(null)}>
              Cancel
            </Button>
            <Button variant="primary" size="sm" icon="check" loading={applying} onClick={applyPatch}>
              {applying ? "Applying…" : "Apply patch"}
            </Button>
          </>
        }
      >
        <p className="mb-2 text-xs text-slate-500 dark:text-slate-400">
          Writes to branch <code className="rounded bg-slate-100 px-1 font-mono text-[11px] text-slate-700 dark:bg-slate-800 dark:text-slate-300">ai-review/pr-{pr}</code>{" "}
          via the Docker sandbox.
        </p>
        <pre className="overflow-auto rounded-xl border border-slate-200 bg-slate-50 p-3 font-mono text-xs leading-relaxed text-slate-700 dark:border-slate-800 dark:bg-slate-950 dark:text-slate-300">
          {patchFinding?.suggested_patch || "(no patch provided)"}
        </pre>
      </Modal>

      <Modal open={reportOpen} title="Static analysis report" onClose={() => setReportOpen(false)} wide>
        <div className="grid grid-cols-4 gap-3">
          {tiles.map((t) => (
            <div key={t.label} className="rounded-xl border border-slate-200 bg-slate-50/60 p-3 dark:border-slate-800 dark:bg-slate-900/40">
              <div className="text-[10px] uppercase tracking-[0.16em] text-slate-500 dark:text-slate-400">{t.label}</div>
              <div className={`mt-1 text-lg font-semibold tabular-nums ${t.danger ? "text-danger" : "text-slate-900 dark:text-slate-100"}`}>
                {t.value}
              </div>
            </div>
          ))}
        </div>
        {(staticQuery.data ?? []).map((a) => (
          <div key={a.tool} className="mt-4">
            <div className="text-[10px] uppercase tracking-[0.16em] text-slate-500 dark:text-slate-400">
              {a.tool} · {a.issues?.length ?? 0} issues
            </div>
            <table className="mt-2 w-full text-xs">
              <thead>
                <tr className="text-left text-slate-400 dark:text-slate-500">
                  <th className="py-1">line</th>
                  <th className="py-1">rule</th>
                  <th className="py-1">message</th>
                  <th className="py-1">severity</th>
                </tr>
              </thead>
              <tbody>
                {(a.issues ?? []).map((issue, i) => (
                  <tr key={i} className="border-t border-slate-100 dark:border-slate-800">
                    <td className="py-1 tabular-nums">{issue.line}</td>
                    <td className="py-1 text-slate-500 dark:text-slate-400">{issue.rule}</td>
                    <td className="py-1">{issue.message}</td>
                    <td className="py-1">
                      <Pill label={issue.severity} tone={issue.severity} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ))}
      </Modal>

      <Modal
        open={!!activeAdapter}
        title={`${activeAdapter?.tool ?? ""} issues`}
        onClose={() => setActiveAdapter(null)}
      >
        <ul className="flex flex-col gap-2">
          {(activeAdapter?.issues ?? []).map((issue, i) => (
            <li
              key={i}
              className="flex items-start justify-between gap-3 rounded-xl border border-slate-200 bg-slate-50/60 p-2.5 text-xs dark:border-slate-800 dark:bg-slate-900/40"
            >
              <span>
                <span className="font-mono text-slate-400 dark:text-slate-500">line {issue.line} · </span>
                {issue.message}
                <span className="ml-1 font-mono text-slate-400 dark:text-slate-500">({issue.rule})</span>
              </span>
              <Pill label={issue.severity} tone={issue.severity} />
            </li>
          ))}
          {!activeAdapter?.issues?.length && <li className="text-xs text-slate-400 dark:text-slate-500">No issues reported.</li>}
        </ul>
      </Modal>
    </div>
  );
}
