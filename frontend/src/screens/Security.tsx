import { useEffect, useRef, useState } from "react";
import type { KeyboardEvent as ReactKeyboardEvent } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { Button } from "../components/Button";
import { Card } from "../components/Card";
import { EmptyState } from "../components/EmptyState";
import { Icon } from "../components/Icon";
import type { IconName } from "../components/Icon";
import { KpiTile } from "../components/KpiTile";
import { Pill } from "../components/Pill";
import { Select } from "../components/Select";
import { Skeleton, SkeletonKpiTile, SkeletonTable, SkeletonToggleRow } from "../components/Skeleton";
import { QueryError } from "../components/ErrorState";
import { Toggle } from "../components/Toggle";
import { useToast } from "../components/Toast";
import { ApiError, apiPost, apiPut, errorMessage, sseUrl } from "../api/client";
import {
  useApprovals,
  useAudit,
  useSafeguards,
  useScanRuns,
  useSecurityCounts,
  useSecurityFindings,
} from "../api/queries";
import { useActiveRepo, useActiveRepoPending } from "../lib/useActiveRepo";
import { useSSE } from "../lib/sse";
import type { SecurityCounts, SecurityScanResult, ThreatEvent } from "../api/types";

const LABELS: Record<string, string> = {
  input_validation: "Input validation",
  output_filter: "Output filter",
  sandbox_execution: "Sandbox execution",
  tool_allowlist: "Tool allowlist",
  human_in_loop: "Human-in-the-loop",
  audit_logging: "Audit logging",
};

// KPI tile -> ThreatEvent.category, so clicking a tile filters the feed.
const KPI_CATEGORY: Record<string, string> = {
  blockedPrompts: "input_blocked",
  secretsFiltered: "output_redacted",
  toolViolations: "tool_blocked",
  unsafeOutputs: "output_redacted",
};

const KPI_TILES: Array<{
  key: keyof Omit<SecurityCounts, "window">;
  label: string;
  icon: IconName;
  accent: "brand" | "warn" | "danger";
}> = [
  { key: "blockedPrompts", label: "Blocked prompts", icon: "shield", accent: "brand" },
  { key: "secretsFiltered", label: "Secrets filtered", icon: "lock", accent: "warn" },
  { key: "toolViolations", label: "Tool violations", icon: "alert-triangle", accent: "danger" },
  { key: "unsafeOutputs", label: "Unsafe outputs", icon: "alert-octagon", accent: "danger" },
];

export default function Security() {
  const qc = useQueryClient();
  const toast = useToast();
  const repo = useActiveRepo();
  const repoPending = useActiveRepoPending();
  const repoName = repo?.fullName ?? "";
  const countsQuery = useSecurityCounts();
  const counts = countsQuery.data;
  const safeguardsQuery = useSafeguards();
  const safeguards = safeguardsQuery.data;
  const approvalsQuery = useApprovals("pending");
  const approvals = approvalsQuery.data;
  const auditQuery = useAudit(20);
  const audit = auditQuery.data;
  const findingsQuery = useSecurityFindings(repoName);
  const findings = findingsQuery.data;
  const findingsPending = findingsQuery.isPending;
  const findingsError = findingsQuery.isError;
  const findingsErr = findingsQuery.error;
  const scansQuery = useScanRuns("security", repoName);
  const scans = scansQuery.data;
  const { events } = useSSE(sseUrl("/api/security/threats"));
  const [filter, setFilter] = useState<string | null>(null);
  const [openThreat, setOpenThreat] = useState<number | null>(null);
  const [tool, setTool] = useState("deploy");
  const [running, setRunning] = useState(false);
  const [scanning, setScanning] = useState(false);
  const [lastScan, setLastScan] = useState<SecurityScanResult | null>(null);

  const allThreats = (events as ThreatEvent[]).filter((t) => t?.detector);
  const threats = filter ? allThreats.filter((t) => t.category === filter) : allThreats;
  const visibleThreats = threats.slice(0, 12);

  // Roving keyboard navigation for the threat feed (↑ ↓ · ⏎).
  const [threatCursor, setThreatCursor] = useState(0);
  const threatRefs = useRef<Map<number, HTMLButtonElement>>(new Map());
  const registerThreatRef = (id: number, el: HTMLButtonElement | null) => {
    if (el) threatRefs.current.set(id, el);
    else threatRefs.current.delete(id);
  };
  useEffect(() => {
    setThreatCursor((c) => Math.min(c, Math.max(0, visibleThreats.length - 1)));
  }, [visibleThreats.length]);
  useEffect(() => {
    const id = visibleThreats[threatCursor]?.id;
    if (id != null) threatRefs.current.get(id)?.scrollIntoView({ block: "nearest" });
  }, [threatCursor, visibleThreats]);
  const onThreatKeyDown = (e: ReactKeyboardEvent) => {
    if (!visibleThreats.length) return;
    if (e.key === "ArrowDown") {
      e.preventDefault();
      setThreatCursor((c) => Math.min(visibleThreats.length - 1, c + 1));
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setThreatCursor((c) => Math.max(0, c - 1));
    } else if (e.key === "Enter") {
      e.preventDefault();
      const t = visibleThreats[threatCursor];
      if (t) setOpenThreat(openThreat === t.id ? null : t.id);
    }
  };

  async function toggle(name: string, enabled: boolean) {
    try {
      await apiPut(`/api/security/safeguards/${name}`, { enabled });
      await qc.invalidateQueries({ queryKey: ["safeguards"] });
      toast(`${LABELS[name]} ${enabled ? "enabled" : "disabled"}`);
    } catch (err) {
      toast(errorMessage(err), "error");
    }
  }
  async function resolve(id: number, action: "approve" | "deny") {
    try {
      await apiPost(`/api/security/approvals/${id}/${action}`);
      await qc.invalidateQueries({ queryKey: ["approvals", "pending"] });
      await qc.invalidateQueries({ queryKey: ["environments"] });
      await qc.invalidateQueries({ queryKey: ["deploy-history"] });
      toast(`Approval #${id} ${action}d`, "success");
    } catch (err) {
      toast(errorMessage(err), "error");
    }
  }
  async function scanRepo() {
    if (scanning || !repoName) return;
    setScanning(true);
    try {
      const res = await apiPost<SecurityScanResult>("/api/security/scan", {
        repo: repoName,
        ref: repo?.defaultBranch,
      });
      setLastScan(res);
      await qc.invalidateQueries({ queryKey: ["security-findings", repoName] });
      await qc.invalidateQueries({ queryKey: ["scan-runs", "security", repoName, 30] });
      await qc.invalidateQueries({ queryKey: ["audit", 20] });
      toast(`Scanned ${res.filesScanned} files · ${res.findings} findings`, "success");
    } catch (err) {
      toast(errorMessage(err), "error");
    } finally {
      setScanning(false);
    }
  }
  async function runTool() {
    if (running) return;
    setRunning(true);
    try {
      const res = await apiPost<{ result: { sandboxed?: boolean } }>("/api/security/simulate-tool", {
        agent_id: "devops",
        tool,
        payload: { env: "production", version: "v1.43.0" },
      });
      toast(`"${tool}" executed${res.result?.sandboxed ? " in sandbox" : ""}`, "success");
    } catch (err) {
      if (err instanceof ApiError && err.code === "APPROVAL_REQUIRED") {
        toast(`Approval required for "${tool}" — see Pending approvals`);
      } else {
        toast(errorMessage(err), "error");
      }
    } finally {
      setRunning(false);
      await qc.invalidateQueries({ queryKey: ["approvals", "pending"] });
      await qc.invalidateQueries({ queryKey: ["audit", 20] });
    }
  }

  return (
    <div className="flex flex-col gap-5">
      <div className="grid grid-cols-4 gap-4">
        {countsQuery.isPending &&
          Array.from({ length: 4 }).map((_, i) => <SkeletonKpiTile key={i} />)}
        {!countsQuery.isPending &&
        KPI_TILES.map(({ key, label, icon, accent }) => {
          const category = KPI_CATEGORY[key];
          const active = filter === category;
          return (
            <button
              key={key}
              onClick={() => setFilter(active ? null : category)}
              className={`rounded-xl text-left transition-shadow ${active ? "ring-2 ring-slate-500 ring-offset-2 ring-offset-slate-50 dark:ring-offset-slate-950" : ""}`}
            >
              <KpiTile
                label={label}
                value={counts ? counts[key] : "—"}
                hint={active ? "filtering · click to clear" : "click to filter"}
                icon={icon}
                accent={accent}
              />
            </button>
          );
        })}
      </div>
      {countsQuery.isError && (
        <QueryError error={countsQuery.error} onRetry={() => void countsQuery.refetch()} title="Couldn't load security counts" />
      )}

      <Card
        title="Repository security scan"
        subtitle={repoName || "no repository"}
        icon="shield-check"
        actions={
          <Button
            size="sm"
            variant="primary"
            uppercase
            icon="shield"
            onClick={scanRepo}
            disabled={scanning || !repoName}
          >
            {scanning ? "SCANNING…" : "SCAN REPOSITORY"}
          </Button>
        }
      >
        {!repoName &&
          (repoPending ? (
            <SkeletonTable rows={4} colWidths="110px 1fr 2fr" />
          ) : (
            <EmptyState
              title="No repository"
              hint="Connect GitHub from the Dashboard to scan a live repository."
              icon="git-branch"
            />
          ))}
        {repoName && (
          <>
            <div className="mb-3 flex flex-wrap items-center gap-3 text-xs text-slate-500 dark:text-slate-400">
              <span>
                Static analysis + secret patterns over real file contents at{" "}
                <span className="font-mono text-slate-700 dark:text-slate-300">{repo?.defaultBranch}</span>
              </span>
              {lastScan && (
                <span className="text-slate-400 dark:text-slate-500">
                  last scan: {lastScan.filesScanned} files · {lastScan.findings} findings
                </span>
              )}
            </div>

            {findingsPending && <SkeletonTable rows={4} colWidths="110px 1fr 2fr" />}
            {findingsError && (
              <QueryError error={findingsErr} onRetry={() => void findingsQuery.refetch()} title="Couldn't load findings" />
            )}
            {findings != null && (
              <div className="overflow-auto rounded-xl border border-slate-200 dark:border-slate-800">
                <table className="w-full text-left text-xs">
                  <thead className="bg-slate-50 dark:bg-slate-950">
                    <tr className="text-[10px] uppercase tracking-[0.14em] text-slate-500 dark:text-slate-400">
                      <th className="px-3 py-2">Severity</th>
                      <th className="px-3 py-2">Location</th>
                      <th className="px-3 py-2">Finding</th>
                    </tr>
                  </thead>
                  <tbody>
                    {(findings ?? []).map((f) => (
                      <tr key={f.id} className="border-t border-slate-100 dark:border-slate-800">
                        <td className="px-3 py-2">
                          <Pill label={f.severity} tone={f.severity} />
                        </td>
                        <td className="px-3 py-2 font-mono text-slate-500 dark:text-slate-400">
                          {f.path}
                          {f.line ? `:${f.line}` : ""}
                        </td>
                        <td className="px-3 py-2 text-slate-700 dark:text-slate-300">{f.message}</td>
                      </tr>
                    ))}
                    {!findings.length && (
                      <tr>
                        <td colSpan={3} className="px-3 py-8">
                          <EmptyState
                            title="No findings"
                            hint="Run a scan to analyze this repository's real files for static issues and secrets."
                            icon="shield-check"
                          />
                        </td>
                      </tr>
                    )}
                  </tbody>
                </table>
              </div>
            )}
          </>
        )}
      </Card>

      <Card
        title="Scan history"
        subtitle={repoName ? (scans ? `${scans.length} runs · persisted` : "…") : "no repository"}
        icon="clock"
      >
        {!repoName &&
          (repoPending ? (
            <SkeletonTable rows={3} colWidths="2fr 1fr 0.7fr 0.9fr 0.8fr 1.4fr" />
          ) : (
            <EmptyState title="No repository" hint="Select a repository to see its security-scan history." icon="git-branch" />
          ))}
        {repoName && scansQuery.isError && (
          <QueryError error={scansQuery.error} onRetry={() => void scansQuery.refetch()} title="Couldn't load scan history" />
        )}
        {repoName && scans == null && !scansQuery.isError && (
          <SkeletonTable rows={3} colWidths="2fr 1fr 0.7fr 0.9fr 0.8fr 1.4fr" />
        )}
        {repoName && scans != null && !scans.length && (
          <EmptyState
            title="No scans yet"
            hint="Run a repository scan — every run is stored here and can be revisited without re-scanning."
            icon="shield-check"
          />
        )}
        {repoName && !!scans?.length && (
          <div className="overflow-auto rounded-xl border border-slate-200 dark:border-slate-800">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50 dark:bg-slate-950">
                <tr className="text-[10px] uppercase tracking-[0.14em] text-slate-500 dark:text-slate-400">
                  <th className="px-3 py-2">When</th>
                  <th className="px-3 py-2">Ref</th>
                  <th className="px-3 py-2">Files</th>
                  <th className="px-3 py-2">Findings</th>
                  <th className="px-3 py-2">Critical</th>
                  <th className="px-3 py-2">Tools</th>
                </tr>
              </thead>
              <tbody>
                {scans.map((s) => (
                  <tr key={s.id} className="border-t border-slate-100 dark:border-slate-800">
                    <td className="px-3 py-2 font-mono text-slate-400 dark:text-slate-500">{s.createdAt.slice(0, 19).replace("T", " ")}</td>
                    <td className="px-3 py-2 font-mono text-slate-500 dark:text-slate-400">{s.ref || "(default)"}</td>
                    <td className="px-3 py-2 tabular-nums text-slate-700 dark:text-slate-300">{s.filesScanned}</td>
                    <td className="px-3 py-2 tabular-nums text-slate-700 dark:text-slate-300">{s.findings}</td>
                    <td className={`px-3 py-2 tabular-nums ${s.critical ? "font-medium text-danger" : "text-slate-700 dark:text-slate-300"}`}>{s.critical}</td>
                    <td className="px-3 py-2 text-slate-500 dark:text-slate-400">
                      {(s.tools ?? []).map((t) => `${t.tool}:${t.issues}`).join(" · ")}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      <div className="grid grid-cols-3 gap-4">
        <Card
          title="Threat feed"
          subtitle={filter ? `${filter} · ${threats.length} shown` : "live"}
          className="col-span-2"
          icon="shield-check"
          actions={
            filter ? (
              <Button size="xs" variant="ghost" onClick={() => setFilter(null)}>
                clear filter
              </Button>
            ) : (
              <span className="flex items-center gap-1.5 text-[10px] uppercase tracking-[0.12em] text-slate-400 dark:text-slate-500">
                <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-success" />
                ↑↓ · ⏎
              </span>
            )
          }
        >
          <div
            className="max-h-[320px] overflow-auto rounded-lg outline-none focus-visible:ring-2 focus-visible:ring-slate-500/40"
            tabIndex={0}
            onKeyDown={onThreatKeyDown}
          >
            <ul className="divide-y divide-slate-100 dark:divide-slate-800">
              {visibleThreats.map((t, i) => (
                <li key={t.id} className="py-2 text-xs">
                  <button
                    ref={(el) => registerThreatRef(t.id, el)}
                    className={`flex w-full items-center justify-between gap-2 rounded-md px-1.5 py-1 text-left ${
                      i === threatCursor ? "bg-slate-50 dark:bg-slate-950 ring-1 ring-inset ring-slate-200" : ""
                    }`}
                    onClick={() => setOpenThreat(openThreat === t.id ? null : t.id)}
                  >
                    <span className="flex min-w-0 items-center gap-2">
                      <Icon name="alert-triangle" size={13} className="shrink-0 text-slate-300 dark:text-slate-600" />
                      <span className="truncate text-slate-700 dark:text-slate-300">
                        <span className="font-mono text-slate-400 dark:text-slate-500">{t.detector}</span> · {t.detail}
                      </span>
                    </span>
                    <Pill label={t.severity} tone={t.severity} />
                  </button>
                  {openThreat === t.id && (
                    <div className="mt-2 flex flex-col gap-1.5 rounded-xl border border-slate-200 bg-slate-50 dark:border-slate-800 dark:bg-slate-950 p-3">
                      <Row k="Raw input" v={t.rawInput} />
                      <Row k="Detector" v={t.detector} />
                      <Row k="Action" v={t.action} />
                      <Row k="Agent" v={t.agentId} />
                      <Row k="Category" v={t.category} />
                    </div>
                  )}
                </li>
              ))}
              {!visibleThreats.length && (
                <li className="py-8 text-center text-xs text-slate-400 dark:text-slate-500">
                  {filter ? "No events in this category" : "Waiting for events…"}
                </li>
              )}
            </ul>
          </div>
        </Card>

        <Card title="Safeguards" subtitle={safeguards ? `${safeguards.active} / ${safeguards.total} active` : "…"} icon="lock">
          {safeguardsQuery.isPending ? (
            <div className="flex flex-col divide-y divide-slate-100 dark:divide-slate-800" role="status" aria-label="Loading">
              <span className="sr-only">Loading safeguards…</span>
              {Array.from({ length: 6 }).map((_, i) => (
                <SkeletonToggleRow key={i} />
              ))}
            </div>
          ) : safeguardsQuery.isError ? (
            <QueryError error={safeguardsQuery.error} onRetry={() => void safeguardsQuery.refetch()} title="Couldn't load safeguards" />
          ) : (
          <ul className="flex flex-col gap-3">
            {Object.entries(safeguards?.flags ?? {}).map(([name, enabled]) => (
              <li key={name} className="flex items-center justify-between text-xs">
                <span className="text-slate-700 dark:text-slate-300">{LABELS[name] ?? name}</span>
                <Toggle checked={enabled} onChange={(v) => toggle(name, v)} label={name} />
              </li>
            ))}
          </ul>
          )}
        </Card>
      </div>

      <Card
        title="Tool call console"
        subtitle="runs a tool through the full middleware pipeline — the toggle above changes the outcome"
        icon="terminal"
      >
        <div className="flex flex-wrap items-center gap-3">
          <Select className="w-40" value={tool} onChange={(e) => setTool(e.target.value)}>
            {["deploy", "rollback", "read_logs", "apply_patch"].map((t) => (
              <option key={t} value={t}>
                {t}
              </option>
            ))}
          </Select>
          <Button size="sm" variant="primary" uppercase icon="play" onClick={runTool} disabled={running}>
            {running ? "RUNNING…" : "RUN TOOL CALL"}
          </Button>
          <span className="text-xs text-slate-500 dark:text-slate-400">
            Human-in-the-loop{" "}
            {safeguardsQuery.isPending ? (
              <Skeleton className="inline-block h-3.5 w-6 align-middle" />
            ) : (
              <span className={safeguards?.flags?.human_in_loop ? "font-medium text-success" : "font-medium text-slate-400 dark:text-slate-500"}>
                {safeguards?.flags?.human_in_loop ? "ON" : "OFF"}
              </span>
            )}
          </span>
        </div>
      </Card>

      <div className="grid grid-cols-2 gap-4">
        <Card title="Pending approvals" icon="shield-check">
          {approvalsQuery.isError ? (
            <QueryError error={approvalsQuery.error} onRetry={() => void approvalsQuery.refetch()} title="Couldn't load approvals" />
          ) : (
            approvals == null && (
              <div className="flex flex-col gap-2" role="status" aria-label="Loading">
                <span className="sr-only">Loading approvals…</span>
                {Array.from({ length: 2 }).map((_, i) => (
                  <div key={i} className="rounded-xl border border-slate-200 p-3 dark:border-slate-800">
                    <div className="flex items-center justify-between">
                      <Skeleton className="h-3.5 w-36" />
                      <Skeleton className="h-3.5 w-24" />
                    </div>
                    <div className="mt-2.5 flex gap-2">
                      <Skeleton className="h-6 w-20 rounded-md" />
                      <Skeleton className="h-6 w-16 rounded-md" />
                    </div>
                  </div>
                ))}
              </div>
            )
          )}
          <ul className={`flex flex-col gap-2 ${approvals == null ? "hidden" : ""}`}>
            {(approvals ?? []).map((a) => (
              <li key={a.id} className="rounded-xl border border-slate-200 bg-slate-50/60 dark:border-slate-800 dark:bg-slate-900/40 p-3 text-xs">
                <div className="flex items-center justify-between">
                  <span className="font-medium text-slate-800 dark:text-slate-200">
                    #{a.id} <span className="font-normal text-slate-500 dark:text-slate-400">{a.agentId} · {a.tool}</span>
                  </span>
                  <span className="truncate font-mono text-slate-400 dark:text-slate-500">{a.payload}</span>
                </div>
                <div className="mt-2 flex gap-2">
                  <Button size="xs" variant="primary" uppercase icon="check" onClick={() => resolve(a.id, "approve")}>
                    APPROVE
                  </Button>
                  <Button size="xs" variant="secondary" uppercase onClick={() => resolve(a.id, "deny")}>
                    DENY
                  </Button>
                </div>
              </li>
            ))}
            {approvals != null && !approvals.length && (
              <li>
                <EmptyState title="None pending" icon="check" />
              </li>
            )}
          </ul>
        </Card>

        <Card title="Audit log" subtitle="latest 20" icon="clock">
          {auditQuery.isError ? (
            <QueryError error={auditQuery.error} onRetry={() => void auditQuery.refetch()} title="Couldn't load the audit log" />
          ) : (
            audit == null && (
              <div className="flex flex-col gap-2.5 py-1" role="status" aria-label="Loading">
                <span className="sr-only">Loading audit log…</span>
                {Array.from({ length: 6 }).map((_, i) => (
                  <div key={i} className="flex items-center justify-between">
                    <Skeleton className="h-3.5 w-48" />
                    <Skeleton className="h-3.5 w-14" />
                  </div>
                ))}
              </div>
            )
          )}
          <ul className={`flex flex-col gap-1 text-xs ${audit == null ? "hidden" : ""}`}>
            {(audit ?? []).map((a) => (
              <li key={a.id} className="flex items-center justify-between border-b border-slate-100 dark:border-slate-800 py-1">
                <span className="truncate text-slate-600 dark:text-slate-300">
                  <span className="font-mono text-slate-400 dark:text-slate-500">{a.action}</span> · {a.agentId} · {a.tool}
                </span>
                <span className="font-mono text-slate-400 dark:text-slate-500">{a.createdAt.slice(11, 19)}</span>
              </li>
            ))}
            {audit != null && !audit.length && (
              <li>
                <EmptyState title="No audit entries yet" icon="clock" />
              </li>
            )}
          </ul>
        </Card>
      </div>
    </div>
  );
}

function Row({ k, v }: { k: string; v: string }) {
  return (
    <div className="flex items-start justify-between gap-3">
      <span className="uppercase tracking-[0.12em] text-slate-400 dark:text-slate-500">{k}</span>
      <span className="truncate text-right text-slate-700 dark:text-slate-300">{v}</span>
    </div>
  );
}
