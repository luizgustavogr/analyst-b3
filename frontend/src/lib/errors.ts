import { ApiError } from "../api/client";
import { pick } from "../i18n";
import { common } from "../i18n/common";

/** What to tell the user for each API failure, in the interface language. */
export function errorText(error: unknown, limitOf?: string): string {
  const t = pick(common).errors;
  if (error instanceof ApiError) {
    // 429 for questions has three sources, all "too many questions": nginx (a burst
    // from this IP), the API's per-client daily limit, or the shared Gemini quota.
    // The forum passes its own noun ("posts").
    if (error.status === 429) return `${t.limit(limitOf ?? t.questions)}${waitText(error.retryAfter)}`;
    if (error.status === 401 || error.status === 403 || error.status === 503 || error.status === 502) {
      return t[error.status];
    }
    return error.message;
  }
  return t.offline;
}

function waitText(seconds: number | null): string {
  const t = pick(common).errors;
  if (!seconds) return t.tryAgain;
  const minutes = Math.ceil(seconds / 60);
  if (minutes < 60) return t.tryIn(minutes, "min");
  return t.tryIn(Math.ceil(minutes / 60), "h");
}
