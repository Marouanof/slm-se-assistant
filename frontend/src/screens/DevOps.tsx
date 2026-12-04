import { useEffect, useRef, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Card } from "../components/Card";
import { EmptyState } from "../components/EmptyState";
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
      <Card title="Pipeline" subtitle={`${runId} · ${pipeline?.run.branch ?? ""}`}>
        {pipeline == null && <SkeletonRows rows={2} className="h-6" />}
        <div className={`flex flex-wrap items-center gap-1 ${pipeline == null ? "hidden" : ""}`}>
          {steps.map((s, i) => (
            <div key={s.name} className="flex items-center gap-1">
              <button
                onClick={() => setStep(s.name)}
                className={`flex items-center gap-2 rounded-lg border px-3 py-1.5 text-xs ${
                  step === s.name ? "border-neutral-900" : "border-neutral-200"
                }`}
              >
                <span
                  className={`flex h-4 w-4 items-center justify-center rounded-full text-[9px] text-white ${
                    s.state === "done"
                      ? "bg-success"
                      : s.state === "active"
                        ? "bg-warn animate-pulse"
                        : "bg-neutral-300"
                  }`}
                >
                  {s.state === "done" ? "✓" : s.state === "active" ? "⟳" : ""}
                </span>
                {s.name}
              </button>
              {i < steps.length - 1 && <span className="text-neutral-300">›</span>}
            </div>
          ))}
        </div>
        <div className="mt-3 h-1 w-full overflow-hidden rounded-full bg-neutral-100">
          <div
            className={`h-1 rounded-full ${activeIdx >= 0 ? "bg-warn animate-pulse" : "bg-success"}`}
            style={{ width: `${progressPct}%` }}
          />
        </div>
      </Card>

      <div className="grid grid-cols-3 gap-4">
        <Card title="Step output" subtitle={step} className="col-span-2">
          <pre
            ref={logRef}
            className="h-48 overflow-auto rounded-lg bg-neutral-900 p-3 text-xs text-neutral-100"
          >
            {lines.length ? lines.join("\n") : "streaming…"}
          </pre>
        </Card>

        <Card title="Environments">
          <ul className="flex flex-col gap-2">
            {(envsData?.environments ?? []).map((e) => (
              <li key={e.name} className="rounded-lg border border-neutral-200 p-3 text-xs">
                <div className="flex items-center justify-between">
                  <span className="font-semibold">{e.name}</span>
                  <span className={e.health === "healthy" ? "text-success" : "text-warn"}>{e.health}</span>
                </div>
                <div className="mt-1 text-neutral-500">{e.version}</div>
                <div className="mt-2 flex gap-2">
                  <button className="rounded-lg border border-neutral-200 px-2 py-1" onClick={() => rollback(e.name)}>
                    Rollback
                  </button>
                  {e.name === "production" && (
                    <button
                      className="rounded-lg bg-neutral-900 px-2 py-1 text-white"
                      onClick={() => promote(e.name)}
                    >
                      Promote
                    </button>
                  )}
                </div>
              </li>
            ))}
          </ul>
        </Card>
      </div>

      <div className="grid grid-cols-3 gap-4">
        <Card title="Automation">
          <div className="flex items-center justify-between text-xs">
            <span>Auto-trigger Debugging Agent on failure</span>
            <Toggle
              checked={repo?.autoDebug ?? false}
              onChange={toggleAutoDebug}
              label="auto-debug"
            />
          </div>
          <p className="mt-2 text-xs text-neutral-400">
            Persists per repo · {repo?.fullName ?? "no repo"}
          </p>
        </Card>

        <Card title="Recent runs" className="col-span-2">
          {runs == null && <SkeletonRows rows={4} />}
          <table className={`w-full text-left text-sm ${runs == null ? "hidden" : ""}`}>
            <thead>
              <tr className="text-[10px] uppercase tracking-[0.16em] text-neutral-500">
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
                  className={`cursor-pointer border-t border-neutral-100 hover:bg-neutral-50 ${
                    r.id === runId ? "bg-neutral-50" : ""
                  }`}
                  onClick={() => openDetail(r.id)}
                >
                  <td className="py-2">{r.id}</td>
                  <td>{r.branch}</td>
                  <td>{r.sha}</td>
                  <td className={r.conclusion === "success" ? "text-success" : r.conclusion === "failure" ? "text-danger" : ""}>
                    {r.conclusion ?? r.status}
                  </td>
                </tr>
              ))}
              {runs != null && !runs.runs.length && (
                <tr>
                  <td colSpan={4} className="py-6">
                    <EmptyState title="No recent runs" />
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
    <div className="flex items-center justify-between border-b border-neutral-50 py-1">
      <span className="uppercase tracking-[0.14em] text-neutral-400">{k}</span>
      <span className="text-neutral-700">{v}</span>
    </div>
  );
}
