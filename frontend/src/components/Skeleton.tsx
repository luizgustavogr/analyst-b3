/** Grey blocks in the shape of what's coming, so the page doesn't jump when it arrives. */
export function Bone({ className = "" }: { className?: string }) {
  return <span aria-hidden className={`skeleton block ${className}`} />;
}

export function AnswerSkeleton({ label, sources = 2 }: { label: string; sources?: number }) {
  return (
    <section className="space-y-6" aria-busy="true">
      <div className="card border-t-2 border-t-accent p-6">
        <div className="mb-4 flex items-center justify-between">
          <Bone className="h-5 w-20" />
          <span className="flex items-center gap-2 text-xs text-muted" aria-live="polite">
            <span className="spinner" />
            {label}
          </span>
        </div>
        <div className="space-y-2.5">
          <Bone className="h-4 w-full" />
          <Bone className="h-4 w-[92%]" />
          <Bone className="h-4 w-[64%]" />
        </div>
      </div>
      <div className="grid gap-3 sm:grid-cols-2">
        {Array.from({ length: sources }, (_, i) => (
          <div key={i} className="card space-y-3 p-4">
            <Bone className="h-3.5 w-1/2" />
            <Bone className="h-7 w-2/3" />
            <Bone className="h-3 w-5/6" />
          </div>
        ))}
      </div>
    </section>
  );
}
