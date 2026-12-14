/** Loading placeholders. `Skeleton` is a single bar; `SkeletonRows` a short list. */
export function Skeleton({ className = "" }: { className?: string }) {
  return (
    <div
      className={`animate-pulse rounded-lg bg-slate-100 dark:bg-slate-800 ${className}`}
    />
  );
}

export function SkeletonRows({ rows = 4, className = "h-8" }: { rows?: number; className?: string }) {
  return (
    <div className="flex flex-col gap-2">
      {Array.from({ length: rows }).map((_, i) => (
        <Skeleton key={i} className={className} />
      ))}
    </div>
  );
}

export function SkeletonChart({ className = "h-48" }: { className?: string }) {
  return <Skeleton className={className} />;
}
