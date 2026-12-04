import { useEffect, useRef, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Card } from "../components/Card";
import { CodeBlock } from "../components/CodeBlock";
import { EmptyState } from "../components/EmptyState";
import { ErrorState } from "../components/ErrorState";
import { KpiTile } from "../components/KpiTile";
import { SkeletonRows } from "../components/Skeleton";
import { useToast } from "../components/Toast";
import { ApiError, apiGet, apiPost, streamPost } from "../api/client";

interface TestCase {
  id: string;
  name: string;
  status: string;
  code: string;
  generated?: string;
}

interface Gate {
  passed: number;
  failed: number;
  coverage: number;
  assertions: number;
  runtimeMs: number;
  sandboxed: boolean;
}

const TABS = ["unit", "integration", "api", "regression"] as const;

export default function Tests() {
  const [tab, setTab] = useState<(typeof TABS)[number]>("unit");
  const [expanded, setExpanded] = useState<string | null>(null);
  const [generating, setGenerating] = useState(false);
  const [running, setRunning] = useState(false);
  const [progress, setProgress] = useState(0);
  const [step, setStep] = useState("");
  const [gate, setGate] = useState<Gate | null>(null);
  const [runError, setRunError] = useState<ApiError | null>(null);
  const toast = useToast();
  const qc = useQueryClient();
  const file = "src/api/users.py";
  const abortRef = useRef<AbortController | null>(null);
  const logRef = useRef<string[]>([]);

  // Abort an in-flight run stream when the screen unmounts.
  useEffect(() => () => abortRef.current?.abort(), []);

  const { data: coverage } = useQuery({
    queryKey: ["coverage", file],
    queryFn: () => apiGet<{ coverage: number | null; target: number }>(`/api/coverage?file=${file}`),
  });
  const { data } = useQuery({
    queryKey: ["tests", tab],
    queryFn: () => apiGet<{ tests: TestCase[] }>(`/api/tests?file=${file}&type=${tab}`),
  });

  async function onCommit() {
    const res = await apiPost<{ sha: string; branch: string }>("/api/tests/commit", { file, type: tab });
    toast(`Tests committed to ${res.branch} (${res.sha})`, "success");
  }
  async function generate(temperature: number) {
    setGenerating(true);
    try {
      await apiPost("/api/tests/generate", { file, type: tab, temperature });
      await qc.invalidateQueries({ queryKey: ["tests", tab] });
      toast(`Tests generated (temp ${temperature})`, "success");
    } finally {
      setGenerating(false);
    }
  }
  async function onRun() {
    if (running) return;
    setRunning(true);
    setProgress(0);
    setStep("");
    setRunError(null);
    logRef.current = [];
    const controller = new AbortController();
    abortRef.current = controller;
    try {
      await streamPost(
        "/api/tests/run/stream",
        { file, type: tab },
        (ev) => {
          if (typeof ev !== "object" || ev === null) return;
          const e = ev as Record<string, unknown>;
          if (typeof e.progress === "number") {
            setProgress(e.progress);
            setStep((e.step as string) ?? "");
          }
          if (typeof e.step === "string") logRef.current.push(e.step);
          if (e.done) {
            const g: Gate = {
              passed: Number(e.passed ?? 0),
              failed: Number(e.failed ?? 0),
              coverage: Number(e.coverage ?? 0),
              assertions: Number(e.assertions ?? 0),
              runtimeMs: Number(e.runtimeMs ?? 0),
              sandboxed: Boolean(e.sandboxed),
            };
            setGate(g);
            setProgress(100);
            toast(`Ran: ${g.passed} passed, ${g.failed} failed${g.sandboxed ? " (sandbox)" : ""}`);
          }
        },
        controller.signal,
      );
      await qc.invalidateQueries({ queryKey: ["coverage", file] });
    } catch (err) {
      if (!controller.signal.aborted) {
        setRunError(err instanceof ApiError ? err : new ApiError(String(err), "INTERNAL", 0));
      }
    } finally {
      setRunning(false);
    }
  }

  const coveragePct = (gate?.coverage ?? coverage?.coverage ?? 0) * 100;

  return (
    <div className="flex flex-col gap-5">
      <Card title="Coverage" subtitle={`${file} · target 80%`}>
        <div className="relative h-3 w-full rounded-full bg-neutral-100">
          <div
            className="h-3 rounded-full bg-neutral-900 transition-all"
            style={{ width: `${Math.min(100, coveragePct)}%` }}
          />
          <div className="absolute top-[-4px] h-5 w-px bg-warn" style={{ left: `${(coverage?.target ?? 0.8) * 100}%` }} />
        </div>
        <div className="mt-1 text-xs text-neutral-500">{Math.round(coveragePct)}% lines covered</div>
      </Card>

      <div className="grid grid-cols-3 gap-4">
        <KpiTile label="Coverage" value={`${Math.round(coveragePct)}%`} />
        <KpiTile label="Assertions" value={gate?.assertions ?? "—"} />
        <KpiTile label="Runtime" value={gate ? `${gate.runtimeMs} ms` : "—"} hint={gate?.sandboxed ? "docker sandbox" : undefined} />
      </div>

      <Card
        title="Test suites"
        actions={
          <div className="flex gap-2">
            <button
              className="rounded-lg border border-neutral-200 px-3 py-1.5 text-xs disabled:opacity-50"
              onClick={() => generate(0.2)}
              disabled={generating || running}
            >
              {generating ? "GENERATING…" : "GENERATE"}
            </button>
            <button
              className="rounded-lg border border-neutral-200 px-3 py-1.5 text-xs disabled:opacity-50"
              onClick={() => generate(0.4)}
              disabled={generating || running}
            >
              REGENERATE
            </button>
            <button
              className="rounded-lg border border-neutral-200 px-3 py-1.5 text-xs disabled:opacity-50"
              onClick={onRun}
              disabled={running}
            >
              {running ? "RUNNING…" : "RUN ALL"}
            </button>
            <button className="rounded-lg bg-neutral-900 px-3 py-1.5 text-xs text-white" onClick={onCommit}>
              COMMIT TESTS
            </button>
          </div>
        }
      >
        {runError && (
          <div className="mb-3">
            <ErrorState error={runError} onRetry={onRun} log={logRef.current.join("\n")} />
          </div>
        )}
        {running && (
          <div className="mb-3">
            <div className="relative h-1.5 w-full overflow-hidden rounded-full bg-neutral-100">
              <div className="h-1.5 rounded-full bg-neutral-900 transition-all" style={{ width: `${progress}%` }} />
            </div>
            <div className="mt-1 text-[10px] uppercase tracking-[0.12em] text-neutral-400">
              {step || "starting"} · {progress}%
            </div>
          </div>
        )}

        <div className="mb-3 flex gap-2">
          {TABS.map((t) => (
            <button
              key={t}
              onClick={() => setTab(t)}
              className={`rounded-lg px-3 py-1.5 text-xs ${
                tab === t ? "bg-neutral-900 text-white" : "border border-neutral-200 text-neutral-600"
              }`}
            >
              {t}
            </button>
          ))}
        </div>

        {data == null || (generating && !data.tests.length) ? (
          <SkeletonRows rows={3} />
        ) : (
          <ul className="divide-y divide-neutral-100">
            {(data.tests ?? []).map((t) => (
              <li key={t.id} className="py-2">
                <button
                  className="flex w-full items-center justify-between text-left text-sm"
                  onClick={() => setExpanded(expanded === t.id ? null : t.id)}
                >
                  <span>
                    {t.name}
                    {gate && gate.failed === 0 && running === false && (
                      <span className="ml-2 text-xs text-success">passed</span>
                    )}
                  </span>
                  <span className="text-xs text-neutral-400">{expanded === t.id ? "hide" : "code"}</span>
                </button>
                {expanded === t.id && <CodeBlock code={t.code} />}
              </li>
            ))}
            {!data.tests?.length && (
              <li className="py-8">
                <EmptyState
                  title={tab === "regression" ? "No regression tests yet" : "No tests"}
                  hint={tab === "regression" ? "Apply a fix first." : undefined}
                />
              </li>
            )}
          </ul>
        )}
      </Card>
    </div>
  );
}
