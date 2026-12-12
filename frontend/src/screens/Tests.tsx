import { useEffect, useRef, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Button } from "../components/Button";
import { Card } from "../components/Card";
import { CodeBlock } from "../components/CodeBlock";
import { EmptyState } from "../components/EmptyState";
import { ErrorState } from "../components/ErrorState";
import { Icon } from "../components/Icon";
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
      <Card title="Coverage" subtitle={`${file} · target 80%`} icon="gauge">
        <div className="relative h-3 w-full rounded-full bg-slate-100 dark:bg-slate-800">
          <div
            className="h-3 rounded-full bg-gradient-to-r from-brand-500 to-brand-600 transition-all"
            style={{ width: `${Math.min(100, coveragePct)}%` }}
          />
          <div className="absolute top-[-4px] h-5 w-px bg-warn" style={{ left: `${(coverage?.target ?? 0.8) * 100}%` }} />
        </div>
        <div className="mt-1.5 text-xs text-slate-500 dark:text-slate-400">
          <span className="font-semibold tabular-nums text-slate-700 dark:text-slate-300">{Math.round(coveragePct)}%</span> lines covered
        </div>
      </Card>

      <div className="grid grid-cols-3 gap-4">
        <KpiTile label="Coverage" value={`${Math.round(coveragePct)}%`} icon="gauge" />
        <KpiTile label="Assertions" value={gate?.assertions ?? "—"} icon="check" accent="success" />
        <KpiTile
          label="Runtime"
          value={gate ? `${gate.runtimeMs} ms` : "—"}
          hint={gate?.sandboxed ? "docker sandbox" : undefined}
          icon="clock"
          accent="slate"
        />
      </div>

      <Card
        title="Test suites"
        icon="flask"
        actions={
          <div className="flex gap-2">
            <Button size="sm" variant="secondary" uppercase icon="sparkles" onClick={() => generate(0.2)} disabled={generating || running}>
              {generating ? "GENERATING…" : "GENERATE"}
            </Button>
            <Button size="sm" variant="secondary" uppercase icon="refresh" onClick={() => generate(0.4)} disabled={generating || running}>
              REGENERATE
            </Button>
            <Button size="sm" variant="secondary" uppercase icon="play" onClick={onRun} disabled={running}>
              {running ? "RUNNING…" : "RUN ALL"}
            </Button>
            <Button size="sm" variant="primary" uppercase icon="git-branch" onClick={onCommit}>
              COMMIT TESTS
            </Button>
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
            <div className="relative h-1.5 w-full overflow-hidden rounded-full bg-slate-100 dark:bg-slate-800">
              <div
                className="h-1.5 rounded-full bg-gradient-to-r from-brand-500 to-brand-600 transition-all"
                style={{ width: `${progress}%` }}
              />
            </div>
            <div className="mt-1 text-[10px] uppercase tracking-[0.12em] text-slate-400 dark:text-slate-500">
              {step || "starting"} · {progress}%
            </div>
          </div>
        )}

        <div className="mb-3 flex gap-2">
          {TABS.map((t) => (
            <button
              key={t}
              onClick={() => setTab(t)}
              className={`rounded-lg px-3 py-1.5 text-xs font-medium capitalize ${
                tab === t ? "bg-brand-600 text-white shadow-sm" : "border border-slate-200 text-slate-600 hover:bg-slate-50 dark:border-slate-800 dark:text-slate-300 dark:hover:bg-slate-800/60"
              }`}
            >
              {t}
            </button>
          ))}
        </div>

        {data == null || (generating && !data.tests.length) ? (
          <SkeletonRows rows={3} />
        ) : (
          <ul className="divide-y divide-slate-100 dark:divide-slate-800">
            {(data.tests ?? []).map((t) => (
              <li key={t.id} className="py-2">
                <button
                  className="flex w-full items-center justify-between text-left text-sm"
                  onClick={() => setExpanded(expanded === t.id ? null : t.id)}
                >
                  <span className="flex items-center gap-2">
                    <Icon name="check" size={14} className="text-slate-300 dark:text-slate-600" />
                    <span className="font-medium text-slate-700 dark:text-slate-300">{t.name}</span>
                    {gate && gate.failed === 0 && running === false && (
                      <span className="flex items-center gap-1 text-xs font-medium text-success">
                        <Icon name="check" size={12} />
                        passed
                      </span>
                    )}
                  </span>
                  <span className="flex items-center gap-1 text-xs text-slate-400 dark:text-slate-500">
                    {expanded === t.id ? "hide" : "code"}
                    <Icon name={expanded === t.id ? "chevron-down" : "chevron-right"} size={13} />
                  </span>
                </button>
                {expanded === t.id && <CodeBlock code={t.code} />}
              </li>
            ))}
            {!data.tests?.length && (
              <li className="py-8">
                <EmptyState
                  title={tab === "regression" ? "No regression tests yet" : "No tests"}
                  hint={tab === "regression" ? "Apply a fix first." : undefined}
                  icon="flask"
                />
              </li>
            )}
          </ul>
        )}
      </Card>
    </div>
  );
}
