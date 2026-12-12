import { useState } from "react";
import type { ReactNode } from "react";
import { Icon } from "./Icon";

export function CodeBlock({ code, language = "python" }: { code: string; language?: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <div className="my-2 overflow-hidden rounded-xl border border-slate-800 bg-slate-900 shadow-sm">
      <div className="flex items-center justify-between border-b border-white/5 bg-white/[0.03] px-3 py-1.5">
        <span className="flex items-center gap-1.5 text-[10px] uppercase tracking-[0.14em] text-slate-400">
          <Icon name="file-code" size={12} />
          {language}
        </span>
        <button
          className="flex items-center gap-1 rounded-md px-2 py-0.5 text-[10px] font-semibold text-slate-300 hover:bg-white/10"
          onClick={() => {
            navigator.clipboard?.writeText(code);
            setCopied(true);
            setTimeout(() => setCopied(false), 1200);
          }}
        >
          <Icon name={copied ? "check" : "copy"} size={11} />
          {copied ? "COPIED" : "COPY"}
        </button>
      </div>
      <pre className="overflow-x-auto p-3.5 text-xs leading-relaxed text-slate-100">
        <code>{code}</code>
      </pre>
    </div>
  );
}

export function Prose({ children }: { children: ReactNode }) {
  return <div className="whitespace-pre-wrap text-sm leading-relaxed text-slate-800 dark:text-slate-200">{children}</div>;
}
