import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Card } from "../components/Card";
import { useToast } from "../components/Toast";
import { apiGet, apiPost, sseUrl } from "../api/client";
import { useEnvironments } from "../api/queries";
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
  const runId = "run-9021";
  const [step, setStep] = useState("test");
  const toast = useToast();
  const { data: pipeline } = useQuery({
    queryKey: ["pipeline", runId],
    queryFn: () => apiGet<{ run: CiRun; steps: Step[] }>(`/api/ci/pipelines/${runId}`),
  });
  const { data: runs } = useQuery({ queryKey: ["ci-runs"], queryFn: () => apiGet<{ runs: CiRun[] }>("/api/ci/runs") });
  const { data: envsData, refetch } = useEnvironments();
  const { events } = useSSE(sseUrl(`/api/ci/runs/${runId}/logs?step=${step}`));
  const lines = (events as Array<{ line?: string }>).filter((e) => e?.line).map((e) => e.line as string);

  async function promote(env: string) {
    const res = await apiPost<{ approvalId: number }>("/api/deploy/promote", { env, version: "v1.42.0" });
    toast(`Promotion pending approval #${res.approvalId} — check Security`, "success");
  }
  async function rollback(env: string) {
    await apiPost("/api/deploy/rollback", { env });
    await refetch();
    toast(`Rolled back ${env}`);
  }

  return (
    <div className="flex flex-col gap-5">
      <Card title="Pipeline" subtitle={`${runId} · ${pipeline?.run.branch ?? ""}`}>
        <div className="flex items-center gap-2">
          {(pipeline?.steps ?? []).map((s, i) => (
            <button
              key={s.name}
              onClick={() => setStep(s.name)}
              className={`flex items-center gap-2 rounded-lg border px-3 py-1.5 text-xs ${
                step === s.name ? "border-neutral-900" : "border-neutral-200"
              }`}
            >
              <span
                className={`h-2 w-2 rounded-full ${
                  s.state === "done" ? "bg-success" : s.state === "active" ? "bg-warn animate-pulse" : "bg-neutral-300"
                }`}
              />
              {s.name}
              {i < (pipeline?.steps.length ?? 0) - 1 && <span className="text-neutral-300">›</span>}
            </button>
          ))}
        </div>
      </Card>

      <div className="grid grid-cols-3 gap-4">
        <Card title="Step output" subtitle={step} className="col-span-2">
          <pre className="h-48 overflow-auto rounded-lg bg-neutral-900 p-3 text-xs text-neutral-100">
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
                  <button
                    className="rounded-lg border border-neutral-200 px-2 py-1"
                    onClick={() => rollback(e.name)}
                  >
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

      <Card title="Recent runs">
        <table className="w-full text-left text-sm">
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
              <tr key={r.id} className="border-t border-neutral-100">
                <td className="py-2">{r.id}</td>
                <td>{r.branch}</td>
                <td>{r.sha}</td>
                <td className={r.conclusion === "success" ? "text-success" : r.conclusion === "failure" ? "text-danger" : ""}>
                  {r.conclusion ?? r.status}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
    </div>
  );
}
