import { useEffect } from "react";
import type { ReactNode } from "react";
import { Icon } from "./Icon";

export function Modal({
  open,
  title,
  onClose,
  children,
  footer,
  wide,
}: {
  open: boolean;
  title: ReactNode;
  onClose: () => void;
  children?: ReactNode;
  footer?: ReactNode;
  wide?: boolean;
}) {
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  if (!open) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex animate-fade-in items-center justify-center bg-black/70 backdrop-blur-sm p-6"
      onClick={onClose}
    >
      <div
        className={`flex max-h-[85vh] w-full ${wide ? "max-w-3xl" : "max-w-lg"} animate-scale-in flex-col rounded-[14px] border border-line bg-surface shadow-pop`}
        onClick={(e) => e.stopPropagation()}
      >
        <header className="flex items-center justify-between gap-3 border-b border-line px-5 py-3.5">
          <h3 className="text-sm font-semibold tracking-tight text-slate-100">{title}</h3>
          <button
            aria-label="Close"
            className="flex h-7 w-7 items-center justify-center rounded-lg text-slate-500 hover:bg-hover hover:text-slate-200"
            onClick={onClose}
          >
            <Icon name="x" size={16} />
          </button>
        </header>
        <div className="min-h-0 flex-1 overflow-auto p-5">{children}</div>
        {footer && (
          <footer className="flex items-center justify-end gap-2 rounded-b-[14px] border-t border-line bg-raised/60 px-5 py-3.5">
            {footer}
          </footer>
        )}
      </div>
    </div>
  );
}
