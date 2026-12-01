import { useState } from "react";
import type { ReactNode } from "react";

export function CodeBlock({ code, language = "python" }: { code: string; language?: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <div className="my-2 overflow-hidden rounded-lg border border-neutral-200 bg-neutral-900">
      <div className="flex items-center justify-between border-b border-neutral-800 px-3 py-1.5">
        <span className="text-[10px] uppercase tracking-[0.16em] text-neutral-400">{language}</span>
        <button
          className="rounded-md px-2 py-0.5 text-[10px] text-neutral-300 hover:bg-neutral-800"
          onClick={() => {
            navigator.clipboard?.writeText(code);
            setCopied(true);
            setTimeout(() => setCopied(false), 1200);
          }}
        >
          {copied ? "COPIED" : "COPY"}
        </button>
      </div>
      <pre className="overflow-x-auto p-3 text-xs leading-relaxed text-neutral-100">
        <code>{code}</code>
      </pre>
    </div>
  );
}

export function Prose({ children }: { children: ReactNode }) {
  return <div className="whitespace-pre-wrap text-sm leading-relaxed text-neutral-800">{children}</div>;
}
