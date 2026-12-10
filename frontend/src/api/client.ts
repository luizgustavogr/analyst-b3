import { getLang } from "../i18n";
import { readAdminToken } from "../lib/adminToken";
import type {
  AskResult,
  MacroEvents,
  MarketNetwork,
  CompanyImpact,
  CompanySummary,
  DataSources,
  ForumPage,
  ForumReply,
  ForumTopic,
  Job,
  NewTopic,
  StatusCount,
  Usage,
} from "./types";

// Same origin: nginx (production) or the Vite dev server forward /api to FastAPI,
// so the API needs no CORS.
export const API = "/api";

export class ApiError extends Error {
  readonly status: number;
  readonly retryAfter: number | null;

  constructor(status: number, detail: string, retryAfter: number | null = null) {
    super(detail);
    this.status = status;
    this.retryAfter = retryAfter;
  }
}

/** The ApiError for a failed response: FastAPI's detail and Retry-After, when present
 * (nginx's own 429 for bursts is an HTML page with neither). */
export async function apiError(response: Response): Promise<ApiError> {
  const body = await response.json().catch(() => ({}));
  const detail =
    typeof body.detail === "string"
      ? body.detail
      : // 422 from FastAPI: a list of field errors; the first one, without pydantic's prefix.
        Array.isArray(body.detail) && typeof body.detail[0]?.msg === "string"
        ? body.detail[0].msg.replace(/^Value error, /, "")
        : response.statusText;
  const retryAfter = Number(response.headers.get("Retry-After")) || null;
  return new ApiError(response.status, detail, retryAfter);
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API}${path}`, init);
  if (!response.ok) throw await apiError(response);
  return response.json() as Promise<T>;
}

function post<T>(path: string, body: unknown, adminToken?: string): Promise<T> {
  return request<T>(path, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...(adminToken ? { "X-Admin-Token": adminToken } : {}),
    },
    body: JSON.stringify(body),
  });
}

/** Forum calls carry the admin token when there is one: staff replies, moderation. */
function forumHeaders(): Record<string, string> {
  const token = readAdminToken();
  return token ? { "X-Admin-Token": token } : {};
}

function send<T>(method: string, path: string, body?: unknown): Promise<T> {
  return request<T>(path, {
    method,
    headers: { "Content-Type": "application/json", ...forumHeaders() },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
}

export const forum = {
  topics: (ticker: string | null, offset = 0) => {
    const query = new URLSearchParams({ offset: String(offset), limit: "20" });
    if (ticker) query.set("ticker", ticker);
    return request<ForumPage>(`/forum/topics?${query}`, { headers: forumHeaders() });
  },
  topic: (id: number) => request<ForumTopic>(`/forum/topics/${id}`, { headers: forumHeaders() }),
  createTopic: (topic: NewTopic) => send<ForumTopic>("POST", "/forum/topics", topic),
  reply: (id: number, body: string, nickname: string) =>
    send<ForumReply>("POST", `/forum/topics/${id}/replies`, { body, nickname }),
  report: (kind: "topics" | "replies", id: number) =>
    send<{ hidden: boolean }>("POST", `/forum/${kind}/${id}/report`),
  moderate: (kind: "topics" | "replies", id: number, hidden: boolean) =>
    send<unknown>("PATCH", `/forum/${kind}/${id}`, { hidden }),
  markSolution: (id: number, replyId: number | null) =>
    send<ForumTopic>("PUT", `/forum/topics/${id}/solution`, { reply_id: replyId }),
};

export const api = {
  // Answers come in the interface language; the filings searched stay in Portuguese.
  ask: (question: string) => post<AskResult>("/ask", { question, language: getLang() }),
  usage: () => request<Usage>("/usage"),
  summary: () => request<StatusCount[]>("/documents/summary"),
  sources: () => request<DataSources>("/sources"),
  companies: () => request<CompanySummary[]>("/companies"),
  network: () => request<MarketNetwork>("/network"),
  events: () => request<MacroEvents>("/events"),
  impact: (ticker: string) => request<CompanyImpact>(`/impact/${encodeURIComponent(ticker)}`),
  /** With the admin token, failed jobs also carry their error detail. */
  jobs: (token?: string) =>
    request<Job[]>("/jobs?limit=10", token ? { headers: { "X-Admin-Token": token } } : undefined),
  ingest: (years: number[], token: string) =>
    post<{ job_id: string }>("/ingest", { years }, token),
  retryFailed: (token: string) =>
    post<{ retried: number; not_retryable: number }>("/documents/retry-failed", {}, token),
};

/** Link that opens our stored PDF in the browser, at the first cited page. */
export function pdfUrl(documentId: number, pages: string): string {
  const firstPage = pages.split("-")[0];
  return `${API}/documents/${documentId}/pdf#page=${firstPage}`;
}
