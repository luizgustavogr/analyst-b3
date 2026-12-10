import { errorText } from "../lib/errors";

/** limitOf: what a 429 ran out of (questions by default; the forum passes its word for posts). */
export function ErrorMessage({ error, limitOf }: { error: unknown; limitOf?: string }) {
  return (
    <div
      role="alert"
      className="enter flex gap-3 border border-danger/25 border-l-2 border-l-danger bg-danger-soft p-4 text-sm text-danger"
    >
      <svg viewBox="0 0 24 24" className="mt-0.5 size-4 shrink-0" fill="none" stroke="currentColor" strokeWidth={2} aria-hidden>
        <path d="M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18Zm0 5v5m0 3h.01" strokeLinecap="round" />
      </svg>
      {errorText(error, limitOf)}
    </div>
  );
}
