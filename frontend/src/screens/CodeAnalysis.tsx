import { useEffect, useMemo, useRef, useState } from "react";
import type { KeyboardEvent as ReactKeyboardEvent } from "react";
import { useLocation } from "react-router-dom";
import Editor, { DiffEditor } from "@monaco-editor/react";
import { Card } from "../components/Card";
import { EmptyState } from "../components/EmptyState";
import { ErrorState } from "../components/ErrorState";
import { Modal } from "../components/Modal";
import { Pill } from "../components/Pill";
import { SkeletonRows } from "../components/Skeleton";
import { useToast } from "../components/Toast";
import { ApiError, apiPost, devFail, sseUrl } from "../api/client";
import {
  useFileContent,
  usePullDiff,
  usePulls,
  useQuality,
  useQualityAdapters,
  useRepos,
  useRepoTree,
} from "../api/queries";
import { useAppStore } from "../store/useAppStore";
import { useSSE } from "../lib/sse";
import { parseUnifiedDiff } from "../lib/diff";
import type { Finding, QualityAdapter, TreeNode } from "../api/types";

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
        className={`block w-full truncate rounded-md px-2 py-1 text-left text-xs ${
          active
            ? "bg-neutral-900 text-white"
            : isCursor
              ? "bg-neutral-100 text-neutral-900 ring-1 ring-inset ring-neutral-300"
              : "text-neutral-600 hover:bg-neutral-100"
        }`}
        style={{ paddingLeft: pad }}
        onClick={() => onSelect(path)}
      >
        {node.name}
      </button>
    );
  }

  const open = expanded.has(key);
  return (
    <div>
      <button
        className="flex w-full items-center gap-1 rounded-md px-2 py-1 text-left text-xs text-neutral-500 hover:bg-neutral-100"
        style={{ paddingLeft: pad }}
        onClick={() => onToggle(key)}
      >
        <span className="w-3 text-[9px] text-neutral-400">{open ? "▾" : "▸"}</span>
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
  const [pr, setPr] = useState<number>(parsePr(state?.pr) ?? 142);

  const { data: repos } = useRepos();
  const repo = repos?.find((r) => r.id === state?.repoId) ?? repos?.find((r) => r.fullName === activeRepo) ?? repos?.[0];
  const repoId = repo?.id;

  const { data: tree } = useRepoTree(repoId);
  const { data: pulls } = usePulls(repoId, 10);
  const { data: diff } = usePullDiff(repoId, pr);
  const { data: quality } = useQuality();
  const { data: adapters } = useQualityAdapters();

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

  const [retryNonce, setRetryNonce] = useState(0);
  const fail = devFail();
  const { events: streamEvents, done: findingsDone } = useSSE(
    sseUrl(`/api/analyze/stream?pr=${pr}${fail ? `&fail=${fail}` : ""}&r=${retryNonce}`),
  );
  const streamError = useMemo(() => {
    const hit = (streamEvents as Array<{ error?: { code: string; message: string; retryAfterMs?: number } }>).find(
      (e) => e?.error,
    );
    return hit?.error ? new ApiError(hit.error.message, hit.error.code, 0, hit.error.retryAfterMs) : null;
  }, [streamEvents]);
  const findingList = useMemo(
    () => (streamEvents as Array<Finding | { done: boolean }>).filter((f) => "severity" in (f as Finding)) as Finding[],
    [streamEvents],
  );
  const retryAnalyze = () => setRetryNonce((n) => n + 1);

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

  const tiles: { label: string; value: string; danger?: boolean }[] = [
    { label: "Coverage", value: `${Math.round((quality?.coverage ?? 0) * 100)}%` },
    { label: "Complexity", value: `${quality?.complexity ?? 0}` },
    { label: "Maintainability", value: `${quality?.maintainability ?? "—"}` },
    { label: "Vulns", value: `${quality?.vulnCount ?? 0}`, danger: true },
  ];

  return (
    <div className="grid grid-cols-4 gap-4">
      <Card
        title="Files"
        subtitle={repo?.fullName ?? "—"}
        className="col-span-1 overflow-hidden"
        actions={<span className="text-[10px] uppercase tracking-[0.12em] text-neutral-400">↑↓ · ⏎</span>}
      >
        <div
          className="max-h-[560px] overflow-auto rounded-lg outline-none focus:ring-1 focus:ring-neutral-300"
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
          actions={
            <select
              className="rounded-lg border border-neutral-200 bg-white px-2 py-1 text-xs"
              value={pr}
              onChange={(e) => setPr(Number(e.target.value))}
            >
              {(pulls ?? []).map((p) => (
                <option key={p.id} value={p.number}>
                  #{p.number}
                </option>
              ))}
              {!pulls?.length && <option value={pr}>#{pr}</option>}
            </select>
          }
        >
          <div className="h-[420px] overflow-hidden rounded-lg border border-neutral-200">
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

        <div className="grid grid-cols-4 gap-3">
          {tiles.map((t) => (
            <button
              key={t.label}
              onClick={() => setReportOpen(true)}
              className="rounded-xl border border-neutral-200 bg-white p-3 text-left hover:border-neutral-300"
            >
              <div className="text-[10px] uppercase tracking-[0.16em] text-neutral-500">{t.label}</div>
              <div className={`mt-1 text-lg font-semibold ${t.danger ? "text-danger" : ""}`}>{t.value}</div>
            </button>
          ))}
        </div>

        <Card title="Static analysis" subtitle="adapters">
          {adapters == null && <SkeletonRows rows={3} />}
          <ul className={`divide-y divide-neutral-100 ${adapters == null ? "hidden" : ""}`}>
            {(adapters ?? []).map((a) => (
              <li key={a.tool}>
                <button
                  className="flex w-full items-center justify-between py-2 text-left text-xs hover:text-neutral-900"
                  onClick={() => setActiveAdapter(a)}
                >
                  <span className="uppercase tracking-[0.12em] text-neutral-500">{a.tool}</span>
                  <span className="flex items-center gap-2">
                    <span className="text-neutral-700">
                      {a.available === false ? "unavailable" : `${a.issues?.length ?? 0} issues`}
                    </span>
                    <span className="text-neutral-300">›</span>
                  </span>
                </button>
              </li>
            ))}
          </ul>
        </Card>
      </div>

      <Card title="AI review" subtitle={`${findingList.length} findings · pr ${pr}`} className="col-span-1 overflow-auto">
        {streamError && (
          <div className="mb-3">
            <ErrorState error={streamError} onRetry={retryAnalyze} onNewThread={retryAnalyze} />
          </div>
        )}
        <ul className="flex max-h-[560px] flex-col gap-3 overflow-auto">
          {findingList.map((f) => (
            <li key={f.id} className="rounded-lg border border-neutral-200 p-3">
              <div className="flex items-center justify-between">
                <span className="text-xs font-semibold">F-{f.id}</span>
                <Pill label={f.severity} tone={f.severity} />
              </div>
              <p className="mt-1 text-xs text-neutral-700">{f.message}</p>
              <p className="mt-1 text-[10px] text-neutral-400">
                {f.path}:{f.line} · {f.category}
              </p>
              <button
                className="mt-2 rounded-lg bg-neutral-900 px-2 py-1 text-[10px] font-semibold uppercase tracking-[0.12em] text-white hover:bg-neutral-800"
                onClick={() => setPatchFinding(f)}
              >
                Apply
              </button>
            </li>
          ))}
          {!findingList.length && !streamError && (
            <li>
              {findingsDone ? (
                <EmptyState title="No findings" hint="This PR looks clean." />
              ) : (
                <SkeletonRows rows={4} />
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
            <button
              className="rounded-lg border border-neutral-200 px-3 py-1.5 text-xs text-neutral-600 hover:bg-neutral-100"
              onClick={() => setPatchFinding(null)}
            >
              Cancel
            </button>
            <button
              className="rounded-lg bg-neutral-900 px-3 py-1.5 text-xs font-semibold text-white hover:bg-neutral-800 disabled:opacity-50"
              disabled={applying}
              onClick={applyPatch}
            >
              {applying ? "Applying…" : "Apply patch"}
            </button>
          </>
        }
      >
        <p className="mb-2 text-xs text-neutral-500">
          Writes to branch <code className="rounded bg-neutral-100 px-1">ai-review/pr-{pr}</code> via the Docker sandbox.
        </p>
        <pre className="overflow-auto rounded-lg border border-neutral-200 bg-neutral-50 p-3 text-xs">
          {patchFinding?.suggested_patch || "(no patch provided)"}
        </pre>
      </Modal>

      <Modal open={reportOpen} title="Static analysis report" onClose={() => setReportOpen(false)} wide>
        <div className="grid grid-cols-4 gap-3">
          {tiles.map((t) => (
            <div key={t.label} className="rounded-lg border border-neutral-200 p-3">
              <div className="text-[10px] uppercase tracking-[0.16em] text-neutral-500">{t.label}</div>
              <div className={`mt-1 text-lg font-semibold ${t.danger ? "text-danger" : ""}`}>{t.value}</div>
            </div>
          ))}
        </div>
        {(adapters ?? []).map((a) => (
          <div key={a.tool} className="mt-4">
            <div className="text-[10px] uppercase tracking-[0.16em] text-neutral-500">
              {a.tool} · {a.issues?.length ?? 0} issues
            </div>
            <table className="mt-2 w-full text-xs">
              <thead>
                <tr className="text-left text-neutral-400">
                  <th className="py-1">line</th>
                  <th className="py-1">rule</th>
                  <th className="py-1">message</th>
                  <th className="py-1">severity</th>
                </tr>
              </thead>
              <tbody>
                {(a.issues ?? []).map((issue, i) => (
                  <tr key={i} className="border-t border-neutral-100">
                    <td className="py-1 tabular-nums">{issue.line}</td>
                    <td className="py-1 text-neutral-500">{issue.rule}</td>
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
            <li key={i} className="flex items-start justify-between gap-3 rounded-lg border border-neutral-200 p-2 text-xs">
              <span>
                <span className="text-neutral-400">line {issue.line} · </span>
                {issue.message}
                <span className="ml-1 text-neutral-400">({issue.rule})</span>
              </span>
              <Pill label={issue.severity} tone={issue.severity} />
            </li>
          ))}
          {!activeAdapter?.issues?.length && <li className="text-xs text-neutral-400">No issues reported.</li>}
        </ul>
      </Modal>
    </div>
  );
}
