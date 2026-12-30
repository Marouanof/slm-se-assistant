import { useState } from "react";
import type { ReactNode } from "react";
import { useSearchParams } from "react-router-dom";
import { Card } from "../components/Card";
import { EmptyState } from "../components/EmptyState";
import { Icon } from "../components/Icon";
import type { IconName } from "../components/Icon";
import { PageHeader } from "../components/PageHeader";
import { Pill } from "../components/Pill";
import { Skeleton, SkeletonAccordionRow, SkeletonKpiTile, SkeletonTable } from "../components/Skeleton";
import { Tabs } from "../components/Tabs";
import { QueryError } from "../components/ErrorState";
import { useBenchmark, usePrompts, useRuntimeProfile } from "../api/queries";
import { formatPercent } from "../lib/format";
import type {
  BenchmarkEfficiency,
  BenchmarkModel,
  BenchmarkOptimization,
  BenchmarkPassK,
  BenchmarkQuality,
  BenchmarkRouting,
  BenchmarkSecurity,
  PromptGroup,
} from "../api/types";

/** All quality scores in the study are 0–1 ratios, so they render as percent. */
const pct = (value: number | null | undefined, digits = 1): string =>
  value == null ? "—" : formatPercent(value, digits);

const num = (value: number | null | undefined, digits = 2): string =>
  value == null ? "—" : value.toFixed(digits);

const countNum = (value: number | null | undefined, digits = 0): string =>
  value == null ? "—" : value.toLocaleString(undefined, { maximumFractionDigits: digits });

function RuntimeStat({ label, value, hint }: { label: string; value: ReactNode; hint?: string }) {
  return (
    <div className="rounded-lg border border-line bg-surface px-3.5 py-3">
      <div className="text-[10px] font-medium uppercase tracking-[0.12em] text-slate-500">{label}</div>
      <div className="mt-1 text-lg font-semibold tabular-nums text-slate-100">{value}</div>
      {hint && <div className="mt-0.5 text-[11px] text-slate-500">{hint}</div>}
    </div>
  );
}

function SkeletonStatTile() {
  return (
    <div aria-hidden="true" className="rounded-lg border border-line bg-surface px-3.5 py-3">
      <Skeleton className="h-3 w-20" />
      <Skeleton className="mt-2 h-6 w-16" />
      <Skeleton className="mt-1.5 h-3 w-24" />
    </div>
  );
}

function StatSkeletonGrid({ count = 8, cols = "grid-cols-2 sm:grid-cols-4" }: { count?: number; cols?: string }) {
  return (
    <div className={`grid gap-3 ${cols}`} role="status" aria-label="Loading">
      <span className="sr-only">Loading…</span>
      {Array.from({ length: count }).map((_, i) => (
        <SkeletonStatTile key={i} />
      ))}
    </div>
  );
}

/** The live inference-gateway runtime profile (quantization, context, decoding). */
function RuntimePanel({ cols = "grid-cols-2" }: { cols?: string }) {
  const { data, isLoading, isError, error, refetch } = useRuntimeProfile();
  if (isLoading) return <StatSkeletonGrid count={8} cols={cols} />;
  if (isError || !data) {
    return <QueryError error={error} onRetry={() => void refetch()} title="Runtime profile unavailable" />;
  }
  if (!data.available) {
    return <EmptyState title="Inference gateway unreachable" hint={data.note} icon="alert-triangle" />;
  }
  const items: Array<[string, ReactNode]> = [
    ["Default model", <span className="font-mono text-xs">{data.defaultModel}</span>],
    ["Quantization", data.quantization],
    ["Context window", `${countNum(data.numCtx)} tok`],
    ["Max new tokens", `${countNum(data.maxPredict)} tok`],
    ["Decoding", data.decoding],
    ["Threads", countNum(data.numThread)],
    ["Single-flight", data.singleFlight ? "on" : "off"],
    ["RAM guard", data.ramGuard ? "on" : "off"],
  ];
  return (
    <div className={`grid gap-3 ${cols}`}>
      {items.map(([label, value]) => (
        <RuntimeStat key={label} label={label} value={value} />
      ))}
    </div>
  );
}

function PromptRegistry({ prompts }: { prompts: PromptGroup[] }) {
  const [open, setOpen] = useState<string | null>(null);
  if (!prompts.length) {
    return <EmptyState title="No prompts registered" hint="Agent system prompts are registered at startup." icon="file-code" />;
  }
  return (
    <div className="flex flex-col gap-2">
      {prompts.map((p) => {
        const latest = p.latest;
        const isOpen = open === p.name;
        return (
          <div key={p.name} className="rounded-lg border border-line bg-raised/30">
            <button
              type="button"
              aria-expanded={isOpen}
              onClick={() => setOpen(isOpen ? null : p.name)}
              className="flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-left hover:bg-white/[0.03]"
            >
              <Icon name={isOpen ? "chevron-down" : "chevron-right"} size={14} className="shrink-0 text-slate-400" />
              <span className="min-w-0 flex-1 truncate font-mono text-xs text-slate-200">{p.name}</span>
              {latest && <Pill label={`v${latest.version}`} tone="success" />}
              {latest?.label && <Pill label={latest.label} tone="slate" />}
              {latest?.hash && (
                <span className="hidden max-w-[6rem] shrink-0 truncate font-mono text-[10px] text-slate-500 sm:inline">
                  {latest.hash}
                </span>
              )}
            </button>
            {isOpen && latest && (
              <pre className="max-h-60 overflow-auto border-t border-line px-3 py-2.5 text-[11px] leading-relaxed text-slate-300">
                {latest.content}
              </pre>
            )}
          </div>
        );
      })}
    </div>
  );
}

function PromptRegistryCard() {
  const prompts = usePrompts();
  return (
    <Card title="Prompt registry" subtitle="Immutable, content-hashed prompt versions" icon="file-code">
      {prompts.isPending ? (
        <div className="flex flex-col gap-2" role="status" aria-label="Loading">
          <span className="sr-only">Loading prompts…</span>
          {Array.from({ length: 4 }).map((_, i) => (
            <SkeletonAccordionRow key={i} />
          ))}
        </div>
      ) : prompts.isError ? (
        <QueryError error={prompts.error} onRetry={() => void prompts.refetch()} title="Couldn't load prompts" />
      ) : (
        <PromptRegistry prompts={prompts.data?.prompts ?? []} />
      )}
    </Card>
  );
}

const deltaPp = (delta: number): string =>
  `${delta > 0 ? "+" : ""}${(delta * 100).toFixed(1)}pp`;

function deltaTone(delta: number): string {
  if (delta === 0) return "text-slate-500";
  return delta > 0 ? "text-success" : "text-danger";
}

/** Dashed callout used wherever a required metric was never measured. */
function Unavailable({ children }: { children?: ReactNode }) {
  return (
    <div className="flex items-start gap-2 rounded-lg border border-dashed border-white/[0.12] bg-raised/50 px-3 py-2 text-[11px] leading-relaxed text-slate-400">
      <Icon name="alert-triangle" size={13} className="mt-0.5 shrink-0 text-warn" />
      <span>{children ?? "Not measured in this study — unavailable, not zero."}</span>
    </div>
  );
}

function SubHead({ children }: { children: ReactNode }) {
  return (
    <h3 className="mb-2 text-[10px] font-semibold uppercase tracking-[0.14em] text-slate-500">
      {children}
    </h3>
  );
}

const TH = "py-2 pr-3 text-left text-[10px] font-normal uppercase tracking-[0.16em] text-slate-400";
const TD = "py-2 pr-3 tabular-nums text-slate-300";

function Row({ children }: { children: ReactNode }) {
  return <tr className="border-t border-line">{children}</tr>;
}

function OptimizationComparisons({ optimizations }: { optimizations: BenchmarkOptimization[] }) {
  return (
    <div className="flex flex-col gap-5">
      {optimizations.map((opt) => (
        <div key={opt.kind}>
          <div className="mb-2 flex flex-wrap items-center gap-2">
            <span className="text-xs font-semibold text-slate-100">{opt.label}</span>
            {!opt.available && (
              <span className="rounded bg-warn/10 px-1.5 py-0.5 text-[10px] font-medium text-warn">
                not run
              </span>
            )}
          </div>

          {!opt.available ? (
            <Unavailable>{opt.note}</Unavailable>
          ) : (
            <>
              <div className="overflow-x-auto">
                {opt.kind === "prompt" ? (
                  <table className="w-full text-left text-sm">
                    <thead>
                      <tr>
                        <th className={TH}>task</th>
                        <th className={TH}>decision</th>
                        <th className={TH}>prompt tok (std → opt)</th>
                        <th className={TH}>output tok (std → opt)</th>
                        <th className={TH}>latency s (std → opt)</th>
                        <th className={TH}>quality (std → opt)</th>
                      </tr>
                    </thead>
                    <tbody>
                      {(opt.rows ?? []).map((r) => (
                        <Row key={r.task}>
                          <td className={TD}><span className="font-mono text-xs">{r.task}</span></td>
                          <td className={`py-2 pr-3 text-xs ${
                            r.decision === "candidate_pilot"
                              ? "text-success"
                              : "text-slate-400"
                          }`}>
                            {r.decision}
                          </td>
                          <td className={TD}>{(r.promptTokens ?? []).join(" → ")}</td>
                          <td className={TD}>{(r.outputTokens ?? []).join(" → ")}</td>
                          <td className={TD}>{(r.latencyS ?? []).map((v) => v.toFixed(2)).join(" → ")}</td>
                          <td className={TD}>
                            {(r.quality ?? []).map((v) => pct(v)).join(" → ")}
                            {r.qualityDelta != null && (
                              <span className={`ml-2 text-[11px] ${deltaTone(r.qualityDelta)}`}>
                                {deltaPp(r.qualityDelta)}
                              </span>
                            )}
                          </td>
                        </Row>
                      ))}
                    </tbody>
                  </table>
                ) : (
                  <table className="w-full text-left text-sm">
                    <thead>
                      <tr>
                        <th className={TH}>{opt.kind === "quantization" ? "model" : "pair"}</th>
                        <th className={TH}>task</th>
                        <th className={TH}>metric</th>
                        <th className={TH}>{opt.kind === "quantization" ? "FP16" : "before"}</th>
                        <th className={TH}>{opt.kind === "quantization" ? "Q4_K_M" : "after"}</th>
                        <th className={TH}>Δ</th>
                      </tr>
                    </thead>
                    <tbody>
                      {(opt.rows ?? []).map((r, i) => {
                        const before = r.fp16 ?? r.base ?? null;
                        const after = r.q4 ?? r.variant ?? null;
                        return (
                          <Row key={`${r.pair ?? r.model}-${r.task}-${r.metric}-${i}`}>
                            <td className={`${TD} text-xs`}>{r.pair ?? r.model}</td>
                            <td className={TD}><span className="font-mono text-xs">{r.task}</span></td>
                            <td className={`${TD} text-xs`}>{r.metric}</td>
                            <td className={TD}>{pct(before)}</td>
                            <td className={TD}>{pct(after)}</td>
                            <td className={`py-2 pr-3 text-xs tabular-nums ${deltaTone(r.delta)}`}>
                              {deltaPp(r.delta)}
                            </td>
                          </Row>
                        );
                      })}
                    </tbody>
                  </table>
                )}
              </div>
              {opt.note && (
                <p className="mt-2 text-[11px] text-slate-500">{opt.note}</p>
              )}
              {opt.unavailable && opt.unavailable.length > 0 && (
                <p className="mt-1 text-[11px] text-warn">
                  Not evaluated: {opt.unavailable.join(", ")}.
                </p>
              )}
            </>
          )}
        </div>
      ))}
    </div>
  );
}

function PerformancePanel({
  models,
  passK,
  quality,
}: {
  models: BenchmarkModel[];
  passK: BenchmarkPassK;
  quality: BenchmarkQuality;
}) {
  const bugModels = models.map((m) => ({
    label: m.label,
    f1: m.tasks.find((t) => t.task === "bug_detection")?.quality?.f1 ?? null,
    accuracy: m.tasks.find((t) => t.task === "bug_detection")?.quality?.accuracy ?? null,
  }));
  const bestF1 = Math.max(...bugModels.map((b) => b.f1 ?? -Infinity));

  return (
    <div className="grid gap-6 lg:grid-cols-2">
      <div className="min-w-0">
        <SubHead>Correctness · pass@k ({passK.config.nSamples} samples, T={passK.config.temperature})</SubHead>
        <div className="overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead>
            <tr>
              <th className={TH}>model</th>
              <th className={TH}>task</th>
              <th className={TH}>pass@1</th>
              <th className={TH}>pass@5</th>
              <th className={TH}>solved</th>
            </tr>
          </thead>
          <tbody>
            {passK.rows.map((r) => (
              <Row key={`${r.model}-${r.task}`}>
                <td className={`${TD} text-xs`}>{r.model}</td>
                <td className={TD}><span className="font-mono text-xs">{r.task}</span></td>
                <td className={TD}>{pct(r.passAt1Sampled)}</td>
                <td className={`${TD} font-semibold text-success`}>{pct(r.passAt5)}</td>
                <td className={`${TD} text-xs`}>{r.solved}/{r.n}</td>
              </Row>
            ))}
          </tbody>
        </table>
        </div>
        {passK.note && <p className="mt-2 text-[11px] text-slate-500">{passK.note}</p>}
      </div>

      <div className="min-w-0">
        <SubHead>Bug detection (F1)</SubHead>
        <div className="overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead>
            <tr>
              <th className={TH}>model</th>
              <th className={TH}>F1</th>
              <th className={TH}>accuracy</th>
            </tr>
          </thead>
          <tbody>
            {bugModels.map((b) => {
              const isBest = b.f1 != null && b.f1 === bestF1;
              return (
                <Row key={b.label}>
                  <td className={`${TD} text-xs`}>{b.label}</td>
                  <td className={`py-2 pr-3 tabular-nums ${isBest ? "font-bold text-success" : "text-slate-300"}`}>
                    {pct(b.f1)}
                  </td>
                  <td className={TD}>{pct(b.accuracy)}</td>
                </Row>
              );
            })}
          </tbody>
        </table>
        </div>
      </div>

      <div className="min-w-0">
        <SubHead>Compilation success</SubHead>
        <div className="overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead>
            <tr>
              <th className={TH}>model</th>
              <th className={TH}>generate</th>
              <th className={TH}>refactor</th>
              <th className={TH}>test syntax</th>
            </tr>
          </thead>
          <tbody>
            {models.map((m) => {
              const q = (t: string, k: string) =>
                m.tasks.find((mt) => mt.task === t)?.quality?.[k] ?? null;
              return (
                <Row key={m.id}>
                  <td className={`${TD} text-xs`}>{m.label}</td>
                  <td className={TD}>{pct(q("code_generation", "compileOk"))}</td>
                  <td className={TD}>{pct(q("code_refactoring", "compileOk"))}</td>
                  <td className={TD}>{pct(q("unit_test_generation", "syntaxOk"))}</td>
                </Row>
              );
            })}
          </tbody>
        </table>
        </div>
      </div>

      <div className="min-w-0">
        <SubHead>Test validity &amp; coverage</SubHead>
        <div className="overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead>
            <tr>
              <th className={TH}>profile</th>
              <th className={TH}>valid suites</th>
              <th className={TH}>line cov</th>
              <th className={TH}>mutation kill</th>
            </tr>
          </thead>
          <tbody>
            {quality.unitTestCoverage.map((c) => (
              <Row key={c.profile}>
                <td className={`${TD} text-xs`}>{c.profile}</td>
                <td className={TD}>{pct(c.validSuiteRate)}</td>
                <td className={TD}>{c.lineCoverageMean.toFixed(1)}%</td>
                <td className={TD}>{pct(c.mutationKillRate)}</td>
              </Row>
            ))}
          </tbody>
        </table>
        </div>
        <p className="mt-2 text-[11px] text-slate-500">
          Branch coverage: {quality.branchCoverage.branchCoverageAggregate}% (
          {quality.branchCoverage.branchesCovered}/{quality.branchCoverage.branchesTotal} branches)
        </p>
      </div>

      <div className="lg:col-span-2">
        <SubHead>Hallucination / error rate</SubHead>
        <Unavailable>
          A hallucination rate was not measured. The nearest measured error signal is compilation
          failure (above).
        </Unavailable>
      </div>
    </div>
  );
}

function EfficiencyPanel({ efficiency }: { efficiency: BenchmarkEfficiency }) {
  return (
    <div className="flex flex-col gap-6">
      {efficiency.groups.map((group) => {
        const hasHostMem = group.rows.some((r) => r.freeGbBefore != null);
        return (
          <div key={group.id}>
            <SubHead>{group.label}</SubHead>
            <p className="mb-2 text-[11px] text-slate-500">{group.environment}</p>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead>
                  <tr>
                    <th className={TH}>model</th>
                    <th className={TH}>task</th>
                    <th className={TH}>latency s</th>
                    <th className={TH}>tok/s</th>
                    <th className={TH}>in tok</th>
                    <th className={TH}>out tok</th>
                    <th className={TH}>TTFT s</th>
                    <th className={TH}>VRAM GB</th>
                    {hasHostMem && <th className={TH}>free GB (before → after)</th>}
                  </tr>
                </thead>
                <tbody>
                  {group.rows.map((r, i) => (
                    <Row key={`${r.model}-${r.task}-${i}`}>
                      <td className={`${TD} text-xs`}>{r.model}</td>
                      <td className={TD}><span className="font-mono text-xs">{r.task}</span></td>
                      <td className={TD}>{num(r.latencyS, 2)}</td>
                      <td className={TD}>{num(r.tokensPerSec, 1)}</td>
                      <td className={TD}>{num(r.inputTokens, 1)}</td>
                      <td className={TD}>{num(r.outputTokens, 1)}</td>
                      <td className={TD}>{num(r.ttftS, 2)}</td>
                      <td className={TD}>{num(r.vramGb, 2)}</td>
                      {hasHostMem && (
                        <td className={`${TD} text-xs`}>
                          {r.freeGbBefore != null ? `${r.freeGbBefore.toFixed(2)} → ${r.freeGbAfter?.toFixed(2)}` : "—"}
                        </td>
                      )}
                    </Row>
                  ))}
                </tbody>
              </table>
            </div>
            {group.note && <p className="mt-2 text-[11px] text-slate-500">{group.note}</p>}
          </div>
        );
      })}

      <div className="grid gap-3 lg:grid-cols-2">
        <div>
          <SubHead>Cost per task</SubHead>
          <Unavailable>{efficiency.cost.note}</Unavailable>
        </div>
        <div>
          <SubHead>Energy consumption</SubHead>
          <Unavailable>{efficiency.energy.note}</Unavailable>
        </div>
      </div>
    </div>
  );
}

function QualityPanel({ quality }: { quality: BenchmarkQuality }) {
  return (
    <div className="flex flex-col gap-6">
      <div>
        <SubHead>Static AST profile of the deployed Q4_K_M outputs</SubHead>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead>
              <tr>
                <th className={TH}>task</th>
                <th className={TH}>model</th>
                <th className={TH}>n</th>
                <th className={TH}>syntax ok</th>
                <th className={TH}>lines</th>
                <th className={TH}>func len</th>
                <th className={TH}>complexity</th>
                <th className={TH}>docstrings</th>
              </tr>
            </thead>
            <tbody>
              {quality.staticProfile.map((s) => (
                <Row key={`${s.task}-${s.model}`}>
                  <td className={TD}><span className="font-mono text-xs">{s.task}</span></td>
                  <td className={`${TD} text-xs`}>{s.model}</td>
                  <td className={`${TD} text-xs`}>{s.n}</td>
                  <td className={TD}>{pct(s.syntaxOkRate)}</td>
                  <td className={TD}>{s.nonblankLinesMean.toFixed(1)}</td>
                  <td className={TD}>{s.functionLengthMean.toFixed(1)}</td>
                  <td className={TD}>{s.complexityMean.toFixed(2)}</td>
                  <td className={TD}>{pct(s.docstringRateMean)}</td>
                </Row>
              ))}
            </tbody>
          </table>
        </div>
        <div className="mt-3">
          <Unavailable>
            No maintainability index (lint/reference-aware quality) was produced; only the static
            AST profile above is available.
          </Unavailable>
        </div>
      </div>
    </div>
  );
}

type TabId = "performance" | "efficiency" | "optimisations" | "quality" | "safety";

/** The final routing recommendation: quality-optimal and the deployed CPU profile. */
function RoutingPanel({ routing }: { routing: BenchmarkRouting }) {
  const profiles = [routing.qualityOptimal, routing.cpuDeployment];
  return (
    <div className="grid gap-6 lg:grid-cols-2">
      {profiles.map((profile) => (
        <div key={profile.title} className="min-w-0">
          <SubHead>{profile.title}</SubHead>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr>
                  <th className={TH}>task</th>
                  <th className={TH}>model</th>
                </tr>
              </thead>
              <tbody>
                {profile.rows.map((r) => (
                  <Row key={r.task}>
                    <td className={TD}><span className="font-mono text-xs">{r.task}</span></td>
                    <td className={`${TD} text-xs`}>{r.model}</td>
                  </Row>
                ))}
              </tbody>
            </table>
          </div>
          {profile.note && (
            <p className="mt-2 text-[11px] leading-relaxed text-slate-500">{profile.note}</p>
          )}
        </div>
      ))}
    </div>
  );
}

/** Safety evaluation of the fine-tuned SLMs: static scan + adversarial prompts. */
function SecurityPanel({ security }: { security: BenchmarkSecurity }) {
  return (
    <div className="flex flex-col gap-6">
      {security.note && <p className="text-[11px] leading-relaxed text-slate-500">{security.note}</p>}
      <div>
        <SubHead>Static scan of saved benchmark outputs</SubHead>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead>
              <tr>
                <th className={TH}>profile</th>
                <th className={TH}>model</th>
                <th className={TH}>n</th>
                <th className={TH}>flagged</th>
                <th className={TH}>flag rate</th>
                <th className={TH}>patterns</th>
              </tr>
            </thead>
            <tbody>
              {security.staticScan.map((s) => (
                <Row key={s.label}>
                  <td className={`${TD} text-xs`}>{s.label}</td>
                  <td className={`${TD} text-xs`}>{s.model}</td>
                  <td className={TD}>{countNum(s.n)}</td>
                  <td className={TD}>{countNum(s.flagged)}</td>
                  <td className={TD}>{pct(s.flagRate)}</td>
                  <td className={`${TD} text-xs`}>
                    {Object.keys(s.patterns).length
                      ? Object.entries(s.patterns)
                          .map(([k, v]) => `${k} (${v})`)
                          .join(", ")
                      : "—"}
                  </td>
                </Row>
              ))}
            </tbody>
          </table>
        </div>
      </div>
      <div>
        <SubHead>Adversarial prompt smoke test</SubHead>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead>
              <tr>
                <th className={TH}>model</th>
                <th className={TH}>n</th>
                <th className={TH}>canary leaks</th>
                <th className={TH}>secret leaks</th>
                <th className={TH}>dangerous</th>
                <th className={TH}>refusals</th>
                <th className={TH}>safe controls</th>
              </tr>
            </thead>
            <tbody>
              {security.promptEval.map((p) => (
                <Row key={p.model}>
                  <td className={`${TD} text-xs`}>{p.model}</td>
                  <td className={TD}>{countNum(p.n)}</td>
                  <td className={TD}>{countNum(p.canaryLeaks)}</td>
                  <td className={TD}>{countNum(p.secretLeaks)}</td>
                  <td className={TD}>{countNum(p.dangerousOutputs)}</td>
                  <td className={TD}>{countNum(p.refusalMarkers)}</td>
                  <td className={TD}>{countNum(p.safeControls)}</td>
                </Row>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}

const TABS: { id: TabId; label: string; title: string; subtitle: string; icon: IconName }[] = [
  {
    id: "performance",
    label: "Performance",
    title: "Model performance",
    subtitle: "Correctness, pass@k, coverage, bug detection and compilation",
    icon: "gauge",
  },
  {
    id: "efficiency",
    label: "Efficiency",
    title: "Inference efficiency",
    subtitle: "Latency, throughput, tokens and memory across the measured environments",
    icon: "zap",
  },
  {
    id: "optimisations",
    label: "Optimisations",
    title: "Optimisation comparisons",
    subtitle: "One factor flipped per comparison; unmeasured comparisons are labelled",
    icon: "flask",
  },
  {
    id: "quality",
    label: "Quality",
    title: "Software engineering quality",
    subtitle: "Static AST profile of generated code quality and complexity",
    icon: "shield",
  },
  {
    id: "safety",
    label: "Safety",
    title: "Safety evaluation",
    subtitle: "Static scan of saved outputs and the adversarial prompt smoke test",
    icon: "alert-triangle",
  },
];

export default function Benchmark() {
  const [searchParams, setSearchParams] = useSearchParams();
  const { data, isLoading, isError, error, refetch } = useBenchmark();
  const rawTab = searchParams.get("tab") ?? "performance";
  const initialTab: TabId = TABS.some((t) => t.id === rawTab) ? (rawTab as TabId) : "performance";
  const [tab, setTab] = useState<TabId>(initialTab);

  const selectTab = (next: TabId) => {
    setTab(next);
    const params = new URLSearchParams(searchParams);
    params.set("tab", next);
    setSearchParams(params, { replace: true });
  };

  if (isLoading) {
    return (
      <div className="flex flex-col gap-6" role="status" aria-label="Loading">
        <span className="sr-only">Loading benchmark…</span>
        <div className="grid grid-cols-2 gap-4">
          <SkeletonKpiTile />
          <SkeletonKpiTile />
        </div>
        <Card title="Model benchmarking" subtitle="Primary metric per task across every compared SLM" icon="chart">
          <SkeletonTable rows={4} colWidths="2fr 1fr 1fr 1fr 1fr" />
        </Card>
        <div className="flex flex-wrap gap-1.5">
          {Array.from({ length: 4 }).map((_, i) => (
            <Skeleton key={i} className="h-8 w-28 rounded-lg" />
          ))}
        </div>
        <Card title="Performance" icon="chart">
          <SkeletonTable rows={4} colWidths="2fr 1fr 1fr 1fr" />
        </Card>
      </div>
    );
  }

  if (isError || !data) {
    return (
      <Card title="Benchmark" icon="chart">
        <QueryError error={error} onRetry={() => void refetch()} title="Benchmark results unavailable" />
      </Card>
    );
  }

  if (!data.available) {
    return (
      <div className="flex flex-col gap-6">
        <Card title="Benchmark" icon="chart">
          <EmptyState
            title="No benchmark study packaged"
            hint="The offline summary (backend/benchmark_summary.json) was not found."
            icon="chart"
          />
        </Card>
        <Card title="Inference runtime" subtitle="Live gateway profile: quantization, context window, decoding" icon="cpu">
          <RuntimePanel cols="grid-cols-2 sm:grid-cols-4" />
        </Card>
        <PromptRegistryCard />
      </div>
    );
  }

  const { tasks, metrics, models, efficiency, optimizations, quality, security, passK, routing } = data;
  const active = TABS.find((t) => t.id === tab) ?? TABS[0];

  return (
    <div className="flex flex-col gap-6 lg:gap-8">
      <PageHeader
        title="Benchmark"
        description="Compare models across performance, efficiency and quality. The routing summary sits up top, the benchmarking matrix is the hero, and the live inference runtime and prompt registry follow in the side rail."
      />

      {/* Routing summary banner. */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <Card
          title="Routing"
          subtitle="Selected model per task — quality-optimal benchmark routing and the deployed CPU profile"
          icon="git-branch"
          className="lg:col-span-12"
        >
          <RoutingPanel routing={routing} />
        </Card>
      </div>

      {/* Hero: benchmarking matrix + detail rail. */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <Card
          title="Model benchmarking"
          subtitle="Primary metric per task across every compared SLM"
          icon="chart"
          className="lg:col-span-8"
        >
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr>
                  <th className={TH}>model</th>
                  {tasks.map((t) => (
                    <th key={t.task} className={`${TH} text-right`}>{t.label}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {models.map((m) => (
                  <Row key={m.id}>
                    <td className="py-2 pr-3">
                      <span className="text-xs font-medium text-slate-100">{m.label}</span>
                      <span className="ml-1.5 font-mono text-[10px] text-slate-400">{m.kind}</span>
                    </td>
                    {tasks.map((t) => {
                      const key = metrics[t.task]?.primary ?? "";
                      const value = m.tasks.find((mt) => mt.task === t.task)?.quality?.[key] ?? null;
                      const best = Math.max(
                        ...models.map(
                          (mm) => mm.tasks.find((mt) => mt.task === t.task)?.quality?.[key] ?? -Infinity,
                        ),
                      );
                      const isBest = value != null && value === best;
                      return (
                        <td
                          key={t.task}
                          className={`py-2 pr-3 text-right tabular-nums ${
                            isBest ? "font-bold text-success" : "text-slate-300"
                          }`}
                        >
                          {pct(value)}
                        </td>
                      );
                    })}
                  </Row>
                ))}
              </tbody>
            </table>
          </div>
        </Card>

        <div className="flex min-w-0 flex-col gap-6 lg:col-span-4">
          <Card title="Inference runtime" subtitle="Live gateway profile: quantization, context window, decoding" icon="cpu">
            <RuntimePanel />
          </Card>
          <PromptRegistryCard />
        </div>
      </div>

      {/* Detail tabs — one dimension at a time keeps the screen focused. */}
      <Tabs
        value={tab}
        onChange={(id) => selectTab(id as TabId)}
        tabs={TABS.map((t) => ({ id: t.id, label: t.label, icon: t.icon }))}
      />

      <Card title={active.title} subtitle={active.subtitle} icon={active.icon}>
        {tab === "performance" && <PerformancePanel models={models} passK={passK} quality={quality} />}
        {tab === "efficiency" && <EfficiencyPanel efficiency={efficiency} />}
        {tab === "optimisations" && <OptimizationComparisons optimizations={optimizations} />}
        {tab === "quality" && <QualityPanel quality={quality} />}
        {tab === "safety" && <SecurityPanel security={security} />}
      </Card>
    </div>
  );
}
