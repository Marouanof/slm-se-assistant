import { useMemo } from "react";
import { useLocation } from "react-router-dom";
import Editor from "@monaco-editor/react";
import { Card } from "../components/Card";
import { Pill } from "../components/Pill";
import { usePulls, useRepos } from "../api/queries";
import { apiGet, sseUrl } from "../api/client";
import { useQuery } from "@tanstack/react-query";
import { useAppStore } from "../store/useAppStore";
import { useSSE } from "../lib/sse";
import type { Finding } from "../api/types";

interface TreeNode {
  name: string;
  type: "dir" | "file";
  path?: string;
  children?: TreeNode[];
}

function Tree({ node, depth = 0 }: { node: TreeNode; depth?: number }) {
  const { selectedFile, setSelectedFile } = useAppStore();
  if (node.type === "file") {
    const active = selectedFile === node.path;
    return (
      <button
        className={`block w-full truncate rounded-md px-2 py-1 text-left text-xs ${
          active ? "bg-neutral-900 text-white" : "text-neutral-600 hover:bg-neutral-100"
        }`}
        style={{ paddingLeft: 8 + depth * 12 }}
        onClick={() => setSelectedFile(node.path ?? null)}
      >
        {node.name}
      </button>
    );
  }
  return (
    <div>
      <div className="px-2 py-1 text-xs text-neutral-400" style={{ paddingLeft: 8 + depth * 12 }}>
        {node.name}
      </div>
      {node.children?.map((c) => (
        <Tree key={c.name + depth} node={c} depth={depth + 1} />
      ))}
    </div>
  );
}

export default function CodeAnalysis() {
  const location = useLocation();
  const prState = (location.state as { pr?: string } | null)?.pr ?? "#142";
  const { selectedFile } = useAppStore();
  const { data: repos } = useRepos();
  const repoId = repos?.[0]?.id ?? 1;

  const { data: tree } = useQuery({
    queryKey: ["tree", repoId],
    queryFn: () => apiGet<TreeNode>(`/api/repos/${repoId}/tree?ref=main`),
  });
  const { data: pulls } = usePulls(repoId, 5);
  const { events: findings } = useSSE(sseUrl(`/api/analyze/stream?pr=142`));

  const fileContent = useQuery({
    queryKey: ["file", repoId, selectedFile],
    queryFn: () => apiGet<{ path: string; content: string }>(`/api/repos/${repoId}/files/${selectedFile}`),
    enabled: !!selectedFile,
  });

  const findingList = useMemo(
    () => (findings as Array<Finding | { done: boolean }>).filter((f) => "severity" in (f as Finding)) as Finding[],
    [findings],
  );

  return (
    <div className="grid h-full grid-cols-4 gap-4">
      <Card title="Files" subtitle={prState} className="col-span-1 overflow-auto">
        {tree && <Tree node={tree} />}
      </Card>

      <Card title="Diff / code" subtitle={selectedFile ?? "select a file"} className="col-span-2 overflow-hidden">
        <div className="h-[520px] overflow-hidden rounded-lg border border-neutral-200">
          <Editor
            height="100%"
            defaultLanguage="python"
            value={fileContent.data?.content ?? "// select a file from the tree"}
            options={{ readOnly: true, minimap: { enabled: false }, fontSize: 12, scrollBeyondLastLine: false }}
          />
        </div>
      </Card>

      <Card title="AI review" subtitle={`${findingList.length} findings`} className="col-span-1 overflow-auto">
        <ul className="flex flex-col gap-3">
          {findingList.map((f) => (
            <li key={f.id} className="rounded-lg border border-neutral-200 p-3">
              <div className="flex items-center justify-between">
                <span className="text-xs font-semibold">{f.id}</span>
                <Pill label={f.severity} tone={f.severity} />
              </div>
              <p className="mt-1 text-xs text-neutral-700">{f.message}</p>
              <p className="mt-1 text-[10px] text-neutral-400">
                {f.path}:{f.line} · {f.category}
              </p>
            </li>
          ))}
          {!findingList.length && <li className="text-xs text-neutral-400">AI reviewing…</li>}
        </ul>
        <div className="mt-4 border-t border-neutral-100 pt-3">
          <div className="text-[10px] uppercase tracking-[0.16em] text-neutral-500">Open PRs</div>
          <ul className="mt-2 flex flex-col gap-1">
            {(pulls ?? []).map((p) => (
              <li key={p.id} className="flex items-center justify-between text-xs">
                <span className="truncate">
                  #{p.number} {p.title}
                </span>
                <Pill label={p.severity} tone={p.severity} />
              </li>
            ))}
          </ul>
        </div>
      </Card>
    </div>
  );
}
