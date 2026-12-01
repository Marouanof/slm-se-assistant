import { useEffect, useRef, useState } from "react";
import { Card } from "../components/Card";
import { CodeBlock } from "../components/CodeBlock";
import { EmptyState } from "../components/EmptyState";
import { SkeletonRows } from "../components/Skeleton";
import { useToast } from "../components/Toast";
import { useAgents } from "../api/queries";
import { apiPost, streamPost } from "../api/client";
import { useAppStore } from "../store/useAppStore";

interface Msg {
  role: "user" | "agent";
  content: string;
}

const SLASH: Record<string, string> = {
  "/review": "Review this PR for issues:",
  "/fix": "Propose a fix for:",
  "/test": "Generate tests for:",
};

// The chat has no PR context, so APPLY targets the demo file; the backend
// resolves it against the most recent open finding.
const DEFAULT_TARGET = "src/api/users.py";

function TypingDots() {
  return (
    <span className="flex items-center gap-1 py-1">
      {[0, 1, 2].map((i) => (
        <span
          key={i}
          className="h-1.5 w-1.5 animate-pulse rounded-full bg-neutral-400"
          style={{ animationDelay: `${i * 150}ms` }}
        />
      ))}
    </span>
  );
}

export default function Agents() {
  const { data: agents } = useAgents();
  const { selectedAgent, setSelectedAgent } = useAppStore();
  const [threads, setThreads] = useState<Record<string, Msg[]>>({});
  const [input, setInput] = useState("");
  const [streaming, setStreaming] = useState(false);
  const [applying, setApplying] = useState(false);
  const toast = useToast();
  const initialized = useRef<Record<string, boolean>>({});

  const active = selectedAgent ?? agents?.[0]?.id ?? null;
  const agent = agents?.find((a) => a.id === active);
  const messages = threads[active ?? ""] ?? [];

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

  useEffect(() => {
    if (!active || initialized.current[active]) return;
    initialized.current[active] = true;
    setThreads((prev) => ({ ...prev, [active]: [{ role: "agent", content: "" }] }));
    streamPost(`/api/agents/${active}/chat`, { threadId: active, messages: [] }, (ev) => {
      if (ev === "[DONE]") return;
      const e = ev as { delta?: string };
      if (e?.delta) appendToLast(active, e.delta);
    }).catch(() => toast("Agent unreachable", "error"));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [active]);

  async function send(raw: string) {
    if (!active || streaming) return;
    let text = raw.trim();
    if (!text) return;
    for (const [cmd, prefix] of Object.entries(SLASH)) {
      if (text.startsWith(cmd)) text = `${prefix} ${text.slice(cmd.length).trim()}`;
    }
    const history = threads[active] ?? [];
    const next = [...history, { role: "user" as const, content: text }];
    setThreads((prev) => ({ ...prev, [active]: [...next, { role: "agent", content: "" }] }));
    setInput("");
    setStreaming(true);
    try {
      await streamPost(
        `/api/agents/${active}/chat`,
        {
          threadId: active,
          messages: next.map((m) => ({ role: m.role === "agent" ? "assistant" : "user", content: m.content })),
        },
        (ev) => {
          if (ev === "[DONE]") return;
          const e = ev as { delta?: string; blocked?: boolean; threats?: unknown };
          if (e?.delta) appendToLast(active, e.delta);
          if (e?.blocked) appendToLast(active, `\n[blocked by input filter: ${JSON.stringify(e.threats)}]`);
        },
      );
    } catch {
      toast("Stream failed", "error");
    } finally {
      setStreaming(false);
    }
  }

  async function applyFix() {
    if (applying) return;
    setApplying(true);
    try {
      const res = await apiPost<{ sha: string; branch: string }>("/api/fixes/apply", {
        finding_id: "latest",
        target_file: DEFAULT_TARGET,
      });
      toast(`Fix applied to branch ${res.branch}`, "success");
    } catch {
      toast("Failed to apply fix", "error");
    } finally {
      setApplying(false);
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
        <Card title="Agents">
          {agents == null && <SkeletonRows rows={4} />}
          <ul className={`flex flex-col gap-1 ${agents == null ? "hidden" : ""}`}>
            {(agents ?? []).map((a) => (
              <li key={a.id}>
                <button
                  className={`w-full rounded-lg px-3 py-2 text-left text-sm ${
                    active === a.id ? "bg-neutral-900 text-white" : "text-neutral-700 hover:bg-neutral-100"
                  }`}
                  onClick={() => setSelectedAgent(a.id)}
                >
                  {a.name}
                </button>
              </li>
            ))}
          </ul>
        </Card>
        <Card title="MCP tools" subtitle={agent?.name}>
          <div className="flex flex-wrap gap-1">
            {agent?.tools.map((t) => (
              <span key={t} className="rounded-md border border-neutral-200 px-2 py-0.5 text-[10px] text-neutral-600">
                {t}
              </span>
            ))}
          </div>
        </Card>
      </div>

      <Card title={agent?.name ?? "Chat"} className="col-span-3 flex flex-col">
        <div className="flex h-[460px] flex-col gap-3 overflow-auto pr-1">
          {messages.length === 0 && (
            <EmptyState title="No messages yet" hint="Ask the agent to review this PR." />
          )}
          {messages.map((m, i) =>
            m.role === "user" ? (
              <div key={i} className="ml-auto max-w-[80%] rounded-2xl rounded-br-md bg-neutral-900 px-3 py-2 text-sm text-white">
                {m.content}
              </div>
            ) : (
              <div key={i} className="mr-auto max-w-[85%] rounded-2xl rounded-bl-md border border-neutral-200 bg-neutral-50 px-3 py-2">
                {m.content ? (
                  m.content.includes("```") ? (
                    <CodeBlock code={m.content.replace(/```[a-z]*|```/g, "")} />
                  ) : (
                    <p className="whitespace-pre-wrap text-sm text-neutral-800">{m.content}</p>
                  )
                ) : (
                  <TypingDots />
                )}
                {m.content && (
                  <div className="mt-2 flex gap-2">
                    <button
                      className="rounded-md border border-neutral-200 bg-white px-2 py-0.5 text-[10px] font-semibold uppercase tracking-[0.12em] text-neutral-600 hover:bg-neutral-100 disabled:opacity-50"
                      disabled={applying}
                      onClick={applyFix}
                    >
                      Apply
                    </button>
                    <button
                      className="rounded-md border border-neutral-200 bg-white px-2 py-0.5 text-[10px] font-semibold uppercase tracking-[0.12em] text-neutral-600 hover:bg-neutral-100"
                      onClick={() => copy(m.content)}
                    >
                      Copy
                    </button>
                  </div>
                )}
              </div>
            ),
          )}
        </div>
        <form
          className="mt-3 flex gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            send(input);
          }}
        >
          <input
            className="flex-1 rounded-lg border border-neutral-200 px-3 py-2 text-sm disabled:bg-neutral-100"
            placeholder="Message the agent… (/review, /fix, /test)"
            value={input}
            disabled={streaming}
            onChange={(e) => setInput(e.target.value)}
          />
          <button
            type="submit"
            disabled={streaming}
            className="rounded-lg bg-neutral-900 px-4 py-2 text-sm text-white disabled:opacity-50"
          >
            Send
          </button>
        </form>
      </Card>
    </div>
  );
}
