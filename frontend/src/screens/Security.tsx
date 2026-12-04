import { useEffect, useRef, useState } from "react";
import type { KeyboardEvent as ReactKeyboardEvent } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { Card } from "../components/Card";
import { EmptyState } from "../components/EmptyState";
import { KpiTile } from "../components/KpiTile";
import { Pill } from "../components/Pill";
import { SkeletonRows } from "../components/Skeleton";
import { Toggle } from "../components/Toggle";
import { useToast } from "../components/Toast";
import { ApiError, apiPost, apiPut, sseUrl } from "../api/client";
import { useApprovals, useAudit, useSafeguards, useSecurityCounts } from "../api/queries";
import { useSSE } from "../lib/sse";
import type { ThreatEvent } from "../api/types";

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

export default function Security() {
  const qc = useQueryClient();
  const toast = useToast();
  const { data: counts } = useSecurityCounts();
  const { data: safeguards } = useSafeguards();
  const { data: approvals } = useApprovals("pending");
  const { data: audit } = useAudit(20);
  const { events } = useSSE(sseUrl("/api/security/threats"));
  const [filter, setFilter] = useState<string | null>(null);
  const [openThreat, setOpenThreat] = useState<number | null>(null);
  const [tool, setTool] = useState("deploy");
  const [running, setRunning] = useState(false);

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
    await apiPut(`/api/security/safeguards/${name}`, { enabled });
    await qc.invalidateQueries({ queryKey: ["safeguards"] });
    toast(`${LABELS[name]} ${enabled ? "enabled" : "disabled"}`);
  }
  async function resolve(id: number, action: "approve" | "deny") {
    await apiPost(`/api/security/approvals/${id}/${action}`);
    await qc.invalidateQueries({ queryKey: ["approvals", "pending"] });
    await qc.invalidateQueries({ queryKey: ["environments"] });
    toast(`Approval #${id} ${action}d`, "success");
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
        toast(`"${tool}" blocked`, "error");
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
        {(
          [
            ["blockedPrompts", "Blocked prompts"],
            ["secretsFiltered", "Secrets filtered"],
            ["toolViolations", "Tool violations"],
            ["unsafeOutputs", "Unsafe outputs"],
          ] as const
        ).map(([key, label]) => {
          const category = KPI_CATEGORY[key];
          const active = filter === category;
          return (
            <button
              key={key}
              onClick={() => setFilter(active ? null : category)}
              className={`rounded-xl text-left transition-shadow ${active ? "ring-2 ring-neutral-900" : ""}`}
            >
              <KpiTile
                label={label}
                value={(counts?.[key] as number | undefined) ?? 0}
                hint={active ? "filtering · click to clear" : "click to filter"}
              />
            </button>
          );
        })}
      </div>

      <div className="grid grid-cols-3 gap-4">
        <Card
          title="Threat feed"
          subtitle={filter ? `${filter} · ${threats.length} shown` : "live"}
          className="col-span-2"
          actions={
            filter ? (
              <button className="text-xs text-neutral-500" onClick={() => setFilter(null)}>
                clear filter
              </button>
            ) : (
              <span className="text-[10px] uppercase tracking-[0.12em] text-neutral-400">↑↓ · ⏎</span>
            )
          }
        >
          <div
            className="max-h-[320px] overflow-auto rounded-lg outline-none focus:ring-1 focus:ring-neutral-300"
            tabIndex={0}
            onKeyDown={onThreatKeyDown}
          >
            <ul className="divide-y divide-neutral-100">
              {visibleThreats.map((t, i) => (
                <li key={t.id} className="py-2 text-xs">
                  <button
                    ref={(el) => registerThreatRef(t.id, el)}
                    className={`flex w-full items-center justify-between gap-2 rounded-md px-1 text-left ${
                      i === threatCursor ? "ring-2 ring-neutral-400" : ""
                    }`}
                    onClick={() => setOpenThreat(openThreat === t.id ? null : t.id)}
                  >
                    <span className="truncate">
                      <span className="text-neutral-400">{t.detector}</span> · {t.detail}
                    </span>
                    <Pill label={t.severity} tone={t.severity} />
                  </button>
                  {openThreat === t.id && (
                    <div className="mt-2 flex flex-col gap-1 rounded-lg border border-neutral-200 bg-neutral-50 p-3">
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
                <li className="py-6 text-center text-xs text-neutral-400">
                  {filter ? "No events in this category" : "Waiting for events…"}
                </li>
              )}
            </ul>
          </div>
        </Card>

        <Card title="Safeguards" subtitle={`${safeguards?.active ?? 0} / ${safeguards?.total ?? 6} active`}>
          <ul className="flex flex-col gap-3">
            {Object.entries(safeguards?.flags ?? {}).map(([name, enabled]) => (
              <li key={name} className="flex items-center justify-between text-xs">
                <span>{LABELS[name] ?? name}</span>
                <Toggle checked={enabled} onChange={(v) => toggle(name, v)} label={name} />
              </li>
            ))}
          </ul>
        </Card>
      </div>

      <Card
        title="Tool call console"
        subtitle="runs a tool through the full middleware pipeline — the toggle above changes the outcome"
      >
        <div className="flex items-center gap-3">
          <select
            value={tool}
            onChange={(e) => setTool(e.target.value)}
            className="rounded-lg border border-neutral-200 px-3 py-1.5 text-xs"
          >
            {["deploy", "rollback", "read_logs", "apply_patch"].map((t) => (
              <option key={t} value={t}>
                {t}
              </option>
            ))}
          </select>
          <button
            className="rounded-lg bg-neutral-900 px-3 py-1.5 text-xs text-white disabled:opacity-50"
            onClick={runTool}
            disabled={running}
          >
            {running ? "RUNNING…" : "RUN TOOL CALL"}
          </button>
          <span className="text-xs text-neutral-500">
            Human-in-the-loop {safeguards?.flags?.human_in_loop ? "ON" : "OFF"}
          </span>
        </div>
      </Card>

      <div className="grid grid-cols-2 gap-4">
        <Card title="Pending approvals">
          {approvals == null && <SkeletonRows rows={3} />}
          <ul className={`flex flex-col gap-2 ${approvals == null ? "hidden" : ""}`}>
            {(approvals ?? []).map((a) => (
              <li key={a.id} className="rounded-lg border border-neutral-200 p-3 text-xs">
                <div className="flex items-center justify-between">
                  <span>
                    #{a.id} {a.agentId} · {a.tool}
                  </span>
                  <span className="truncate text-neutral-400">{a.payload}</span>
                </div>
                <div className="mt-2 flex gap-2">
                  <button
                    className="rounded-lg bg-neutral-900 px-2 py-1 text-white"
                    onClick={() => resolve(a.id, "approve")}
                  >
                    APPROVE
                  </button>
                  <button className="rounded-lg border border-neutral-200 px-2 py-1" onClick={() => resolve(a.id, "deny")}>
                    DENY
                  </button>
                </div>
              </li>
            ))}
            {approvals != null && !approvals.length && (
              <li>
                <EmptyState title="None pending" />
              </li>
            )}
          </ul>
        </Card>

        <Card title="Audit log" subtitle="latest 20">
          {audit == null && <SkeletonRows rows={6} className="h-6" />}
          <ul className={`flex flex-col gap-1 text-xs ${audit == null ? "hidden" : ""}`}>
            {(audit ?? []).map((a) => (
              <li key={a.id} className="flex items-center justify-between border-b border-neutral-50 py-1">
                <span className="truncate">
                  <span className="text-neutral-400">{a.action}</span> · {a.agentId} · {a.tool}
                </span>
                <span className="text-neutral-400">{a.createdAt.slice(11, 19)}</span>
              </li>
            ))}
          </ul>
        </Card>
      </div>
    </div>
  );
}

function Row({ k, v }: { k: string; v: string }) {
  return (
    <div className="flex items-start justify-between gap-3">
      <span className="uppercase tracking-[0.12em] text-neutral-400">{k}</span>
      <span className="truncate text-right text-neutral-700">{v}</span>
    </div>
  );
}
