import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Card } from "../components/Card";
import { CodeBlock } from "../components/CodeBlock";
import { useToast } from "../components/Toast";
import { apiGet, apiPost } from "../api/client";

interface TestCase {
  id: string;
  name: string;
  status: string;
  code: string;
  generated?: string;
}

const TABS = ["unit", "integration", "api", "regression"] as const;

export default function Tests() {
  const [tab, setTab] = useState<(typeof TABS)[number]>("unit");
  const [expanded, setExpanded] = useState<string | null>(null);
  const toast = useToast();
  const qc = useQueryClient();
  const file = "src/api/users.py";

  const { data: coverage } = useQuery({
    queryKey: ["coverage", file],
    queryFn: () => apiGet<{ coverage: number; target: number }>(`/api/coverage?file=${file}`),
  });
  const { data } = useQuery({
    queryKey: ["tests", tab],
    queryFn: () => apiGet<{ tests: TestCase[] }>(`/api/tests?file=${file}&type=${tab}`),
  });

  async function onCommit() {
    const res = await apiPost<{ sha: string; branch: string }>("/api/tests/commit", { file, type: tab });
    toast(`Tests committed to ${res.branch} (${res.sha})`, "success");
  }
  async function onGenerate() {
    await apiPost("/api/tests/generate", { file, type: tab });
    await qc.invalidateQueries({ queryKey: ["tests", tab] });
    toast("Tests generated", "success");
  }
  async function onRun() {
    const res = await apiPost<{ passed: number; failed: number; coverage?: number }>("/api/tests/run", {
      file,
      type: tab,
    });
    toast(`Ran: ${res.passed} passed, ${res.failed} failed`);
    await qc.invalidateQueries({ queryKey: ["coverage", file] });
  }

  return (
    <div className="flex flex-col gap-5">
      <Card title="Coverage" subtitle={`${file} · target 80%`}>
        <div className="relative h-3 w-full rounded-full bg-neutral-100">
          <div
            className="h-3 rounded-full bg-neutral-900"
            style={{ width: `${Math.min(100, (coverage?.coverage ?? 0) * 100)}%` }}
          />
          <div className="absolute top-[-4px] h-5 w-px bg-warn" style={{ left: `${(coverage?.target ?? 0.8) * 100}%` }} />
        </div>
        <div className="mt-1 text-xs text-neutral-500">
          {Math.round((coverage?.coverage ?? 0) * 100)}% lines covered
        </div>
      </Card>

      <Card
        title="Test suites"
        actions={
          <div className="flex gap-2">
            <button className="rounded-lg border border-neutral-200 px-3 py-1.5 text-xs" onClick={onGenerate}>
              GENERATE
            </button>
            <button className="rounded-lg border border-neutral-200 px-3 py-1.5 text-xs" onClick={onRun}>
              RUN ALL
            </button>
            <button className="rounded-lg bg-neutral-900 px-3 py-1.5 text-xs text-white" onClick={onCommit}>
              COMMIT TESTS
            </button>
          </div>
        }
      >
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
        <ul className="divide-y divide-neutral-100">
          {(data?.tests ?? []).map((t) => (
            <li key={t.id} className="py-2">
              <button
                className="flex w-full items-center justify-between text-left text-sm"
                onClick={() => setExpanded(expanded === t.id ? null : t.id)}
              >
                <span>{t.name}</span>
                <span className="text-xs text-neutral-400">{expanded === t.id ? "hide" : "code"}</span>
              </button>
              {expanded === t.id && <CodeBlock code={t.code} />}
            </li>
          ))}
          {!data?.tests?.length && (
            <li className="py-8 text-center text-xs text-neutral-400">
              {tab === "regression" ? "No regression tests yet — apply a fix first." : "No tests"}
            </li>
          )}
        </ul>
      </Card>
    </div>
  );
}
