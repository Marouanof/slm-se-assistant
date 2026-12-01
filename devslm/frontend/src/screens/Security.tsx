import { useQueryClient } from "@tanstack/react-query";
import { Card } from "../components/Card";
import { KpiTile } from "../components/KpiTile";
import { Pill } from "../components/Pill";
import { Toggle } from "../components/Toggle";
import { useToast } from "../components/Toast";
import { apiPost, apiPut, sseUrl } from "../api/client";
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

export default function Security() {
  const qc = useQueryClient();
  const toast = useToast();
  const { data: counts } = useSecurityCounts();
  const { data: safeguards } = useSafeguards();
  const { data: approvals } = useApprovals("pending");
  const { data: audit } = useAudit(20);
  const { events } = useSSE(sseUrl("/api/security/threats"));
  const threats = (events as ThreatEvent[]).filter((t) => t?.detector);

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

  return (
    <div className="flex flex-col gap-5">
      <div className="grid grid-cols-4 gap-4">
        <KpiTile label="Blocked prompts" value={counts?.blockedPrompts ?? 0} />
        <KpiTile label="Secrets filtered" value={counts?.secretsFiltered ?? 0} />
        <KpiTile label="Tool violations" value={counts?.toolViolations ?? 0} />
        <KpiTile label="Unsafe outputs" value={counts?.unsafeOutputs ?? 0} />
      </div>

      <div className="grid grid-cols-3 gap-4">
        <Card title="Threat feed" subtitle="live" className="col-span-2">
          <ul className="divide-y divide-neutral-100">
            {threats.slice(0, 12).map((t) => (
              <li key={t.id} className="flex items-center justify-between py-2 text-xs">
                <span className="truncate">
                  <span className="text-neutral-400">{t.detector}</span> · {t.detail}
                </span>
                <Pill label={t.severity} tone={t.severity} />
              </li>
            ))}
            {!threats.length && <li className="py-6 text-center text-xs text-neutral-400">Waiting for events…</li>}
          </ul>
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

      <div className="grid grid-cols-2 gap-4">
        <Card title="Pending approvals">
          <ul className="flex flex-col gap-2">
            {(approvals ?? []).map((a) => (
              <li key={a.id} className="rounded-lg border border-neutral-200 p-3 text-xs">
                <div className="flex items-center justify-between">
                  <span>
                    #{a.id} {a.agentId} · {a.tool}
                  </span>
                  <span className="text-neutral-400">{a.payload}</span>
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
            {!approvals?.length && <li className="py-6 text-center text-xs text-neutral-400">None pending</li>}
          </ul>
        </Card>

        <Card title="Audit log" subtitle="latest 20">
          <ul className="flex flex-col gap-1 text-xs">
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
