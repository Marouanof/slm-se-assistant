import { useEffect, useRef, useState } from "react";
import type { KeyboardEvent as ReactKeyboardEvent } from "react";
import { Button } from "../components/Button";
import { Card } from "../components/Card";
import { CodeBlock } from "../components/CodeBlock";
import { EmptyState } from "../components/EmptyState";
import { ErrorState, QueryError } from "../components/ErrorState";
import { Icon } from "../components/Icon";
import { Skeleton, SkeletonChatBubble, SkeletonChip, SkeletonText } from "../components/Skeleton";
import { useToast } from "../components/Toast";
import { useAgentHistory, useAgents, useRepos } from "../api/queries";
import { ApiError, apiDelete, apiPost, devFail, streamPost } from "../api/client";
import { useActiveRepo } from "../lib/useActiveRepo";
import { useAppStore } from "../store/useAppStore";

interface Msg {
  role: "user" | "agent";
  content: string;
  model?: string;
}

/** `slm-qwen15-sft-v3:q4_k_m` -> `qwen15-sft-v3` for compact agent chips. */
function shortModel(model: string): string {
  return model.replace(/^slm-/, "").replace(/:q4_k_m$/i, "");
}

const SLASH: Record<string, string> = {
  "/review": "Review this PR for issues:",
  "/fix": "Propose a fix for:",
  "/test": "Generate tests for:",
};

/** Render prose as text and fenced blocks as code, instead of code-ifying all. */
function AgentMessage({ content }: { content: string }) {
  const parts = content.split(/```(?:[a-zA-Z0-9_-]*)\n?/);
  return (
    <div className="flex flex-col gap-2">
      {parts.map((part, i) =>
        i % 2 === 1 ? (
          <CodeBlock key={i} code={part.replace(/\n$/, "")} />
        ) : part.trim() ? (
          <p key={i} className="whitespace-pre-wrap text-sm leading-relaxed text-slate-800 dark:text-slate-200">
            {part}
          </p>
        ) : null,
      )}
    </div>
  );
}

function TypingDots() {
  return (
    <span className="flex items-center gap-1 py-1">
      {[0, 1, 2].map((i) => (
        <span
          key={i}
          className="h-1.5 w-1.5 animate-pulse rounded-full bg-slate-400"
          style={{ animationDelay: `${i * 150}ms` }}
        />
      ))}
    </span>
  );
}

export default function Agents() {
  const agentsQuery = useAgents();
  const agents = agentsQuery.data;
  const { selectedAgent, setSelectedAgent } = useAppStore();
  const repo = useActiveRepo();
  const repoName = repo?.fullName ?? "";
  const [threads, setThreads] = useState<Record<string, Msg[]>>({});
  const [input, setInput] = useState("");
  const [streaming, setStreaming] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const toast = useToast();
  const abortRef = useRef<AbortController | null>(null);
  const lastSent = useRef<string | null>(null);

  // Abort any in-flight stream when the screen unmounts.
  useEffect(() => () => abortRef.current?.abort(), []);

  const active = selectedAgent ?? agents?.[0]?.id ?? null;
  const agent = agents?.find((a) => a.id === active);

  // Threads are keyed by agent+repo. Until the repo list has loaded the
  // thread identity is unsettled (repoName is still ""), so history/sending
  // waits for it — otherwise a fast first message lands in a "no-repo"
  // thread and the conversation appears to vanish on reload.
  const { data: repos } = useRepos();
  const repoSettled = repos !== undefined;
  const threadKey = active && repoSettled ? `${active}:${repoName || "no-repo"}` : "";
  const messages = threadKey ? (threads[threadKey] ?? []) : [];

  // Persisted server-side history for this thread. Seeded into local state
  // exactly once per thread (never overwriting live messages).
  const historyQuery = useAgentHistory(active, threadKey);
  // True while history is loading or thread identity hasn't settled yet
  // (repo/agent lists pending) — suppresses the false "No messages yet" flash.
  const showHistorySkeleton = !messages.length && (!threadKey || historyQuery.isPending);
  const seededThreads = useRef<Set<string>>(new Set());
  useEffect(() => {
    const data = historyQuery.data;
    if (!threadKey || !data || seededThreads.current.has(threadKey)) return;
    seededThreads.current.add(threadKey);
    if (!data.messages.length) return;
    const mapped: Msg[] = data.messages.map((m) => ({
      role: m.role === "assistant" ? "agent" : "user",
      content: m.content,
      model: m.model || undefined,
    }));
    setThreads((prev) => (prev[threadKey]?.length ? prev : { ...prev, [threadKey]: mapped }));
  }, [threadKey, historyQuery.data]);

  // Roving keyboard navigation for the agent list (↑ ↓ · ⏎).
  const [agentCursor, setAgentCursor] = useState(0);
  const agentRefs = useRef<Map<string, HTMLButtonElement>>(new Map());
  const registerAgentRef = (id: string, el: HTMLButtonElement | null) => {
    if (el) agentRefs.current.set(id, el);
    else agentRefs.current.delete(id);
  };
  useEffect(() => {
    const i = (agents ?? []).findIndex((a) => a.id === active);
    if (i >= 0) setAgentCursor(i);
  }, [active, agents]);
  useEffect(() => {
    const id = agents?.[agentCursor]?.id;
    if (id) agentRefs.current.get(id)?.scrollIntoView({ block: "nearest" });
  }, [agentCursor, agents]);
  const onAgentKeyDown = (e: ReactKeyboardEvent) => {
    if (!agents?.length) return;
    if (e.key === "ArrowDown") {
      e.preventDefault();
      setAgentCursor((c) => Math.min(agents.length - 1, c + 1));
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setAgentCursor((c) => Math.max(0, c - 1));
    } else if (e.key === "Enter") {
      e.preventDefault();
      const a = agents[agentCursor];
      if (a) setSelectedAgent(a.id);
    }
  };

  const appendToLast = (id: string, text: string) => {
    setThreads((prev) => {
      const list = prev[id] ?? [];
      const last = list[list.length - 1];
      if (last && last.role === "agent") {
        const copy = [...list];
        copy[copy.length - 1] = { ...last, content: last.content + text };
        return { ...prev, [id]: copy };
      }
      return { ...prev, [id]: [...list, { role: "agent", content: text }] };
    });
  };

  const toApiError = (err: unknown): ApiError =>
    err instanceof ApiError
      ? err
      : new ApiError(err instanceof Error ? err.message : String(err), "INTERNAL", 0);

  const appendStopped = (id: string) => {
    setThreads((prev) => {
      const list = prev[id] ?? [];
      const last = list[list.length - 1];
      if (!last || last.role !== "agent" || last.content.includes("[stopped]")) return prev;
      const copy = [...list];
      copy[copy.length - 1] = {
        ...last,
        content: last.content ? `${last.content}\n[stopped]` : "[stopped]",
      };
      return { ...prev, [id]: copy };
    });
  };

  const setLastModel = (id: string, model: string) => {
    setThreads((prev) => {
      const list = prev[id] ?? [];
      const last = list[list.length - 1];
      if (!last || last.role !== "agent") return prev;
      const copy = [...list];
      copy[copy.length - 1] = { ...last, model };
      return { ...prev, [id]: copy };
    });
  };

  const stream = (agentId: string, key: string, history: Msg[], controller: AbortController) =>
    streamPost(
      `/api/agents/${agentId}/chat`,
      {
        threadId: key,
        messages: history.map((m) => ({ role: m.role === "agent" ? "assistant" : "user", content: m.content })),
        repo: repoName || undefined,
        fail: devFail() ?? undefined,
      },
      (ev) => {
        if (ev === "[DONE]") return;
        const e = ev as {
          delta?: string;
          blocked?: boolean;
          stopped?: boolean;
          threats?: unknown;
          model?: string;
        };
        if (e?.delta) appendToLast(key, e.delta);
        if (e?.blocked) appendToLast(key, `\n[blocked by input filter: ${JSON.stringify(e.threats)}]`);
        if (e?.stopped) appendStopped(key);
        if (e?.model) setLastModel(key, e.model);
      },
      controller.signal,
    );

  // Agents never start on their own: opening this screen or switching agents
  // only aborts whatever was streaming (nothing auto-sends). A run starts
  // exclusively when the user sends a message.
  useEffect(() => {
    abortRef.current?.abort();
    abortRef.current = null;
    setStreaming(false);
    setError(null);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [active, threadKey]);

  async function send(raw: string) {
    if (!active || !threadKey || streaming) return;
    let text = raw.trim();
    if (!text) return;
    for (const [cmd, prefix] of Object.entries(SLASH)) {
      if (text.startsWith(cmd)) text = `${prefix} ${text.slice(cmd.length).trim()}`;
    }
    lastSent.current = raw.trim();
    const key = threadKey;
    const history = threads[key] ?? [];
    const next = [...history, { role: "user" as const, content: text }];
    setThreads((prev) => ({ ...prev, [key]: [...next, { role: "agent", content: "" }] }));
    setInput("");
    setStreaming(true);
    setError(null);
    const controller = new AbortController();
    abortRef.current = controller;
    try {
      await stream(active, key, next, controller);
    } catch (err) {
      if (controller.signal.aborted) appendStopped(key);
      else setError(toApiError(err));
    } finally {
      setStreaming(false);
    }
  }

  async function stopStreaming() {
    if (!active) return;
    const id = active;
    abortRef.current?.abort();
    setStreaming(false);
    try {
      await apiPost(`/api/agents/${id}/stop`, { threadId: threadKey });
    } catch {
      /* run may have just finished; the abort already closed the stream */
    }
    toast("Agent stopped", "success");
  }

  function retry() {
    setError(null);
    if (lastSent.current) send(lastSent.current);
  }

  function newThread() {
    abortRef.current?.abort();
    abortRef.current = null;
    setStreaming(false);
    setError(null);
    lastSent.current = null;
    setInput("");
    if (active && threadKey) {
      // Clear the persisted server-side history for this thread too, so a
      // reload doesn't resurrect the conversation just discarded.
      apiDelete(`/api/agents/${active}/history?threadId=${encodeURIComponent(threadKey)}`).catch(() => {});
      setThreads((prev) => ({ ...prev, [threadKey]: [] }));
    }
  }

  async function copy(text: string) {
    try {
      await navigator.clipboard.writeText(text);
      toast("Copied to clipboard", "success");
    } catch {
      toast("Copy failed", "error");
    }
  }

  return (
    <div className="grid h-full grid-cols-4 gap-4">
      <div className="col-span-1 flex flex-col gap-4">
        <Card
          title="Agents"
          icon="bot"
          actions={<span className="text-[10px] uppercase tracking-[0.12em] text-slate-400 dark:text-slate-500">↑↓ · ⏎</span>}
        >
          {agentsQuery.isError ? (
            <QueryError error={agentsQuery.error} onRetry={() => void agentsQuery.refetch()} title="Couldn't load agents" />
          ) : (
            agents == null && (
              <div className="flex flex-col gap-1" role="status" aria-label="Loading">
                <span className="sr-only">Loading…</span>
                {Array.from({ length: 4 }).map((_, i) => (
                  <div key={i} className="flex items-center gap-2.5 px-3 py-2">
                    <Skeleton className="h-5 w-5 shrink-0 rounded" />
                    <Skeleton className="h-4 w-28" />
                    <Skeleton className="ml-auto h-3 w-12" />
                  </div>
                ))}
              </div>
            )
          )}
          <div
            className="rounded-lg outline-none focus-visible:ring-2 focus-visible:ring-slate-500/40"
            tabIndex={0}
            onKeyDown={onAgentKeyDown}
          >
            <ul className={`flex flex-col gap-1 ${agents == null ? "hidden" : ""}`}>
              {(agents ?? []).map((a, i) => (
                <li key={a.id}>
                  <button
                    ref={(el) => registerAgentRef(a.id, el)}
                    className={`flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-left text-sm font-medium ${
                      active === a.id
                        ? "bg-slate-900 text-white dark:bg-slate-100 dark:text-slate-900"
                        : "text-slate-600 hover:bg-slate-100 hover:text-slate-900 dark:text-slate-300 dark:hover:bg-slate-800 dark:hover:text-slate-100"
                    } ${agentCursor === i && active !== a.id ? "ring-2 ring-slate-300" : ""}`}
                    onClick={() => setSelectedAgent(a.id)}
                  >
                    <Icon name="bot" size={15} className={active === a.id ? "text-white dark:text-slate-900" : "text-slate-400 dark:text-slate-500"} />
                    <span className="truncate">{a.name}</span>
                    {a.model && (
                      <span
                        title={`${a.task ?? ""} · ${a.model}`}
                        className={`ml-auto shrink-0 font-mono text-[10px] ${
                          active === a.id ? "text-white/70 dark:text-slate-600" : "text-slate-400 dark:text-slate-500"
                        }`}
                      >
                        {shortModel(a.model)}
                      </span>
                    )}
                  </button>
                </li>
              ))}
            </ul>
          </div>
        </Card>
        <Card title="MCP tools" subtitle={agent?.name} icon="layers">
          <div className="flex flex-wrap gap-1.5">
            {agents == null &&
              Array.from({ length: 4 }).map((_, i) => <SkeletonChip key={i} className="h-6 w-24" />)}
            {agent?.tools.map((t) => (
              <span
                key={t}
                className="rounded-md border border-slate-200 bg-slate-50 px-2 py-0.5 font-mono text-[10px] text-slate-600 dark:border-slate-800 dark:bg-slate-950 dark:text-slate-300"
              >
                {t}
              </span>
            ))}
          </div>
        </Card>
        <Card title="Repository context" icon="git-branch">
          {!repoSettled ? (
            <SkeletonText lines={2} />
          ) : (
          <p className="text-xs text-slate-600 dark:text-slate-300">
            {repoName ? (
              <>
                Chat is grounded in <span className="font-mono text-[11px] text-slate-800 dark:text-slate-200">{repoName}</span>.
                File paths you mention are fetched from GitHub and included in the prompt.
              </>
            ) : (
              "No repository connected yet — connect GitHub from the Dashboard to ground chat in real files."
            )}
          </p>
          )}
        </Card>
      </div>

      <Card
        title={agent?.name ?? "Chat"}
        subtitle={
          agent?.model ? (
            <span className="font-mono text-[11px]">
              {agent.task} · {agent.model}
            </span>
          ) : undefined
        }
        className="col-span-3 flex h-full flex-col"
        bodyClassName="flex min-h-0 flex-1 flex-col"
        icon="terminal"
      >
        <div className="flex min-h-0 flex-1 flex-col gap-3 overflow-y-auto pr-1">
          {messages.length === 0 &&
            (historyQuery.isError && threadKey ? (
              <QueryError error={historyQuery.error} onRetry={() => void historyQuery.refetch()} title="Couldn't load chat history" />
            ) : showHistorySkeleton ? (
              <div className="flex flex-col gap-3" role="status" aria-label="Loading">
                <span className="sr-only">Loading conversation…</span>
                <SkeletonChatBubble side="right" />
                <SkeletonChatBubble side="left" />
                <SkeletonChatBubble side="left" />
              </div>
            ) : (
              <div className="flex flex-1 items-center justify-center">
                <EmptyState
                  title="No messages yet"
                  hint={repoName ? `Ask the agent about ${repoName}.` : "Connect a repository to review real code."}
                  icon="bot"
                />
              </div>
            ))}
          {messages.map((m, i) =>
            m.role === "user" ? (
              <div
                key={i}
                className="ml-auto max-w-[80%] rounded-xl rounded-br-md bg-slate-900 px-3.5 py-2 text-sm text-white dark:bg-slate-100 dark:text-slate-900"
              >
                {m.content}
              </div>
            ) : (
              <div
                key={i}
                className="mr-auto max-w-[85%] rounded-xl rounded-bl-md border border-slate-200 bg-slate-50 px-3.5 py-2 dark:border-slate-800 dark:bg-slate-950"
              >
                {m.content ? <AgentMessage content={m.content} /> : <TypingDots />}
                {m.content && (
                  <div className="mt-2 flex gap-2">
                    <Button size="xs" variant="ghost" uppercase icon="copy" onClick={() => copy(m.content)}>
                      Copy
                    </Button>
                  </div>
                )}
                {m.model && (
                  <p className="mt-1.5 font-mono text-[10px] text-slate-400 dark:text-slate-500">{m.model}</p>
                )}
              </div>
            ),
          )}
        </div>
        {error && (
          <div className="mt-3">
            <ErrorState error={error} onRetry={retry} onNewThread={newThread} />
          </div>
        )}
        <form
          className="mt-3 flex gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            send(input);
          }}
        >
          <div className="relative flex-1">
            <Icon
              name="terminal"
              size={15}
              className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-slate-400 dark:text-slate-500"
            />
            <input
              className="w-full rounded-lg border border-slate-200 bg-white py-2 pl-9 pr-3 text-sm text-slate-800 placeholder:text-slate-400 focus:border-slate-900 disabled:bg-slate-100 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-200 dark:placeholder:text-slate-500 dark:disabled:bg-slate-800 dark:focus:border-slate-100"
              placeholder="Message the agent… (/review, /fix, /test)"
              value={input}
              disabled={streaming || !repoSettled}
              onChange={(e) => setInput(e.target.value)}
            />
          </div>
          {streaming ? (
            <Button type="button" variant="danger" size="md" icon="x" onClick={stopStreaming}>
              Stop
            </Button>
          ) : (
            <>
              {messages.length > 0 && (
                <Button type="button" variant="ghost" size="md" icon="plus" onClick={newThread}>
                  New
                </Button>
              )}
              <Button type="submit" variant="primary" size="md" icon="play">
                Send
              </Button>
            </>
          )}
        </form>
      </Card>
    </div>
  );
}
