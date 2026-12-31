import { useEffect, useMemo, useRef, useState } from "react";
import type { KeyboardEvent as ReactKeyboardEvent } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useLocation, useSearchParams } from "react-router-dom";
import Editor, { DiffEditor } from "@monaco-editor/react";
import type { Monaco } from "@monaco-editor/react";
import type { editor as MonacoEditor } from "monaco-editor";
import { Button } from "../components/Button";
import { Card } from "../components/Card";
import { EmptyState } from "../components/EmptyState";
import { ErrorState, QueryError } from "../components/ErrorState";
import { Icon } from "../components/Icon";
import { Modal } from "../components/Modal";
import { PageHeader } from "../components/PageHeader";
import { Pill } from "../components/Pill";
import { Select } from "../components/Select";
import { Skeleton, SkeletonCodeLines, SkeletonField, SkeletonTable, SkeletonTreeRows } from "../components/Skeleton";
import { Tabs } from "../components/Tabs";
import { useToast } from "../components/Toast";
import { ApiError, apiGet, apiPost, apiPut, devFail, errorMessage, sseUrl } from "../api/client";
import {
  useFileContent,
  usePullDiff,
  usePulls,
  useRepoBranches,
  useRepoTree,
  useReviewFindings,
  useReviewRuns,
  useScanRuns,
} from "../api/queries";
import { useAppStore } from "../store/useAppStore";
import { useActiveRepo, useActiveRepoPending } from "../lib/useActiveRepo";
import { useSSE } from "../lib/sse";
import { parseUnifiedDiff } from "../lib/diff";
import { collectDirKeys, collectPythonFiles, flattenFiles, languageOf } from "../lib/tree";
import type { Finding, QualityAdapter, TreeNode } from "../api/types";

let monacoThemeRegistered = false;

/** Monaco theme matching the dark wireframe surfaces (registered once).
 *  NOTE: Monaco only accepts #RRGGBB / #RRGGBBAA hex values — rgba(...)
 *  strings are rejected and fall back to bright red on scrollbars/borders. */
function defineDevslmTheme(monaco: Monaco) {
  if (monacoThemeRegistered) return;
  monacoThemeRegistered = true;
  monaco.editor.defineTheme("devslm-dark", {
    base: "vs-dark",
    inherit: true,
    rules: [],
    colors: {
      "editor.background": "#0d0d0f",
      "editor.foreground": "#dcdce0",
      "editor.lineHighlightBackground": "#151518",
      "editor.selectionBackground": "#c9d0ec30",
      "editor.inactiveSelectionBackground": "#c9d0ec18",
      "editorLineNumber.foreground": "#6f6f79",
      "editorLineNumber.activeForeground": "#9d9da6",
      "editorIndentGuide.background1": "#1a1a1e",
      "editorIndentGuide.activeBackground1": "#2d2d34",
      "editorWidget.background": "#151518",
      "editorWidget.border": "#ffffff17",
      "editorSuggestWidget.selectedBackground": "#1a1a1e",
      "scrollbar.shadow": "#00000000",
      "scrollbarSlider.background": "#ffffff1f",
      "scrollbarSlider.hoverBackground": "#ffffff33",
      "scrollbarSlider.activeBackground": "#ffffff44",
      "diffEditor.insertedTextBackground": "#3ddc841c",
      "diffEditor.removedTextBackground": "#ff6b6b1c",
      "diffEditor.insertedLineBackground": "#3ddc8412",
      "diffEditor.removedLineBackground": "#ff6b6b12",
      "diffEditor.diagonalFill": "#ffffff0d",
      "editorGutter.addedBackground": "#3ddc8480",
      "editorGutter.deletedBackground": "#ff6b6b70",
      "editorGutter.modifiedBackground": "#c9d0ec80",
      "editorOverviewRuler.border": "#00000000",
      "editorOverviewRuler.addedForeground": "#3ddc8466",
      "editorOverviewRuler.deletedForeground": "#ff6b6b55",
      "editorOverviewRuler.modifiedForeground": "#c9d0ec55",
      "editorOverviewRuler.errorForeground": "#ff6b6b88",
      "editorOverviewRuler.warningForeground": "#ffa23a88",
    },
  });
  // Disable noisy semantic error squiggles when previewing single remote files
  // without their project's node_modules / tsconfig.
  monaco.languages.typescript?.typescriptDefaults?.setDiagnosticsOptions({
    noSemanticValidation: true,
    noSyntaxValidation: false,
  });
  monaco.languages.typescript?.javascriptDefaults?.setDiagnosticsOptions({
    noSemanticValidation: true,
    noSyntaxValidation: false,
  });
}

interface AnalysisBundle {
  adapters: QualityAdapter[];
}

interface ReviewTarget {
  token: number;
  repo: string;
  pr: number | null;
  file: string | null;
  ref: string | null;
}

function buildReviewPath(target: ReviewTarget, fail: string | null): string {
  const params = new URLSearchParams({ repo: target.repo, r: String(target.token) });
  if (target.pr != null) params.set("pr", String(target.pr));
  if (target.file) params.set("file", target.file);
  if (target.ref) params.set("ref", target.ref);
  if (fail) params.set("fail", fail);
  return sseUrl(`/api/analyze/stream?${params.toString()}`);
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
            ? "font-semibold bg-alav text-ink"
            : isCursor
              ? "ring-1 ring-inset ring-alav bg-slate-800 text-slate-100"
              : "text-slate-300 hover:bg-slate-800"
        }`}
        style={{ paddingLeft: pad }}
        onClick={() => onSelect(path)}
      >
        <Icon name="file-code" size={12} className={active ? "text-ink/75" : "text-slate-500"} />
        <span className="truncate">{node.name}</span>
      </button>
    );
  }

  const open = expanded.has(key);
  return (
    <div>
      <button
        className="flex w-full items-center gap-1 rounded-md px-2 py-1 text-left text-xs font-medium text-slate-400 hover:bg-slate-800"
        style={{ paddingLeft: pad }}
        onClick={() => onToggle(key)}
      >
        <Icon name={open ? "chevron-down" : "chevron-right"} size={12} className="shrink-0 text-slate-500" />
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
  const [searchParams, setSearchParams] = useSearchParams();
  const toast = useToast();
  const qc = useQueryClient();
  const { selectedFile, setSelectedFile } = useAppStore();
  const repo = useActiveRepo();
  const repoPending = useActiveRepoPending();
  const repoId = repo?.id;
  const repoFullName = repo?.fullName ?? "";

  const state = (location.state as { pr?: string | number } | null) ?? null;
  const urlPr = parsePr(searchParams.get("pr") ?? undefined);
  const urlBranch = searchParams.get("branch") ?? "";
  const urlFile = searchParams.get("file") ?? null;
  const initialPr =
    state?.pr != null
      ? typeof state.pr === "number"
        ? state.pr
        : parsePr(state.pr)
      : urlPr;
  const [selectedPr, setSelectedPr] = useState<number | null>(initialPr ?? null);

  // Branch (git ref) selected in the UI. "" means "the repo default branch".
  // Tree, file content, static scan, AI review and write-mode base branch all
  // follow this selection; before this existed everything silently used the
  // default branch, so a scan right after a write-mode Save (which commits to
  // a devslm/edit/<file> branch) never saw the saved content.
  const [selectedBranch, setSelectedBranch] = useState(urlBranch);

  // Restore selectedFile from URL query param on reload.
  useEffect(() => {
    if (urlFile && !selectedFile) setSelectedFile(urlFile);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Keep URL query params in sync so browser refresh restores branch/PR/file.
  useEffect(() => {
    const next = new URLSearchParams(searchParams);
    if (selectedBranch) next.set("branch", selectedBranch);
    else next.delete("branch");
    if (selectedPr != null) next.set("pr", String(selectedPr));
    else next.delete("pr");
    if (selectedFile) next.set("file", selectedFile);
    else next.delete("file");
    if (next.toString() !== searchParams.toString()) {
      setSearchParams(next, { replace: true });
    }
  }, [selectedBranch, selectedPr, selectedFile, searchParams, setSearchParams]);
  const effectiveBranch = selectedBranch || repo?.defaultBranch || "";
  const branchesQuery = useRepoBranches(repoId);
  const branches = branchesQuery.data;
  const branchesPending = repoId != null && branchesQuery.isPending;
  const branchOptions =
    branches && branches.length
      ? branches
      : repo?.defaultBranch
        ? [{ name: repo.defaultBranch, sha: "", protected: false, default: true }]
        : [];

  const treeQuery = useRepoTree(repoId, effectiveBranch || undefined);
  const tree = treeQuery.data;
  const treeError = treeQuery.error;
  const treePending = repoPending || (repoId != null && treeQuery.isPending);
  const pullsQuery = usePulls(repoId, 20);
  const pulls = pullsQuery.data;
  const pullsError = pullsQuery.error;
  const pullsPending = repoId != null && pullsQuery.isPending;
  const diffQuery = usePullDiff(repoId, selectedPr);
  const diff = diffQuery.data;
  const diffPending = selectedPr != null && diffQuery.isPending;

  const diffFiles = useMemo(() => (diff ? parseUnifiedDiff(diff.diff) : []), [diff]);
  const pythonFiles = useMemo(() => (tree ? collectPythonFiles(tree) : []), [tree]);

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

  useEffect(() => {
    const i = visibleFiles.findIndex((f) => f.path === selectedFile);
    if (i >= 0) setCursor(i);
  }, [selectedFile, visibleFiles]);
  useEffect(() => {
    const path = visibleFiles[cursor]?.path;
    if (path) fileRefs.current.get(path)?.scrollIntoView({ block: "nearest" });
  }, [cursor, visibleFiles]);

  // Reset per-repo state when the active repository changes.
  const prevRepoId = useRef<number | undefined>(undefined);
  useEffect(() => {
    if (repoId == null) return;
    if (prevRepoId.current != null && prevRepoId.current !== repoId) {
      setSelectedPr(null);
      setSelectedBranch("");
      setSelectedFile(null);
      setActiveReview(null);
      setAnalysisToken(0);
    }
    prevRepoId.current = repoId;
  }, [repoId, setSelectedFile]);

  // On a PR view, preselect the first changed file.
  useEffect(() => {
    if (!selectedFile && diffFiles.length) setSelectedFile(diffFiles[0].path);
  }, [diffFiles, selectedFile, setSelectedFile]);

  // File-review mode: default to the first Python file so review is usable without a PR.
  useEffect(() => {
    if (!selectedFile && selectedPr == null && pythonFiles.length) setSelectedFile(pythonFiles[0].path);
  }, [selectedFile, selectedPr, pythonFiles, setSelectedFile]);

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
      if (f) selectFile(f.path);
    }
  };

  const targetPath = selectedFile ?? diffFiles[0]?.path ?? pythonFiles[0]?.path ?? null;

  const [analysisToken, setAnalysisToken] = useState(0);
  const analysisQuery = useQuery({
    queryKey: ["analysis", repoFullName, targetPath, effectiveBranch, analysisToken],
    queryFn: async (): Promise<AnalysisBundle> => {
      const qs = new URLSearchParams({ repo: repoFullName, path: targetPath ?? "" });
      if (effectiveBranch) qs.set("ref", effectiveBranch);
      await apiGet(`/api/quality/scan?${qs.toString()}`);
      const adapters = await apiGet<QualityAdapter[]>(`/api/quality/adapters?${qs.toString()}`);
      return { adapters };
    },
    enabled: !!repoFullName && !!targetPath && analysisToken > 0,
    staleTime: Infinity,
    retry: false,
  });

  // Hydrate the static-analysis panel from the last persisted scan for this
  // file (issues stored as counts) so it is populated on page load.
  const scanRunsQuery = useScanRuns("quality", repoFullName || undefined);
  const lastScan = (scanRunsQuery.data ?? []).find(
    (r) => r.path === targetPath && (!effectiveBranch || !r.ref || r.ref === effectiveBranch),
  );
  const persistedAdapters: QualityAdapter[] = lastScan
    ? lastScan.tools.map((t) => ({
        tool: t.tool,
        available: t.available,
        note: t.note ?? undefined,
        issueCount: t.issues,
      }))
    : [];
  const adapters = analysisQuery.data?.adapters?.length ? analysisQuery.data.adapters : persistedAdapters;
  const adapterIssueCount = (a: QualityAdapter) => a.issues?.length ?? a.issueCount ?? 0;
  const reviewRunsQuery = useReviewRuns(repoFullName);
  const reviewRuns = reviewRunsQuery.data;

  // AI review stream.
  const [activeReview, setActiveReview] = useState<ReviewTarget | null>(null);
  const [applied, setApplied] = useState<Set<string>>(new Set());
  const fail = devFail();
  const reviewPath = activeReview ? buildReviewPath(activeReview, fail) : null;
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

  const reviewMatches = activeReview != null && activeReview.repo === repoFullName;
  // On load (no review started this session) show the persisted findings of
  // the last completed review for this target — they are stored server-side
  // on every run, so the panel must not reset to "Not reviewed yet" on reload.
  const persistedFindingsQuery = useReviewFindings(
    repoFullName || undefined,
    selectedPr != null ? null : targetPath,
    selectedPr,
  );
  const persistedFindings: Finding[] = persistedFindingsQuery.data ?? [];
  const findingList = reviewMatches ? liveFindings : persistedFindings;
  const reviewError = reviewMatches ? streamError : null;
  const reviewDone = reviewMatches && findingsDone;
  const reviewRunning = reviewMatches && !findingsDone && !streamError;
  const persistedReviewed =
    !reviewMatches &&
    !!reviewRuns?.some((r) => (selectedPr != null ? r.pr === selectedPr : r.path === targetPath));
  const reviewSettled = reviewDone || persistedReviewed;

  // A completed review is persisted server-side; refresh history + findings + dashboard.
  useEffect(() => {
    if (reviewDone) {
      void qc.invalidateQueries({ queryKey: ["review-runs", repoFullName] });
      void qc.invalidateQueries({ queryKey: ["review-findings", repoFullName] });
      void qc.invalidateQueries({ queryKey: ["dashboard"] });
      void qc.invalidateQueries({ queryKey: ["metrics"] });
    }
  }, [reviewDone, repoFullName, qc]);

  // A completed scan is persisted server-side; refresh the hydrated panel + dashboard.
  useEffect(() => {
    if (analysisQuery.data) {
      void qc.invalidateQueries({ queryKey: ["scan-runs", "quality", repoFullName] });
      void qc.invalidateQueries({ queryKey: ["dashboard"] });
      void qc.invalidateQueries({ queryKey: ["metrics"] });
    }
  }, [analysisQuery.data, repoFullName, qc]);

  const startReview = () => {
    if (!repoFullName || (!selectedPr && !selectedFile)) return;
    const token = (activeReview?.token ?? 0) + 1;
    setApplied(new Set());
    setActiveReview({
      token,
      repo: repoFullName,
      pr: selectedPr,
      file: selectedPr ? null : selectedFile,
      ref: selectedPr ? null : effectiveBranch || null,
    });
  };

  const [patchFinding, setPatchFinding] = useState<Finding | null>(null);
  const [applying, setApplying] = useState(false);
  const [activeAdapter, setActiveAdapter] = useState<QualityAdapter | null>(null);

  const applyPatch = async () => {
    if (!patchFinding || !repoFullName) return;
    setApplying(true);
    try {
      const res = await apiPost<{ status: string; pr: number; url: string }>("/api/fixes/apply", {
        finding_id: patchFinding.id,
        target_file: patchFinding.path,
        repo: repoFullName,
      });
      setApplied((prev) => new Set(prev).add(patchFinding.id));
      toast(res.url ? `Review comment posted on PR #${res.pr}` : `Review comment posted on PR #${res.pr}`, "success");
      setPatchFinding(null);
      void qc.invalidateQueries({ queryKey: ["review-findings", repoFullName] });
      void qc.invalidateQueries({ queryKey: ["review-runs", repoFullName] });
      void qc.invalidateQueries({ queryKey: ["dashboard"] });
      void qc.invalidateQueries({ queryKey: ["metrics"] });
    } catch (err) {
      toast(errorMessage(err), "error");
    } finally {
      setApplying(false);
    }
  };

  const fileContent = useFileContent(repoId, selectedFile, effectiveBranch || undefined);
  const diffEntry = selectedFile ? diffFiles.find((f) => f.path === selectedFile) : undefined;

  // --- Write mode -----------------------------------------------------------
  // The editor is read-only by default. Write mode makes it editable; Save
  // commits the draft to a `devslm/edit/<path>` branch (never the default
  // branch) via PUT /api/repos/{id}/files/{path}.
  const [editMode, setEditMode] = useState(false);
  const [draft, setDraft] = useState<string | null>(null);
  const [draftPath, setDraftPath] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [pendingFile, setPendingFile] = useState<string | null>(null);
  const [savedOverride, setSavedOverride] = useState<{ path: string; content: string; branch: string } | null>(null);

  const originalContent =
    savedOverride && savedOverride.path === selectedFile && savedOverride.branch === effectiveBranch
      ? savedOverride.content
      : fileContent.data?.content ?? "";
  const isDirty =
    editMode && draft != null && draftPath === selectedFile && draft !== originalContent;
  const canEdit = !diffEntry && !!selectedFile;

  // (Re)initialise the draft whenever a different file becomes current.
  useEffect(() => {
    if (editMode && selectedFile && draftPath !== selectedFile && fileContent.data) {
      setDraft(fileContent.data.content);
      setDraftPath(selectedFile);
    }
  }, [editMode, selectedFile, draftPath, fileContent.data]);

  const selectFile = (path: string) => {
    if (path !== selectedFile && isDirty) {
      setPendingFile(path);
      return;
    }
    setSelectedFile(path);
    setDraft(null);
    setDraftPath(null);
  };

  const toggleEditMode = () => {
    if (!canEdit) return;
    if (editMode && isDirty) {
      setPendingFile(""); // reuse modal as discard confirmation for leaving edit mode
      return;
    }
    setEditMode((v) => !v);
    setDraft(null);
    setDraftPath(null);
  };

  const saveDraft = async (): Promise<boolean> => {
    if (!repoId || !selectedFile || draft == null) return false;
    setSaving(true);
    try {
      const encPath = selectedFile.split("/").map(encodeURIComponent).join("/");
      const res = await apiPut<{ branch: string; sha: string; url?: string }>(
        `/api/repos/${repoId}/files/${encPath}`,
        // Create the edit branch from the branch currently selected in the UI.
        { content: draft, base_branch: effectiveBranch || undefined },
      );
      setSavedOverride({ path: selectedFile, content: draft, branch: res.branch });
      void qc.invalidateQueries({ queryKey: ["branches", repoId] });
      void qc.invalidateQueries({ queryKey: ["tree", repoId] });
      void qc.invalidateQueries({ queryKey: ["file", repoId] });
      // Follow the save onto the edit branch so tree/editor/scan immediately
      // reflect what was just written (previously they kept reading the
      // default branch, hiding write-mode edits from the scan).
      if (res.branch !== effectiveBranch) {
        setSelectedBranch(res.branch);
        setAnalysisToken(0);
      }
      toast(`Saved to ${res.branch} (${res.sha})`, "success");
      void qc.invalidateQueries({ queryKey: ["dashboard"] });
      void qc.invalidateQueries({ queryKey: ["metrics"] });
      return true;
    } catch (err) {
      toast(errorMessage(err), "error");
      return false;
    } finally {
      setSaving(false);
    }
  };

  const confirmPendingSwitch = async (mode: "discard" | "save") => {
    const target = pendingFile;
    setPendingFile(null);
    if (mode === "save" && isDirty && !(await saveDraft())) return;
    if (target === "") {
      setEditMode(false);
      setDraft(null);
      setDraftPath(null);
      return;
    }
    if (target) {
      setSelectedFile(target);
      setDraft(null);
      setDraftPath(null);
    }
  };

  const canReview = !!repoFullName && (selectedPr != null || !!selectedFile);
  const analyzeDisabled = !repoFullName || !targetPath || analysisQuery.isFetching;

  // --- Code completion ------------------------------------------------------
  // Single-shot fill-in-the-middle through the code-completion SLM. The editor
  // text is the prefix; the model's real continuation is inserted at the cursor.
  const [completionCode, setCompletionCode] = useState("");
  const [completionResult, setCompletionResult] = useState("");
  const [completionModel, setCompletionModel] = useState<string | null>(null);
  const [completionUsage, setCompletionUsage] = useState<{
    prompt_tokens?: number;
    completion_tokens?: number;
  } | null>(null);
  const [completionLoading, setCompletionLoading] = useState(false);
  const [completionError, setCompletionError] = useState<ApiError | null>(null);
  const completionEditorRef = useRef<MonacoEditor.IStandaloneCodeEditor | null>(null);
  // Cursor position captured when Complete was pressed, so Insert lands where
  // the completion was requested even if focus has since moved to the result.
  const completionInsertPosRef = useRef<{ lineNumber: number; column: number } | null>(null);

  const useCurrentFile = () => {
    if (!fileContent.data?.content) return;
    setCompletionCode(fileContent.data.content);
    setCompletionResult("");
    setCompletionModel(null);
    setCompletionUsage(null);
    setCompletionError(null);
  };

  const requestCompletion = async () => {
    if (!completionCode.trim()) return;
    setCompletionLoading(true);
    setCompletionError(null);
    // Split the buffer at the cursor: the model must complete the code before
    // the cursor, bounded by the code after it. Sending the whole file as the
    // prefix made it continue at EOF (echoing the file's last line) instead
    // of finishing the incomplete line under the cursor.
    const editor = completionEditorRef.current;
    const position = editor?.getPosition() ?? null;
    completionInsertPosRef.current = position
      ? { lineNumber: position.lineNumber, column: position.column }
      : null;
    const model = editor?.getModel() ?? null;
    const offset =
      position && model ? Math.min(model.getOffsetAt(position), completionCode.length) : completionCode.length;
    const prefix = offset > 0 ? completionCode.slice(0, offset) : completionCode;
    const suffix = offset > 0 ? completionCode.slice(offset) : undefined;
    try {
      const res = await apiPost<{
        completion: string;
        model?: string | null;
        usage?: { prompt_tokens?: number; completion_tokens?: number };
      }>("/api/completion", {
        prefix,
        suffix,
        language: languageOf(selectedFile),
        fail: fail ?? undefined,
        max_tokens: 128,
      });
      setCompletionResult(res.completion ?? "");
      setCompletionModel(res.model ?? null);
      setCompletionUsage(res.usage ?? null);
    } catch (err) {
      setCompletionError(err instanceof ApiError ? err : new ApiError(errorMessage(err), "INTERNAL", 0));
    } finally {
      setCompletionLoading(false);
    }
  };

  const insertCompletion = () => {
    if (!completionResult) return;
    const editor = completionEditorRef.current;
    const position = completionInsertPosRef.current ?? editor?.getPosition() ?? null;
    if (!editor || !position) {
      setCompletionCode((c) => c + completionResult);
      return;
    }
    editor.executeEdits("devslm-completion", [
      {
        range: {
          startLineNumber: position.lineNumber,
          startColumn: position.column,
          endLineNumber: position.lineNumber,
          endColumn: position.column,
        },
        text: completionResult,
        forceMoveMarkers: true,
      },
    ]);
    editor.focus();
  };

  // In-page navigation: the repository explorer / review workflow and the
  // code-completion playground are separate views, so they no longer compete
  // for the same vertical space.
  const [tab, setTab] = useState<"analysis" | "completion">("analysis");

  return (
    <div className="flex flex-col gap-6 lg:gap-8">
      <PageHeader
        title="Code Analysis"
        description="Browse the repository, review a diff, and run AI review alongside static analysis without panels fighting for the same space."
      />

      <Tabs
        value={tab}
        onChange={(id) => setTab(id === "completion" ? "completion" : "analysis")}
        tabs={[
          { id: "analysis", label: "Code Analysis", icon: "code" },
          { id: "completion", label: "Code Completion", icon: "sparkles" },
        ]}
      />

      {tab === "analysis" && (
          <div className="flex flex-col gap-6">
            {/* Row 1: Repository explorer paired with the code/diff editor */}
            <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
              <Card
                title="Files"
                subtitle={repo?.fullName ?? (repoPending ? "loading…" : "—")}
                className="flex min-w-0 flex-col overflow-hidden lg:col-span-5 xl:col-span-4"
                bodyClassName="flex min-h-0 flex-1 flex-col"
                icon="layers"
                actions={
                  <span className="shrink-0 whitespace-nowrap text-[10px] uppercase tracking-[0.12em] text-slate-500">
                    ↑↓ · ⏎
                  </span>
                }
              >
                <div className="relative min-h-0 flex-1">
                  <div
                    className="max-h-[280px] overflow-auto rounded-lg outline-none focus-visible:ring-2 focus-visible:ring-alav/40 lg:absolute lg:inset-0 lg:max-h-none"
                    tabIndex={0}
                    onKeyDown={onTreeKeyDown}
                  >
                    {tree == null && !treeError && treePending && <SkeletonTreeRows rows={10} />}
                    {treeError && (
                      <QueryError error={treeError} onRetry={() => void treeQuery.refetch()} title="Couldn't load the file tree" />
                    )}
                    {!repoPending && repoId == null && tree == null && !treeError && (
                      <div className="flex h-full items-center justify-center">
                        <EmptyState title="No repository" hint="Connect GitHub from the Dashboard." icon="git-branch" />
                      </div>
                    )}
                    {tree && (
                      <TreeBranch
                        node={tree}
                        depth={0}
                        prefix=""
                        expanded={expanded}
                        onToggle={toggleDir}
                        selectedFile={selectedFile}
                        cursorPath={visibleFiles[cursor]?.path}
                        onSelect={selectFile}
                        registerRef={registerRef}
                      />
                    )}
                  </div>
                </div>
              </Card>

              <Card
                title={diffEntry || diffPending ? "Diff" : "Code"}
                subtitle={selectedFile ?? "select a file"}
                className="flex min-w-0 flex-col overflow-hidden lg:col-span-7 xl:col-span-8"
                bodyClassName="flex min-h-0 flex-1 flex-col"
                icon="code"
                actions={
                  <div className="flex flex-wrap items-center gap-2">
                    {branchesPending ? (
                      <SkeletonField className="h-[26px] w-40 sm:w-44" />
                    ) : (
                      <Select
                        className="w-36 sm:w-40"
                        value={effectiveBranch}
                        onChange={(e) => {
                          setSelectedBranch(e.target.value);
                          setDraft(null);
                          setDraftPath(null);
                          setActiveReview(null);
                          setAnalysisToken(0);
                        }}
                        disabled={selectedPr != null || isDirty || !branchOptions.length}
                        title={
                          selectedPr != null
                            ? "Branch applies in file mode — clear the PR selection to switch branches"
                            : isDirty
                              ? "Save or discard your edits before switching branch"
                              : "Branch to browse, scan and review (write-mode saves branch from this)"
                        }
                      >
                        {!branchOptions.length && <option value="">default branch</option>}
                        {branchOptions.map((b) => (
                          <option key={b.name} value={b.name}>
                            {b.name}
                            {b.default ? " (default)" : ""}
                          </option>
                        ))}
                      </Select>
                    )}
                    {pullsPending ? (
                      <SkeletonField className="h-[26px] w-44 sm:w-48" />
                    ) : (
                      <Select
                        className="w-44 sm:w-48"
                        value={selectedPr ?? ""}
                        onChange={(e) => setSelectedPr(e.target.value ? Number(e.target.value) : null)}
                        disabled={!pulls?.length}
                        title={pulls?.length ? "Review a pull request instead of a file" : "No open pull requests — file mode"}
                      >
                        <option value="">{pulls?.length ? "File mode" : "File mode (no open PRs)"}</option>
                        {(pulls ?? []).map((p) => (
                          <option key={p.id} value={p.number}>
                            #{p.number} · {p.title.slice(0, 24)}
                          </option>
                        ))}
                      </Select>
                    )}
                    <Button
                      size="xs"
                      variant={editMode ? "primary" : "secondary"}
                      uppercase
                      icon="code"
                      disabled={!canEdit}
                      title={diffEntry ? "Switch to file mode to edit" : "Toggle write mode"}
                      onClick={toggleEditMode}
                    >
                      {editMode ? "Write mode" : "Read mode"}
                    </Button>
                  </div>
                }
              >
          {pullsError && (
            <div className="mb-2">
              <QueryError error={pullsError} onRetry={() => void pullsQuery.refetch()} title="Couldn't load pull requests" />
            </div>
          )}
          {diffQuery.isError && (
            <div className="mb-2">
              <QueryError error={diffQuery.error} onRetry={() => void diffQuery.refetch()} title="Couldn't load the pull request diff" />
            </div>
          )}
          {fileContent.isError && !diffEntry && (
            <div className="mb-2">
              <QueryError error={fileContent.error} onRetry={() => void fileContent.refetch()} title="Couldn't load this file" />
            </div>
          )}
          <div className="h-[420px] overflow-hidden rounded-xl border border-line bg-surface">
            {diffPending ? (
              <SkeletonCodeLines lines={18} className="h-full" />
            ) : selectedFile && !diffEntry && fileContent.isPending ? (
              <SkeletonCodeLines lines={18} className="h-full" />
            ) : diffEntry ? (
              <DiffEditor
                height="100%"
                loading={<SkeletonCodeLines lines={18} className="h-full" />}
                theme="devslm-dark" beforeMount={defineDevslmTheme}
                original={diffEntry.original}
                modified={diffEntry.modified}
                language={languageOf(diffEntry.path)}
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
                loading={<SkeletonCodeLines lines={18} className="h-full" />}
                language={languageOf(selectedFile)}
                theme="devslm-dark" beforeMount={defineDevslmTheme}
                value={editMode && draft != null ? draft : (fileContent.data?.content ?? "// select a file from the tree")}
                onChange={(value) => {
                  setDraft(value ?? "");
                  setDraftPath(selectedFile);
                }}
                options={{
                  readOnly: !editMode,
                  minimap: { enabled: false },
                  fontSize: 12,
                  scrollBeyondLastLine: false,
                }}
              />
            )}
          </div>
          {editMode && !diffEntry && (
            <div className="mt-2 flex items-center justify-between gap-2">
              <span className="text-[10px] uppercase tracking-[0.16em] text-slate-500">
                {isDirty
                  ? "Unsaved changes — Save commits to a devslm/edit/<file> branch"
                  : "Write mode — no unsaved changes"}
              </span>
              <span className="flex items-center gap-2">
                <Button
                  size="xs"
                  variant="secondary"
                  uppercase
                  disabled={!isDirty || saving}
                  onClick={() => {
                    setDraft(originalContent);
                    toast("Changes discarded", "success");
                  }}
                >
                  Discard
                </Button>
                <Button
                  size="xs"
                  variant="primary"
                  uppercase
                  icon="check"
                  loading={saving}
                  disabled={!isDirty || saving || !selectedFile}
                  onClick={() => void saveDraft()}
                >
                  {saving ? "Saving…" : "Save"}
                </Button>
              </span>
            </div>
          )}
        </Card>
            </div>

            {/* Row 2: Static analysis paired with AI review */}
            <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
              <Card
                title="Static analysis"
                subtitle={
                  analysisQuery.isFetching
                    ? "Analyzing…"
                    : analysisQuery.isError
                      ? "Analysis failed"
                      : analysisToken > 0
                        ? `Analyzed · ${targetPath ?? ""}${effectiveBranch && !selectedPr ? ` @ ${effectiveBranch}` : ""}`
                        : lastScan
                          ? `Last scan · ${targetPath ?? ""}${lastScan.ref ? ` @ ${lastScan.ref}` : ""}`
                          : targetPath
                            ? `${targetPath}${effectiveBranch && !selectedPr ? ` @ ${effectiveBranch}` : ""}`
                            : "select a file"
                }
                className="flex min-w-0 flex-col overflow-hidden lg:col-span-5 xl:col-span-4"
                bodyClassName="flex min-h-0 flex-1 flex-col"
                icon="shield"
                actions={
                  <Button size="xs" variant="secondary" uppercase disabled={analyzeDisabled} onClick={() => setAnalysisToken((t) => t + 1)}>
                    {analysisQuery.isFetching ? "Running…" : "Run scan"}
                  </Button>
                }
              >
                {analysisQuery.isError && (
                  <div className="mb-3 flex items-center justify-between gap-2 rounded-lg border border-danger/25 bg-danger/[0.08] px-3 py-2 text-xs text-danger">
                    <span>{errorMessage(analysisQuery.error)}</span>
                    <Button size="xs" variant="secondary" uppercase onClick={() => setAnalysisToken((t) => t + 1)}>
                      Retry
                    </Button>
                  </div>
                )}
                {analysisQuery.isFetching && !adapters.length && (
                  <div className="flex flex-col divide-y divide-line" role="status" aria-label="Loading">
                    <span className="sr-only">Running analysis…</span>
                    {Array.from({ length: 3 }).map((_, i) => (
                      <div key={i} aria-hidden="true" className="flex items-center justify-between py-2">
                        <span className="flex items-center gap-2">
                          <Skeleton className="h-4 w-4 rounded" />
                          <Skeleton className="h-3.5 w-28" />
                        </span>
                        <Skeleton className="h-3.5 w-16" />
                      </div>
                    ))}
                  </div>
                )}
                {analysisToken === 0 && !adapters.length && !analysisQuery.isFetching && (
                  <div className="flex flex-1 items-center justify-center">
                    <EmptyState title="Not analyzed yet" hint="Run a scan of the selected real repository file." icon="shield" />
                  </div>
                )}
                {analysisToken > 0 && !analysisQuery.isFetching && !adapters.length && !analysisQuery.isError && (
                  <div className="flex flex-1 items-center justify-center">
                    <EmptyState title="No adapters" hint="No static analysis adapters are available." icon="shield" />
                  </div>
                )}
                {!!adapters.length && (
                  <ul className="divide-y divide-line">
                    {adapters.map((a) => (
                      <li key={a.tool}>
                        <button
                          className="group flex w-full items-center justify-between gap-3 py-2.5 text-left text-xs"
                          onClick={() => setActiveAdapter(a)}
                        >
                          <span className="flex min-w-0 items-center gap-2 uppercase tracking-[0.1em] text-slate-400">
                            <Icon name="shield" size={13} className="shrink-0 text-slate-500 group-hover:text-slate-400" />
                            <span className="truncate">{a.tool}</span>
                          </span>
                          <span className="flex shrink-0 items-center gap-1.5 whitespace-nowrap">
                            <span className="text-slate-300">
                              {a.available === false ? "unavailable" : `${adapterIssueCount(a)} issues`}
                            </span>
                            <Icon name="chevron-right" size={13} className="text-slate-600" />
                          </span>
                        </button>
                      </li>
                    ))}
                  </ul>
                )}
              </Card>

              <Card
                title="AI review"
                subtitle={`${findingList.length} findings · ${selectedPr ? `PR #${selectedPr}` : selectedFile ?? "no target"}`}
                className="flex min-w-0 flex-col overflow-hidden lg:col-span-7 xl:col-span-8"
                bodyClassName="flex min-h-0 flex-1 flex-col"
                icon="sparkles"
                actions={
                  <Button
                    size="xs"
                    variant="primary"
                    uppercase
                    icon="sparkles"
                    disabled={!canReview || reviewRunning}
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
                  <p className="mb-2 text-[10px] uppercase tracking-[0.16em] text-slate-500">
                    Reviewing {selectedPr ? `PR #${selectedPr}` : selectedFile}…
                  </p>
                )}
                {findingList.length > 0 ? (
                  <ul className="flex max-h-[360px] flex-col gap-3 overflow-auto pr-1">
                    {findingList.map((f) => {
                      const isApplied = applied.has(f.id) || f.status === "applied";
                      return (
                        <li key={f.id} className="rounded-xl border border-line bg-raised/50 p-3.5">
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <div className="flex min-w-0 items-center gap-2">
                              <span className="font-mono text-xs font-semibold text-slate-300">F-{f.id}</span>
                              <span className="flex min-w-0 items-center gap-1 truncate font-mono text-[10px] text-slate-500">
                                <Icon name="file-code" size={11} className="shrink-0" />
                                {f.path}:{f.line} · {f.category}
                              </span>
                            </div>
                            <Pill label={f.severity} tone={f.severity} />
                          </div>
                          <p className="mt-2 text-xs leading-relaxed text-slate-300">{f.message}</p>
                          {f.suggested_patch?.trim() ? (
                            <details className="mt-2.5 rounded-lg border border-line bg-surface/60">
                              <summary className="cursor-pointer px-2.5 py-1.5 text-[10px] font-medium uppercase tracking-[0.14em] text-slate-400 hover:text-slate-300">
                                Suggested fix
                              </summary>
                              <pre className="overflow-auto border-t border-line px-2.5 py-2 font-mono text-[11px] leading-relaxed text-success">
                                {f.suggested_patch}
                              </pre>
                            </details>
                          ) : null}
                          {(activeReview?.pr ?? selectedPr) != null && (
                            <Button
                              size="xs"
                              variant="subtle"
                              uppercase
                              className="mt-2.5"
                              disabled={isApplied}
                              onClick={() => setPatchFinding(f)}
                            >
                              {isApplied ? "Applied" : "Apply as review comment"}
                            </Button>
                          )}
                        </li>
                      );
                    })}
                  </ul>
                ) : !reviewError ? (
                  reviewRunning || (!reviewMatches && persistedFindingsQuery.isPending) ? (
                    <div className="flex flex-col gap-3" role="status" aria-label="Loading">
                      <span className="sr-only">Review running…</span>
                      {Array.from({ length: 2 }).map((_, i) => (
                        <div key={i} aria-hidden="true" className="rounded-xl border border-line bg-raised/50 p-3.5">
                          <div className="flex items-center justify-between">
                            <Skeleton className="h-3.5 w-10" />
                            <Skeleton className="h-5 w-16 rounded-full" />
                          </div>
                          <Skeleton className="mt-2.5 h-3.5 w-full" />
                          <Skeleton className="mt-1.5 h-3.5 w-3/4" />
                          <Skeleton className="mt-2 h-3 w-1/2" />
                          <Skeleton className="mt-2.5 h-6 w-40 rounded-md" />
                        </div>
                      ))}
                    </div>
                  ) : (
                    <div className="flex flex-1 items-center justify-center">
                      <EmptyState
                        title={reviewSettled ? "No findings" : "Not reviewed yet"}
                        hint={
                          reviewSettled
                            ? "The last completed review returned no findings for this target."
                            : canReview
                              ? `Review ${selectedPr ? `PR #${selectedPr}` : `file ${selectedFile}`} with the configured model.`
                              : "Select a pull request or a file first."
                        }
                        icon={reviewSettled ? "check" : "sparkles"}
                      />
                    </div>
                  )
                ) : null}
              </Card>
            </div>

            {/* Row 3: Full-width persisted review history */}
            <Card
              title="Review history"
              subtitle={
                repoFullName
                  ? reviewRuns
                    ? `${repoFullName} · ${reviewRuns.length} runs · persisted`
                    : repoFullName
                  : repoPending
                    ? "loading…"
                    : "no repository"
              }
              className="min-w-0 overflow-hidden"
              icon="clock"
            >
              {!repoFullName &&
                (repoPending ? (
                  <SkeletonTable rows={3} colWidths="1.6fr 1.4fr 1.4fr 0.7fr 0.7fr 0.8fr 0.9fr" />
                ) : (
                  <EmptyState title="No repository" hint="Select a repository to see its AI-review history." icon="git-branch" />
                ))}
              {repoFullName && reviewRunsQuery.isError && (
                <QueryError error={reviewRunsQuery.error} onRetry={() => void reviewRunsQuery.refetch()} title="Couldn't load review history" />
              )}
              {repoFullName && reviewRuns == null && !reviewRunsQuery.isError && (
                <SkeletonTable rows={3} colWidths="1.6fr 1.4fr 1.4fr 0.7fr 0.7fr 0.8fr 0.9fr" />
              )}
              {repoFullName && reviewRuns != null && !reviewRuns.length && (
                <EmptyState
                  title="No reviews yet"
                  hint="Run an AI review — each completed review is stored here and can be revisited without re-running the model."
                  icon="sparkles"
                />
              )}
              {repoFullName && !!reviewRuns?.length && (
                <div className="overflow-x-auto rounded-xl border border-line">
                  <table className="w-full text-left text-xs">
                    <thead className="bg-raised/60">
                      <tr className="text-[10px] uppercase tracking-[0.14em] text-slate-400">
                        <th className="whitespace-nowrap px-3 py-2">When</th>
                        <th className="whitespace-nowrap px-3 py-2">Target</th>
                        <th className="whitespace-nowrap px-3 py-2">Model</th>
                        <th className="whitespace-nowrap px-3 py-2">Findings</th>
                        <th className="whitespace-nowrap px-3 py-2">Critical</th>
                        <th className="whitespace-nowrap px-3 py-2">Tokens</th>
                        <th className="whitespace-nowrap px-3 py-2">Duration</th>
                      </tr>
                    </thead>
                    <tbody>
                      {reviewRuns.map((r) => (
                        <tr key={r.id} className="border-t border-line">
                          <td className="whitespace-nowrap px-3 py-2 font-mono text-slate-500">
                            {r.createdAt.slice(0, 19).replace("T", " ")}
                          </td>
                          <td className="whitespace-nowrap px-3 py-2 font-mono text-slate-400">
                            {r.pr != null ? `PR #${r.pr}` : r.path || "(repo)"}
                            {r.ref ? ` @ ${r.ref}` : ""}
                          </td>
                          <td className="whitespace-nowrap px-3 py-2 text-slate-300">{r.model}</td>
                          <td className="px-3 py-2 tabular-nums text-slate-300">{r.findings}</td>
                          <td className={`px-3 py-2 tabular-nums ${r.critical ? "font-medium text-danger" : "text-slate-300"}`}>{r.critical}</td>
                          <td className="px-3 py-2 tabular-nums text-slate-400">{r.tokensUsed}</td>
                          <td className="whitespace-nowrap px-3 py-2 tabular-nums text-slate-400">{r.durationMs ? `${r.durationMs} ms` : "—"}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </Card>
          </div>
        )}

        {tab === "completion" && (
          <Card
            title="Code Completion"
            subtitle="Fill-in-the-middle continuation from the code-completion SLM (task: code_completion)"
            className="min-w-0 overflow-hidden"
            icon="sparkles"
            actions={
              <div className="flex flex-wrap items-center gap-2">
                <Button
                  size="xs"
                  variant="secondary"
                  uppercase
                  disabled={!fileContent.data?.content}
                  title={fileContent.data?.content ? "Load the selected file's current content" : "Select a file to load"}
                  onClick={useCurrentFile}
                >
                  Use selected file
                </Button>
                <Button
                  size="xs"
                  variant="primary"
                  uppercase
                  icon="sparkles"
                  loading={completionLoading}
                  disabled={completionLoading || !completionCode.trim()}
                  onClick={() => void requestCompletion()}
                >
                  {completionLoading ? "Completing…" : "Complete"}
                </Button>
              </div>
            }
          >
            <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
              <div className="flex min-w-0 flex-col gap-2">
                <div className="flex min-h-[22px] items-center justify-between gap-2">
                  <span className="text-[10px] uppercase tracking-[0.16em] text-slate-500">Code — the cursor marks the insertion point</span>
                </div>
                <div className="h-[340px] overflow-hidden rounded-xl border border-line bg-surface">
                  <Editor
                    height="100%"
                    language={languageOf(selectedFile)}
                    theme="devslm-dark"
                    beforeMount={defineDevslmTheme}
                    value={completionCode}
                    onChange={(value) => setCompletionCode(value ?? "")}
                    onMount={(ed) => {
                      completionEditorRef.current = ed;
                    }}
                    options={{
                      minimap: { enabled: false },
                      fontSize: 12,
                      scrollBeyondLastLine: false,
                      lineNumbersMinChars: 3,
                      tabSize: 4,
                    }}
                  />
                </div>
                <span className="text-[11px] text-slate-500">
                  Type or paste code, place the cursor where the completion should go, then press Complete.
                </span>
              </div>

              <div className="flex min-w-0 flex-col gap-2">
                <div className="flex min-h-[22px] items-center justify-between gap-2">
                  <span className="text-[10px] uppercase tracking-[0.16em] text-slate-500">Model completion</span>
                  {completionModel && <Pill label={completionModel} tone="slate" />}
                </div>
                <div className="flex h-[340px] flex-col gap-2 overflow-auto rounded-xl border border-line bg-surface p-3.5">
                  {completionError ? (
                    <ErrorState
                      error={completionError}
                      onRetry={() => void requestCompletion()}
                      onNewThread={() => void requestCompletion()}
                    />
                  ) : completionLoading ? (
                    <div className="flex flex-1 items-center justify-center gap-2 text-xs text-slate-400" role="status" aria-label="Loading">
                      <span className="h-3.5 w-3.5 animate-spin rounded-full border-2 border-slate-700 border-t-slate-100" />
                      Running real inference on the code-completion SLM…
                    </div>
                  ) : completionResult ? (
                    <>
                      <pre className="whitespace-pre-wrap break-words font-mono text-[11px] leading-relaxed text-success">
                        {completionResult}
                      </pre>
                      <div className="mt-auto flex flex-wrap items-center gap-2 border-t border-line pt-2.5">
                        <Button size="xs" variant="primary" uppercase icon="check" onClick={insertCompletion}>
                          Insert at cursor
                        </Button>
                        {completionUsage && (
                          <span className="font-mono text-[10px] text-slate-500">
                            {completionUsage.prompt_tokens ?? 0} in · {completionUsage.completion_tokens ?? 0} out
                          </span>
                        )}
                      </div>
                    </>
                  ) : (
                    <div className="flex flex-1 items-center justify-center">
                      <EmptyState
                        title="No completion yet"
                        hint="Enter code on the left and press Complete — the model returns a real continuation."
                        icon="sparkles"
                      />
                    </div>
                  )}
                </div>
                <span className="text-[11px] text-slate-500">
                  Generated continuations can be inserted directly at the active cursor position.
                </span>
              </div>
            </div>
          </Card>
        )}

      <Modal
        open={pendingFile != null}
        title="Unsaved changes"
        onClose={() => setPendingFile(null)}
        footer={
          <>
            <Button variant="secondary" size="sm" onClick={() => setPendingFile(null)}>
              Keep editing
            </Button>
            <Button variant="secondary" size="sm" onClick={() => void confirmPendingSwitch("discard")}>
              Discard changes
            </Button>
            <Button variant="primary" size="sm" icon="check" loading={saving} onClick={() => void confirmPendingSwitch("save")}>
              Save &amp; continue
            </Button>
          </>
        }
      >
        <p className="text-xs leading-relaxed text-slate-300">
          {pendingFile
            ? `You have unsaved edits in ${selectedFile}. Save them to a devslm/edit/<file> branch, or discard them before switching files.`
            : `You have unsaved edits in ${selectedFile}. Save them to a devslm/edit/<file> branch, or discard them before leaving write mode.`}
        </p>
      </Modal>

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
              {applying ? "Posting…" : "Post review comment"}
            </Button>
          </>
        }
      >
        <p className="mb-2 text-xs text-slate-400">
          Posts a review comment (with the suggested change, when provided) to PR #{activeReview?.pr ?? selectedPr ?? "—"} on GitHub.
          Nothing is written to a branch.
        </p>
        <pre className="overflow-auto rounded-xl border border-line bg-raised/70 p-3 font-mono text-xs leading-relaxed text-slate-300">
          {patchFinding?.suggested_patch || "(no suggested patch provided)"}
        </pre>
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
              className="flex items-start justify-between gap-3 rounded-xl border border-line bg-raised/60 p-2.5 text-xs"
            >
              <span>
                <span className="font-mono text-slate-500">line {issue.line} · </span>
                {issue.message}
                <span className="ml-1 font-mono text-slate-500">({issue.rule})</span>
              </span>
              <Pill label={issue.severity} tone={issue.severity} />
            </li>
          ))}
          {!activeAdapter?.issues?.length && (
            <li className="text-xs text-slate-500">
              {(activeAdapter?.issueCount ?? 0) > 0
                ? `${activeAdapter?.issueCount} issue(s) in the last persisted scan (counts only) — run a new scan for line-level detail.`
                : "No issues reported."}
            </li>
          )}
        </ul>
      </Modal>
    </div>
  );
}
