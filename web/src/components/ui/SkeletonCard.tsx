export function SkeletonCard({ rows = 3 }: { rows?: number }) {
  return (
    <div className="paper-slip p-5 md:p-6" aria-busy="true" aria-label="Loading content">
      <div className="mb-4 h-6 w-48 animate-pulse rounded bg-[var(--color-paper-muted)]" />
      <div className="flex flex-col gap-3">
        {Array.from({ length: rows }).map((_, idx) => (
          <div
            key={idx}
            className="flex items-center justify-between gap-4 rounded-[6px] border border-[var(--color-border-hairline)] p-3"
          >
            <div className="flex items-center gap-3">
              <div className="h-5 w-5 animate-pulse rounded bg-[var(--color-paper-muted)]" />
              <div className="h-4 w-56 animate-pulse rounded bg-[var(--color-paper-muted)]" />
            </div>
            <div className="h-5 w-16 animate-pulse rounded bg-[var(--color-paper-muted)]" />
          </div>
        ))}
      </div>
    </div>
  );
}
