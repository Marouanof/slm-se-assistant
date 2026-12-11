import { useEffect, useRef, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Button } from "../components/Button";
import { Card } from "../components/Card";
import { EmptyState } from "../components/EmptyState";
import { Icon } from "../components/Icon";
import { Modal } from "../components/Modal";
import { SkeletonRows } from "../components/Skeleton";
import { Toggle } from "../components/Toggle";
import { useToast } from "../components/Toast";
import { apiGet, apiPost, apiPut, sseUrl } from "../api/client";
import { PIPELINE_POLL_MS, useEnvironments, useRepos } from "../api/queries";
import { useSSE } from "../lib/sse";

interface Step {
  name: string;
  state: string;
}
interface CiRun {
  id: string;
  name: string;
  branch: string;
  sha: string;
  status: string;
  conclusion: string | null;
  createdAt: string;
}

export default function DevOps() {
  const [runId, setRunId] = useState("run-9021");
  const [step, setStep] = useState("test");
  const [detail, setDetail] = useState<CiRun | null>(null);
  const toast = useToast();
  const qc = useQueryClient();
  const { data: pipeline } = useQuery({
    queryKey: ["pipeline", runId],
    queryFn: () => apiGet<{ run: CiRun; steps: Step[] }>(`/api/ci/pipelines/${runId}`),
    refetchInterval: PIPELINE_POLL_MS,
  });
  const { data: runs } = useQuery({
    queryKey: ["ci-runs"],
    queryFn: () => apiGet<{ runs: CiRun[] }>("/api/ci/runs"),
    refetchInterval: PIPELINE_POLL_MS,
  });
  const { data: envsData } = useEnvironments();
  const { data: repos } = useRepos();
  const repo = repos?.[0];
  const { events } = useSSE(sseUrl(`/api/ci/runs/${runId}/logs?step=${step}`));
  const logRef = useRef<HTMLPreElement>(null);
  const lines = (events as Array<{ line?: string }>).filter((e) => e?.line).map((e) => e.line as string);

  useEffect(() => {
    logRef.current?.scrollTo({ top: logRef.current.scrollHeight });
  }, [lines.length]);

  const steps = pipeline?.steps ?? [];
  const doneCount = steps.filter((s) => s.state === "done").length;
  const activeIdx = steps.findIndex((s) => s.state === "active");
  const progressPct = steps.length ? ((doneCount + (activeIdx >= 0 ? 0.5 : 0)) / steps.length) * 100 : 0;

  async function promote(env: string) {
    const res = await apiPost<{ approvalId: number }>("/api/deploy/promote", { env, version: "v1.42.0" });
    toast(`Promotion pending approval #${res.approvalId} — check Security`, "success");
  }
  async function rollback(env: string) {
    await apiPost("/api/deploy/rollback", { env });
    await qc.invalidateQueries({ queryKey: ["environments"] });
    toast(`Rolled back ${env}`);
  }
  async function toggleAutoDebug(enabled: boolean) {
    if (!repo) return;
    await apiPut(`/api/repos/${repo.id}/settings/auto-debug`, { enabled });
    await qc.invalidateQueries({ queryKey: ["repos"] });
    toast(`Auto-debug ${enabled ? "enabled" : "disabled"}`);
  }
  async function openDetail(id: string) {
    const run = await apiGet<CiRun>(`/api/ci/pipelines/${id}/detail`);
    setDetail(run);
    setRunId(id);
  }

  return (
    <div className="flex flex-col gap-5">
      <Card title="Pipeline" subtitle={`${runId} · ${pipeline?.run.branch ?? ""}`} icon="rocket">
        {pipeline == null && <SkeletonRows rows={2} className="h-6" />}
        <div className={`flex flex-wrap items-center gap-1 ${pipeline == null ? "hidden" : ""}`}>
          {steps.map((s, i) => (
            <div key={s.name} className="flex items-center gap-1">
              <button
                onClick={() => setStep(s.name)}
                className={`flex items-center gap-2 rounded-lg border px-3 py-1.5 text-xs font-medium ${
                  step === s.name ? "border-brand-300 bg-brand-50 text-brand-700 dark:border-brand-500/40 dark:bg-brand-500/10 dark:text-brand-300" : "border-slate-200 text-slate-600 hover:bg-slate-50 dark:border-slate-800 dark:text-slate-300 dark:hover:bg-slate-800/60"
                }`}
              >
                <span
                  className={`flex h-4 w-4 items-center justify-center rounded-full text-white ${
                    s.state === "done"
                      ? "bg-success"
                      : s.state === "active"
                        ? "bg-warn animate-pulse"
                        : "bg-slate-300"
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
              {i < steps.length - 1 && <Icon name="chevron-right" size={13} className="text-slate-300 dark:text-slate-600" />}
            </div>
          ))}
        </div>
        <div className="mt-3 h-1 w-full overflow-hidden rounded-full bg-slate-100 dark:bg-slate-800">
          <div
            className={`h-1 rounded-full ${activeIdx >= 0 ? "bg-warn" : "bg-success"}`}
            style={{ width: `${progressPct}%` }}
          />
        </div>
      </Card>

      <div className="grid grid-cols-3 gap-4">
        <Card title="Step output" subtitle={step} className="col-span-2" icon="terminal">
          <pre
            ref={logRef}
            className="h-48 overflow-auto rounded-xl border border-slate-800 bg-slate-900 p-3 font-mono text-xs leading-relaxed text-slate-100"
          >
            {lines.length ? lines.join("\n") : "streaming…"}
          </pre>
        </Card>

        <Card title="Environments" icon="layers">
          <ul className="flex flex-col gap-2">
            {(envsData?.environments ?? []).map((e) => (
              <li key={e.name} className="rounded-xl border border-slate-200 bg-slate-50/60 dark:border-slate-800 dark:bg-slate-900/40 p-3 text-xs">
                <div className="flex items-center justify-between">
                  <span className="font-semibold text-slate-800 dark:text-slate-200">{e.name}</span>
                  <span className={e.health === "healthy" ? "text-success" : "text-warn"}>{e.health}</span>
                </div>
                <div className="mt-1 font-mono text-slate-500 dark:text-slate-400">{e.version}</div>
                <div className="mt-2 flex gap-2">
                  <Button size="xs" variant="secondary" onClick={() => rollback(e.name)}>
                    Rollback
                  </Button>
                  {e.name === "production" && (
                    <Button size="xs" variant="primary" icon="rocket" onClick={() => promote(e.name)}>
                      Promote
                    </Button>
                  )}
                </div>
              </li>
            ))}
          </ul>
        </Card>
      </div>

      <div className="grid grid-cols-3 gap-4">
        <Card title="Automation" icon="zap">
          <div className="flex items-center justify-between text-xs">
            <span className="text-slate-700 dark:text-slate-300">Auto-trigger Debugging Agent on failure</span>
            <Toggle checked={repo?.autoDebug ?? false} onChange={toggleAutoDebug} label="auto-debug" />
          </div>
          <p className="mt-2 text-xs text-slate-400 dark:text-slate-500">Persists per repo · {repo?.fullName ?? "no repo"}</p>
        </Card>

        <Card title="Recent runs" className="col-span-2" icon="clock">
          {runs == null && <SkeletonRows rows={4} />}
          <table className={`w-full text-left text-sm ${runs == null ? "hidden" : ""}`}>
            <thead>
              <tr className="text-[10px] uppercase tracking-[0.16em] text-slate-500 dark:text-slate-400">
                <th className="py-2">Run</th>
                <th>Branch</th>
                <th>SHA</th>
                <th>Conclusion</th>
              </tr>
            </thead>
            <tbody>
              {(runs?.runs ?? []).map((r) => (
                <tr
                  key={r.id}
                  className={`cursor-pointer border-t border-slate-100 text-slate-700 hover:bg-slate-50 dark:border-slate-800 dark:text-slate-300 dark:hover:bg-slate-800/60 ${
                    r.id === runId ? "bg-brand-50/50 dark:bg-brand-500/10" : ""
                  }`}
                  onClick={() => openDetail(r.id)}
                >
                  <td className="py-2 font-medium text-slate-900 dark:text-slate-100">{r.id}</td>
                  <td>{r.branch}</td>
                  <td className="font-mono text-xs text-slate-500 dark:text-slate-400">{r.sha}</td>
                  <td
                    className={`font-medium ${
                      r.conclusion === "success" ? "text-success" : r.conclusion === "failure" ? "text-danger" : "text-slate-500 dark:text-slate-400"
                    }`}
                  >
                    {r.conclusion ?? r.status}
                  </td>
                </tr>
              ))}
              {runs != null && !runs.runs.length && (
                <tr>
                  <td colSpan={4} className="py-6">
                    <EmptyState title="No recent runs" icon="rocket" />
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </Card>
      </div>

      <Modal
        open={detail != null}
        title={`Run ${detail?.id ?? ""} · ${detail?.conclusion ?? detail?.status ?? ""}`}
        onClose={() => setDetail(null)}
      >
        <div className="flex flex-col gap-2 text-xs">
          <DetailRow k="Name" v={detail?.name} />
          <DetailRow k="Branch" v={detail?.branch} />
          <DetailRow k="SHA" v={detail?.sha} />
          <DetailRow k="Status" v={detail?.status} />
          <DetailRow k="Conclusion" v={detail?.conclusion ?? "—"} />
          <DetailRow k="Created" v={detail?.createdAt} />
        </div>
      </Modal>
    </div>
  );
}

function DetailRow({ k, v }: { k: string; v?: string }) {
  return (
    <div className="flex items-center justify-between border-b border-slate-100 dark:border-slate-800 py-1.5">
      <span className="uppercase tracking-[0.14em] text-slate-400 dark:text-slate-500">{k}</span>
      <span className="text-slate-700 dark:text-slate-300">{v}</span>
    </div>
  );
}
