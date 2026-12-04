import type { AskResult, CompanySummary, Job, StatusCount, Usage } from "./types";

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
  const detail = typeof body.detail === "string" ? body.detail : response.statusText;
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

export const api = {
  ask: (question: string) => post<AskResult>("/ask", { question }),
  usage: () => request<Usage>("/usage"),
  summary: () => request<StatusCount[]>("/documents/summary"),
  companies: () => request<CompanySummary[]>("/companies"),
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
