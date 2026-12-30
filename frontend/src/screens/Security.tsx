import { useMemo, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { Button } from "../components/Button";
import { Card } from "../components/Card";
import { EmptyState } from "../components/EmptyState";
import { QueryError } from "../components/ErrorState";
import { KpiTile } from "../components/KpiTile";
import { Modal } from "../components/Modal";
import { PageHeader } from "../components/PageHeader";
import { Pill } from "../components/Pill";
import { Skeleton, SkeletonKpiTile, SkeletonTable, SkeletonToggleRow } from "../components/Skeleton";
import { Toggle } from "../components/Toggle";
import { useToast } from "../components/Toast";
import { apiPost, apiPut, errorMessage, sseUrl } from "../api/client";
import {
  useApprovals,
  useAudit,
  useSafeguards,
  useScanRuns,
  useSecurityCounts,
  useSecurityFindings,
} from "../api/queries";
import { formatNumber, relativeTime } from "../lib/format";
import { useSSE } from "../lib/sse";
import { useActiveRepo, useActiveRepoPending } from "../lib/useActiveRepo";
import type { AuditEntry, SecurityScanResult, ThreatEvent } from "../api/types";

type SeverityFilter = "all" | "critical" | "warning" | "info";

interface SafeguardItem {
  id: string;
  flag?: string;
  name: string;
  description: string;
}

const SAFEGUARD_ITEMS: SafeguardItem[] = [
  {
    id: "input_validation",
    flag: "input_validation",
    name: "Input Validation",
    description: "Scans prompts and untrusted repository content for prompt-injection attacks.",
  },
  {
    id: "output_filter",
    flag: "output_filter",
    name: "Output Filtering",
    description: "Redacts sensitive values and unsafe code patterns from model responses and tool outputs.",
  },
  {
    id: "secret_detection",
    name: "Secret Detection",
    description: "Detects API keys, tokens, and credentials via Input Validation, Output Filtering, and repo scans.",
  },
  {
    id: "sandbox_execution",
    flag: "sandbox_execution",
    name: "Sandboxed Execution",
    description: "Runs generated tests and supported tools inside an isolated sandbox environment.",
  },
  {
    id: "tool_allowlist",
    flag: "tool_allowlist",
    name: "Tool Allowlist",
    description: "Restricts each specialized agent to its least-privilege set of approved tools.",
  },
  {
    id: "human_in_loop",
    flag: "human_in_loop",
    name: "Human Approval",
    description: "Requires manual approval before destructive operations such as production deployments.",
  },
  {
    id: "audit_logging",
    flag: "audit_logging",
    name: "Audit Logging",
    description: "Records security events, safeguard updates, tool executions, and approval decisions.",
  },
];

const SEVERITY_FILTERS: Array<{ id: SeverityFilter; label: string }> = [
  { id: "all", label: "All" },
  { id: "critical", label: "Critical" },
  { id: "warning", label: "Warning" },
  { id: "info", label: "Info" },
];

function formatTimestamp(iso?: string): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "—";
  return d.toLocaleString(undefined, {
    month: "short",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });
}

function humanize(value: string): string {
  if (!value) return "—";
  return value.replace(/[_-]+/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
}

/** Split `adapter/rule: description` persisted by the security scanner into tag + text. */
function splitFindingMessage(message: string): { rule: string | null; description: string } {
  const idx = message.indexOf(": ");
  if (idx > 0 && idx < 64 && !message.slice(0, idx).includes(" ")) {
    return { rule: message.slice(0, idx), description: message.slice(idx + 2) };
  }
  return { rule: null, description: message };
}

function formatPayload(raw: string): Array<[string, string]> {
  if (!raw) return [];
  try {
    const parsed = JSON.parse(raw) as unknown;
    if (parsed && typeof parsed === "object" && !Array.isArray(parsed)) {
      return Object.entries(parsed as Record<string, unknown>).map(([k, v]) => [
        k,
        typeof v === "string" ? v : JSON.stringify(v),
      ]);
    }
    return [["payload", typeof parsed === "string" ? parsed : JSON.stringify(parsed)]];
  } catch {
    return [["payload", raw]];
  }
}

function auditResult(entry: AuditEntry): { label: string; tone: string } {
  const action = entry.action.toLowerCase();
  if (action.includes("blocked") || action.includes("denied")) {
    return { label: action.includes("denied") ? "rejected" : "blocked", tone: "danger" };
  }
  if (action.includes("error") || action.includes("fail")) {
    return { label: "failed", tone: "danger" };
  }
  if (action.includes("redacted") || action.includes("secret_detected")) {
    return { label: "redacted", tone: "warning" };
  }
  if (action === "safeguard_toggle") {
    try {
      const parsed = JSON.parse(entry.detail) as { enabled?: boolean };
      if (typeof parsed.enabled === "boolean") {
        return parsed.enabled
          ? { label: "enabled", tone: "success" }
          : { label: "disabled", tone: "info" };
      }
    } catch {
      /* fallback below */
    }
  }
  if (action === "security_scan") {
    try {
      const parsed = JSON.parse(entry.detail) as { findings?: number };
      if (typeof parsed.findings === "number") {
        return parsed.findings > 0
          ? { label: `${parsed.findings} findings`, tone: "warning" }
          : { label: "clean", tone: "success" };
      }
    } catch {
      /* fallback below */
    }
  }
  if (action.includes("approved") || action.includes("success") || action === "chat") {
    return { label: action.includes("approved") ? "approved" : "ok", tone: "success" };
  }
  if (action.includes("approval_created")) {
    return { label: "pending", tone: "warning" };
  }
  return { label: "recorded", tone: "info" };
}

function DetailRow({ label, value, mono = false }: { label: string; value: string; mono?: boolean }) {
  return (
    <div className="grid grid-cols-[120px_minmax(0,1fr)] gap-3 border-t border-line py-2.5 text-xs first:border-t-0 first:pt-0">
      <span className="text-[11px] font-medium uppercase tracking-[0.06em] text-slate-500">
        {label}
      </span>
      <span className={`break-words text-slate-200 ${mono ? "font-mono text-[11px]" : ""}`}>
        {value || "—"}
      </span>
    </div>
  );
}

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
  const auditQuery = useAudit(30);
  const audit = auditQuery.data;
  const findingsQuery = useSecurityFindings(repoName);
  const findings = findingsQuery.data;
  const latestScanQuery = useScanRuns("security", repoName || undefined, 1);
  const latestScan = latestScanQuery.data?.[0] ?? null;

  const { events } = useSSE(sseUrl("/api/security/threats"));
  const [severityFilter, setSeverityFilter] = useState<SeverityFilter>("all");
  const [selectedThreat, setSelectedThreat] = useState<ThreatEvent | null>(null);
  const [scanning, setScanning] = useState(false);
  const [resolvingId, setResolvingId] = useState<number | null>(null);
  const [togglingFlag, setTogglingFlag] = useState<string | null>(null);

  const allThreats = useMemo(
    () =>
      (events as ThreatEvent[])
        .filter((t) => t && typeof t.id === "number" && (t.detector || t.category))
        .slice()
        .reverse(),
    [events],
  );

  const filteredThreats = useMemo(
    () =>
      severityFilter === "all"
        ? allThreats
        : allThreats.filter((t) => t.severity.toLowerCase() === severityFilter),
    [allThreats, severityFilter],
  );

  const flags = safeguards?.flags ?? {};
  const secretDetectionActive = Boolean(flags.output_filter || flags.input_validation);

  async function toggleSafeguard(flag: string, label: string, enabled: boolean) {
    if (togglingFlag === flag) return;
    setTogglingFlag(flag);
    try {
      await apiPut(`/api/security/safeguards/${flag}`, { enabled });
      await Promise.all([
        qc.invalidateQueries({ queryKey: ["safeguards"] }),
        qc.invalidateQueries({ queryKey: ["audit"] }),
        qc.invalidateQueries({ queryKey: ["dashboard"] }),
      ]);
      toast(`${label} ${enabled ? "enabled" : "disabled"}`, "success");
    } catch (err) {
      toast(errorMessage(err), "error");
    } finally {
      setTogglingFlag(null);
    }
  }

  async function resolveApproval(id: number, action: "approve" | "deny") {
    setResolvingId(id);
    try {
      await apiPost(`/api/security/approvals/${id}/${action}`);
      await Promise.all([
        qc.invalidateQueries({ queryKey: ["approvals", "pending"] }),
        qc.invalidateQueries({ queryKey: ["security-counts"] }),
        qc.invalidateQueries({ queryKey: ["audit"] }),
        qc.invalidateQueries({ queryKey: ["environments"] }),
        qc.invalidateQueries({ queryKey: ["deploy-history"] }),
        qc.invalidateQueries({ queryKey: ["dashboard"] }),
        qc.invalidateQueries({ queryKey: ["metrics"] }),
      ]);
      toast(`Approval #${id} ${action === "approve" ? "approved" : "rejected"}`, "success");
    } catch (err) {
      toast(errorMessage(err), "error");
    } finally {
      setResolvingId(null);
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
      await Promise.all([
        qc.invalidateQueries({ queryKey: ["security-findings", repoName] }),
        qc.invalidateQueries({ queryKey: ["scan-runs", "security", repoName, 1] }),
        qc.invalidateQueries({ queryKey: ["audit"] }),
        qc.invalidateQueries({ queryKey: ["security-counts"] }),
        qc.invalidateQueries({ queryKey: ["dashboard"] }),
        qc.invalidateQueries({ queryKey: ["metrics"] }),
      ]);
      toast(
        `Scanned ${res.filesScanned} files · ${res.findings} ${res.findings === 1 ? "finding" : "findings"}`,
        "success",
      );
    } catch (err) {
      toast(errorMessage(err), "error");
    } finally {
      setScanning(false);
    }
  }

  const overviewPending = countsQuery.isPending;
  const pendingApprovalCount = counts?.pendingApprovals ?? approvals?.length ?? 0;

  return (
    <div className="flex flex-col gap-6 lg:gap-8">
      <PageHeader
        title="Security"
        description="Scan results, safeguards and live threat monitoring. One primary workspace for findings, policies and threats, with the approval queue and audit log alongside in the side rail."
      />

      {/* 1. Security Overview */}
      <section aria-label="Security overview">
        {countsQuery.isError ? (
          <Card title="Security overview" icon="shield">
            <QueryError
              error={countsQuery.error}
              onRetry={() => void countsQuery.refetch()}
              title="Couldn't load security overview"
            />
          </Card>
        ) : (
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {overviewPending ? (
              Array.from({ length: 4 }).map((_, i) => <SkeletonKpiTile key={i} />)
            ) : (
              <>
                <KpiTile
                  label="Threats Detected"
                  value={counts ? formatNumber(counts.threatsDetected) : "—"}
                  hint="total events"
                  icon="shield"
                  accent="lav"
                />
                <KpiTile
                  label="Blocked Requests"
                  value={counts ? formatNumber(counts.blockedRequests) : "—"}
                  hint="prompts & tools"
                  icon="alert-octagon"
                  accent="danger"
                />
                <KpiTile
                  label="Secrets Detected"
                  value={counts ? formatNumber(counts.secretsDetected) : "—"}
                  hint="redacted"
                  icon="lock"
                  accent="warn"
                />
                <KpiTile
                  label="Pending Approvals"
                  value={formatNumber(pendingApprovalCount)}
                  hint={pendingApprovalCount > 0 ? "action required" : "all clear"}
                  icon="clock"
                  accent="mint"
                />
              </>
            )}
          </div>
        )}
      </section>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <div className="flex min-w-0 flex-col gap-6 lg:col-span-8">
          {/* 2. Repository Security Scan */}
          <Card
            title="Repository Security Scan"
            subtitle={
              repoName
                ? `${repoName}${repo?.defaultBranch ? ` · ${repo.defaultBranch}` : ""} · vulnerability, secret & supply-chain checks`
                : "No active repository selected"
            }
            icon="shield-check"
            actions={
              <div className="flex items-center gap-2.5">
                {latestScan && (
                  <span className="hidden text-xs text-slate-400 md:inline">
                    Last scan: {formatNumber(latestScan.filesScanned)} files · {formatNumber(latestScan.findings)}{" "}
                    {latestScan.findings === 1 ? "finding" : "findings"} · {relativeTime(latestScan.createdAt)}
                  </span>
                )}
                <Button
                  size="sm"
                  variant="primary"
                  icon="shield"
                  loading={scanning}
                  onClick={() => void scanRepo()}
                  disabled={scanning || !repoName}
                >
                  {scanning ? "Scanning…" : "Scan Repository"}
                </Button>
              </div>
            }
          >
            {!repoName ? (
              repoPending ? (
                <SkeletonTable rows={4} colWidths="110px 1.2fr 80px 2fr" />
              ) : (
                <EmptyState
                  title="No repository connected"
                  hint="Connect a GitHub repository in Settings and import it to run vulnerability, secret, and supply-chain scans."
                  icon="git-branch"
                />
              )
            ) : findingsQuery.isError ? (
              <QueryError
                error={findingsQuery.error}
                onRetry={() => void findingsQuery.refetch()}
                title="Couldn't load security findings"
              />
            ) : findingsQuery.isPending ? (
              <SkeletonTable rows={4} colWidths="110px 1.2fr 80px 2fr" />
            ) : (
              <div className="overflow-x-auto rounded-xl border border-line">
                <table className="w-full text-left text-xs">
                  <thead className="bg-raised/60">
                    <tr className="text-[10px] uppercase tracking-[0.14em] text-slate-400">
                      <th className="w-[116px] px-3 py-2.5">Severity</th>
                      <th className="px-3 py-2.5">File Path</th>
                      <th className="w-[80px] px-3 py-2.5 text-right">Line</th>
                      <th className="px-3 py-2.5">Description</th>
                    </tr>
                  </thead>
                  <tbody>
                    {(findings ?? []).map((f) => {
                      const { rule, description } = splitFindingMessage(f.message);
                      return (
                        <tr key={f.id} className="border-t border-line">
                          <td className="px-3 py-2.5">
                            <Pill label={f.severity} tone={f.severity} />
                          </td>
                          <td className="px-3 py-2.5 font-mono text-slate-300">{f.path}</td>
                          <td className="px-3 py-2.5 text-right font-mono tabular-nums text-slate-400">
                            {f.line > 0 ? f.line : "—"}
                          </td>
                          <td className="px-3 py-2.5 text-slate-300">
                            {rule && (
                              <span className="mr-2 rounded bg-raised px-1.5 py-0.5 font-mono text-[10px] text-slate-400">
                                {rule}
                              </span>
                            )}
                            {description}
                          </td>
                        </tr>
                      );
                    })}
                    {!(findings ?? []).length && (
                      <tr>
                        <td colSpan={4} className="px-3 py-6">
                          <EmptyState
                            title="No findings detected"
                            hint={
                              latestScan
                                ? `No issues were reported in the last scan (${formatNumber(latestScan.filesScanned)} files checked).`
                                : "Run a repository scan to inspect real files for vulnerabilities, exposed secrets, and supply-chain risks."
                            }
                            icon="shield-check"
                          />
                        </td>
                      </tr>
                    )}
                  </tbody>
                </table>
              </div>
            )}
          </Card>

          {/* 3. Security Safeguards */}
          <Card
            title="Security Safeguards"
            subtitle={
              safeguards
                ? `${safeguards.active} / ${safeguards.total} enforceable policies active`
                : "Runtime enforcement policies"
            }
            icon="lock"
            padded={false}
          >
            {safeguardsQuery.isPending ? (
              <div className="divide-y divide-line px-5 py-2" role="status" aria-label="Loading">
                <span className="sr-only">Loading safeguards…</span>
                {Array.from({ length: 7 }).map((_, i) => (
                  <SkeletonToggleRow key={i} />
                ))}
              </div>
            ) : safeguardsQuery.isError ? (
              <div className="p-5">
                <QueryError
                  error={safeguardsQuery.error}
                  onRetry={() => void safeguardsQuery.refetch()}
                  title="Couldn't load safeguards"
                />
              </div>
            ) : (
              <ul className="divide-y divide-line px-5">
                {SAFEGUARD_ITEMS.map((item) => {
                  const isManaged = Boolean(item.flag);
                  const enabled = item.flag ? Boolean(flags[item.flag]) : secretDetectionActive;
                  const statusLabel = item.flag
                    ? enabled
                      ? "Enabled"
                      : "Disabled"
                    : enabled
                      ? "Active"
                      : "Scan only";
                  const statusTone = enabled ? "success" : item.flag ? "info" : "warning";

                  return (
                    <li
                      key={item.id}
                      className="flex flex-wrap items-center justify-between gap-4 py-3 sm:flex-nowrap"
                    >
                      <div className="min-w-0 flex-1">
                        <div className="text-sm font-medium text-slate-200">{item.name}</div>
                        <p className="mt-0.5 text-xs text-slate-400">{item.description}</p>
                      </div>
                      <div className="flex shrink-0 items-center gap-3">
                        <Pill label={statusLabel} tone={statusTone} />
                        {isManaged && item.flag ? (
                          <Toggle
                            checked={enabled}
                            disabled={togglingFlag === item.flag}
                            onChange={(value) => void toggleSafeguard(item.flag!, item.name, value)}
                            label={item.name}
                          />
                        ) : (
                          <span
                            className="w-9 text-center text-[10px] font-medium uppercase tracking-[0.06em] text-slate-500"
                            title="Derived from Output Filtering, Input Validation, and repository security scans"
                          >
                            auto
                          </span>
                        )}
                      </div>
                    </li>
                  );
                })}
              </ul>
            )}
          </Card>

          {/* 4. Threat Monitoring */}
          <Card
            title="Threat Monitoring"
            subtitle="Live stream of detected security events"
            icon="alert-triangle"
            padded={false}
            actions={
              <span className="flex items-center gap-1.5 text-[10px] font-medium uppercase tracking-[0.12em] text-slate-400">
                <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-success" />
                Live · {filteredThreats.length}
              </span>
            }
          >
            <div className="flex flex-wrap items-center gap-1.5 border-b border-line px-5 py-2.5">
              {SEVERITY_FILTERS.map((item) => {
                const active = severityFilter === item.id;
                return (
                  <button
                    key={item.id}
                    type="button"
                    aria-pressed={active}
                    onClick={() => setSeverityFilter(item.id)}
                    className={`rounded-full px-3 py-1 text-[11px] font-medium transition-colors ${
                      active
                        ? "bg-alav text-ink"
                        : "bg-raised text-slate-400 hover:bg-hover hover:text-slate-200"
                    }`}
                  >
                    {item.label}
                  </button>
                );
              })}
            </div>

            <div className="max-h-[380px] overflow-auto">
              <table className="w-full text-left text-xs">
                <thead className="sticky top-0 bg-raised/95 backdrop-blur-sm">
                  <tr className="text-[10px] uppercase tracking-[0.14em] text-slate-400">
                    <th className="w-[156px] px-5 py-2.5">Timestamp</th>
                    <th className="px-3 py-2.5">Threat Type</th>
                    <th className="w-[140px] px-3 py-2.5">Source / Agent</th>
                    <th className="w-[110px] px-3 py-2.5">Severity</th>
                    <th className="w-[160px] px-5 py-2.5 text-right">Action Taken</th>
                  </tr>
                </thead>
                <tbody>
                  {filteredThreats.map((t) => (
                    <tr
                      key={t.id}
                      onClick={() => setSelectedThreat(t)}
                      onKeyDown={(e) => {
                        if (e.key === "Enter" || e.key === " ") {
                          e.preventDefault();
                          setSelectedThreat(t);
                        }
                      }}
                      tabIndex={0}
                      role="button"
                      className="cursor-pointer border-t border-line transition-colors hover:bg-white/[0.03] focus:outline-none focus-visible:bg-white/[0.04]"
                    >
                      <td className="px-5 py-2.5 font-mono text-[11px] text-slate-400">
                        {t.createdAt ? formatTimestamp(t.createdAt) : "—"}
                      </td>
                      <td className="px-3 py-2.5">
                        <div className="font-medium text-slate-200">{humanize(t.category)}</div>
                        <div className="max-w-md truncate text-[11px] text-slate-500">
                          {t.detector ? `${t.detector} · ` : ""}
                          {t.detail}
                        </div>
                      </td>
                      <td className="px-3 py-2.5 font-mono text-[11px] text-slate-300">
                        {t.agentId || "system"}
                      </td>
                      <td className="px-3 py-2.5">
                        <Pill label={t.severity} tone={t.severity} />
                      </td>
                      <td className="px-5 py-2.5 text-right text-slate-300">
                        {humanize(t.action || t.category)}
                      </td>
                    </tr>
                  ))}
                  {!filteredThreats.length && (
                    <tr>
                      <td colSpan={5} className="px-5 py-8">
                        <EmptyState
                          title={
                            severityFilter === "all"
                              ? "No security events recorded"
                              : `No ${severityFilter} security events`
                          }
                          hint={
                            severityFilter === "all"
                              ? "Blocked prompts, redacted secrets, and tool violations appear here in real time."
                              : "Switch back to All to view events of every severity."
                          }
                          icon="shield-check"
                        />
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </Card>
        </div>

        {/* 5. Human Approval & Audit Log */}
        <div className="flex min-w-0 flex-col gap-6 lg:col-span-4">
        <Card
          title="Pending Approvals"
          subtitle={approvals ? `${approvals.length} awaiting decision` : "Human-in-the-loop queue"}
          icon="shield-check"
          className="flex flex-col"
          bodyClassName="flex flex-1 flex-col p-5"
          padded={false}
        >
          {approvalsQuery.isError ? (
            <QueryError
              error={approvalsQuery.error}
              onRetry={() => void approvalsQuery.refetch()}
              title="Couldn't load pending approvals"
            />
          ) : approvals == null ? (
            <div className="flex flex-col gap-3" role="status" aria-label="Loading">
              <span className="sr-only">Loading approvals…</span>
              {Array.from({ length: 2 }).map((_, i) => (
                <div key={i} className="rounded-xl border border-line bg-raised/40 p-3.5">
                  <Skeleton className="h-4 w-44" />
                  <Skeleton className="mt-2 h-3 w-3/4" />
                  <div className="mt-3 flex gap-2">
                    <Skeleton className="h-7 w-20 rounded-md" />
                    <Skeleton className="h-7 w-16 rounded-md" />
                  </div>
                </div>
              ))}
            </div>
          ) : !approvals.length ? (
            <div className="my-auto">
              <EmptyState
                title="No pending approvals"
                hint="High-risk operations requiring human review will appear here."
                icon="check"
              />
            </div>
          ) : (
            <ul className="flex flex-col gap-3">
              {approvals.map((a) => {
                const details = formatPayload(a.payload);
                const busy = resolvingId === a.id;
                return (
                  <li
                    key={a.id}
                    className="rounded-xl border border-line bg-raised/40 p-3.5 text-xs"
                  >
                    <div className="flex items-start justify-between gap-2">
                      <div className="min-w-0">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="font-semibold text-slate-100">{a.agentId}</span>
                          <span className="rounded bg-surface px-1.5 py-0.5 font-mono text-[10px] text-slate-300">
                            {a.tool}
                          </span>
                        </div>
                        <div className="mt-0.5 text-[11px] text-slate-500">
                          Requested {relativeTime(a.createdAt)} · #{a.id}
                        </div>
                      </div>
                      <Pill label="pending" tone="warning" />
                    </div>

                    {details.length > 0 && (
                      <dl className="mt-3 grid grid-cols-1 gap-1 rounded-lg border border-line bg-surface/60 px-3 py-2 text-[11px]">
                        {details.map(([k, v]) => (
                          <div key={k} className="flex items-start justify-between gap-3">
                            <dt className="shrink-0 text-slate-500">{k}</dt>
                            <dd className="break-all text-right font-mono text-slate-300">{v}</dd>
                          </div>
                        ))}
                      </dl>
                    )}

                    <div className="mt-3 flex items-center gap-2">
                      <Button
                        size="xs"
                        variant="primary"
                        icon="check"
                        loading={busy}
                        disabled={busy}
                        onClick={() => void resolveApproval(a.id, "approve")}
                      >
                        Approve
                      </Button>
                      <Button
                        size="xs"
                        variant="secondary"
                        disabled={busy}
                        onClick={() => void resolveApproval(a.id, "deny")}
                      >
                        Reject
                      </Button>
                    </div>
                  </li>
                );
              })}
            </ul>
          )}
        </Card>

        <Card
          title="Audit Log"
          subtitle="Latest 30 recorded actions"
          icon="clock"
          className="flex flex-col"
          bodyClassName="flex flex-1 flex-col"
          padded={false}
        >
          {auditQuery.isError ? (
            <div className="p-5">
              <QueryError
                error={auditQuery.error}
                onRetry={() => void auditQuery.refetch()}
                title="Couldn't load audit log"
              />
            </div>
          ) : audit == null ? (
            <div className="p-5">
              <SkeletonTable rows={5} colWidths="110px 90px 1fr 90px" />
            </div>
          ) : !audit.length ? (
            <div className="my-auto p-5">
              <EmptyState
                title="No audit entries yet"
                hint="Security actions, safeguard updates, and approval decisions are logged here."
                icon="clock"
              />
            </div>
          ) : (
            <div className="max-h-[420px] flex-1 overflow-auto">
              <table className="w-full text-left text-xs">
                <thead className="sticky top-0 bg-raised/95 backdrop-blur-sm">
                  <tr className="text-[10px] uppercase tracking-[0.14em] text-slate-400">
                    <th className="w-[100px] px-4 py-2.5">Timestamp</th>
                    <th className="w-[104px] px-3 py-2.5">Agent</th>
                    <th className="px-3 py-2.5">Action</th>
                    <th className="w-[108px] px-4 py-2.5 text-right">Result</th>
                  </tr>
                </thead>
                <tbody>
                  {audit.map((entry) => {
                    const result = auditResult(entry);
                    return (
                      <tr key={entry.id} className="border-t border-line">
                        <td className="px-4 py-2.5 font-mono text-[11px] text-slate-500">
                          {entry.createdAt ? entry.createdAt.slice(11, 19) : "—"}
                        </td>
                        <td className="px-3 py-2.5 font-mono text-[11px] text-slate-300">
                          {entry.agentId || "system"}
                        </td>
                        <td className="px-3 py-2.5">
                          <div className="text-slate-200">{humanize(entry.action)}</div>
                          {entry.tool && (
                            <div className="truncate font-mono text-[10px] text-slate-500">
                              {entry.tool}
                            </div>
                          )}
                        </td>
                        <td className="px-4 py-2.5 text-right">
                          <Pill label={result.label} tone={result.tone} />
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </Card>
        </div>
      </div>

      {/* Threat event detail modal */}
      <Modal
        open={selectedThreat != null}
        title={selectedThreat ? `Threat Event #${selectedThreat.id}` : "Threat Event"}
        onClose={() => setSelectedThreat(null)}
        wide
      >
        {selectedThreat && (
          <div>
            <div className="mb-3 flex flex-wrap items-center gap-2">
              <Pill label={selectedThreat.severity} tone={selectedThreat.severity} />
              <span className="rounded bg-raised px-2 py-0.5 text-xs font-medium text-slate-200">
                {humanize(selectedThreat.category)}
              </span>
              {selectedThreat.createdAt && (
                <span className="ml-auto font-mono text-[11px] text-slate-500">
                  {formatTimestamp(selectedThreat.createdAt)}
                </span>
              )}
            </div>
            <div className="rounded-xl border border-line bg-raised/50 px-4 py-3">
              <DetailRow label="Detector" value={selectedThreat.detector} mono />
              <DetailRow label="Source / Agent" value={selectedThreat.agentId || "system"} mono />
              <DetailRow label="Action Taken" value={humanize(selectedThreat.action || selectedThreat.category)} />
              <DetailRow label="Details" value={selectedThreat.detail} />
              <DetailRow label="Raw Input" value={selectedThreat.rawInput} mono />
            </div>
          </div>
        )}
      </Modal>
    </div>
  );
}
