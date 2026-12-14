import { createContext, useCallback, useContext, useState } from "react";
import type { ReactNode } from "react";
import { Icon } from "./Icon";
import type { IconName } from "./Icon";

type Tone = "info" | "success" | "error";
interface ToastItem {
  id: number;
  message: string;
  tone: Tone;
}

const TONES: Record<Tone, { icon: IconName; ring: string; iconCls: string }> = {
  info: { icon: "info", ring: "border-slate-200 dark:border-slate-800", iconCls: "text-slate-500 dark:text-slate-300" },
  success: { icon: "check", ring: "border-emerald-200 dark:border-emerald-500/30", iconCls: "text-emerald-600 dark:text-emerald-400" },
  error: { icon: "alert-triangle", ring: "border-red-200 dark:border-red-500/30", iconCls: "text-danger" },
};

const ToastContext = createContext<(message: string, tone?: Tone) => void>(() => {});

export function useToast() {
  return useContext(ToastContext);
}

export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<ToastItem[]>([]);

  const push = useCallback((message: string, tone: Tone = "info") => {
    const id = Date.now() + Math.random();
    setItems((prev) => [...prev, { id, message, tone }]);
    setTimeout(() => setItems((prev) => prev.filter((t) => t.id !== id)), 3200);
  }, []);

  return (
    <ToastContext.Provider value={push}>
      {children}
      <div className="pointer-events-none fixed bottom-5 right-5 z-50 flex w-80 flex-col gap-2">
        {items.map((t) => {
          const meta = TONES[t.tone];
          return (
            <div
              key={t.id}
              className={`pointer-events-auto flex animate-slide-in-right items-start gap-2.5 rounded-xl border bg-white px-3.5 py-2.5 text-xs text-slate-700 shadow-pop dark:bg-slate-900 dark:text-slate-300 ${meta.ring}`}
            >
              <Icon name={meta.icon} size={15} className={`mt-px shrink-0 ${meta.iconCls}`} />
              <span className="leading-relaxed">{t.message}</span>
            </div>
          );
        })}
      </div>
    </ToastContext.Provider>
  );
}
