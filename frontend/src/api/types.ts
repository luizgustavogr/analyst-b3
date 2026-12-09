// Shapes returned by the FastAPI backend (see backend/app/api/*.py).

export interface FactCitation {
  id: string;
  metric: string;
  value: string;
  period: string;
  source: string;
  derived: boolean;
}

export interface PassageCitation {
  id: string;
  document_id: number;
  source_id: string;
  ticker: string;
  doc_type: string;
  title: string | null;
  reference_date: string;
  pages: string; // "6" or "6-7"
  source_url: string;
}

export interface AskResult {
  question: string;
  answer: string;
  found: boolean;
  grounded: boolean;
  facts: FactCitation[];
  passages: PassageCitation[];
  interpretation: {
    ticker: string | null;
    period: string | null;
    metrics: string[];
    tickers: string[];
  };
  model: string | null;
  input_tokens: number | null;
  output_tokens: number | null;
  elapsed_ms: number;
}

export type CitationKind = "passage" | "fact" | "market" | "impact" | "network" | "path" | "macro" | "calculation";

export interface AgentCitation {
  id: string;
  kind: CitationKind;
  data: Record<string, unknown>;
}

export interface ToolCall {
  tool: string;
  args: Record<string, unknown>;
  result: string;
  ms: number;
}

export interface AgentResult {
  question: string;
  answer: string;
  found: boolean;
  grounded: boolean;
  citations: AgentCitation[];
  tool_calls: ToolCall[];
  llm_calls: number;
  llm_ms: number[];
  input_tokens: number;
  output_tokens: number;
  model: string;
  elapsed_ms: number;
  disclaimers: string[];
}

export type AgentEvent =
  | { type: "step"; tool: string; args: Record<string, unknown> }
  | { type: "tool_result"; tool: string; summary: string }
  | { type: "answering" }
  | { type: "answer"; result: AgentResult }
  | { type: "error"; status: number; detail: string; retry_after?: number };

export interface Usage {
  calls_today: number;
  daily_limit: number;
  calls_last_minute: number;
  minute_limit: number;
  resets_at: string;
}

export type DocumentStatus =
  | "pending"
  | "downloaded"
  | "parsed"
  | "embedded"
  | "failed"
  | "duplicate";

export type PanelStatus = DocumentStatus | "superseded" | "archived";

/** GET /sources: the newest data of each automatic collection. */
export type SourceStatus = "ok" | "late" | "empty";

export interface DataSource {
  id: string;
  name: string;
  provider: string;
  task: string;
  latest: string | null;
  age_days: number | null;
  max_age_days: number;
  status: SourceStatus;
}

export interface DataSources {
  checked_on: string;
  sources: DataSource[];
}

export interface StatusCount {
  doc_type: string;
  status: PanelStatus;
  count: number;
}

export interface Job {
  id: string;
  job_type: string;
  status: "queued" | "running" | "succeeded" | "failed";
  payload: { years?: number[]; result?: Record<string, number> };
  attempts: number;
  error: string | null;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
}

/** One covered company on the home board (GET /companies). */
export interface CompanySummary {
  tickers: string[];
  name: string;
  documents: number;
  latest_filing: string | null;
  latest_period: string | null;
}

// Fórum de dúvidas (backend/app/api/forum.py).
export interface ForumTopicSummary {
  id: number;
  created_at: string;
  last_activity_at: string;
  title: string;
  nickname: string;
  ticker: string | null; // null: "Geral"
  reply_count: number;
  solved: boolean;
  hidden: boolean; // only ever true for the operator
}

export interface ForumReply {
  id: number;
  created_at: string;
  nickname: string | null; // null: hidden by moderation (public view)
  body: string | null;
  is_staff: boolean;
  hidden: boolean;
}

export interface ForumTopic extends ForumTopicSummary {
  body: string;
  solution_reply_id: number | null;
  replies: ForumReply[];
}

export interface ForumPage {
  topics: ForumTopicSummary[];
  total: number;
}

export interface NewTopic {
  title: string;
  body: string;
  nickname: string;
  ticker: string | null;
}

/** GET /impact/{ticker}: how the price reacted to each material fact and earnings release. */
export type ImpactFlag =
  | "corporate_action"
  | "payouts_not_adjusted"
  | "payouts_incomplete"
  | "overlapping_event"
  | "partial_window";

export interface ImpactPathPoint {
  offset: number;
  session: string;
  abnormal_return: number;
}

export interface ImpactStudy {
  day_zero: string;
  car: number; // 0.031 = +3.1%
  z: number;
  significant: boolean;
  window_sessions: number;
  beta: number;
  sigma: number;
  estimation_sessions: number;
  flags: ImpactFlag[];
  path: ImpactPathPoint[];
}

export interface ImpactEvent {
  delivered_on: string;
  documents: { id: number; doc_type: string; title: string | null }[];
  study: ImpactStudy | null;
}

export interface CompanyImpact {
  ticker: string;
  name: string;
  benchmark: string;
  prices_through: string | null;
  payouts_adjusted: boolean;
  method: {
    model: string;
    event_window: [number, number];
    path_window: [number, number];
    estimation_sessions: number;
    estimation_gap: number;
    significance_z: number;
  };
  events: ImpactEvent[];
}

/** GET /network: the market as a graph over the last year of daily returns. */
export interface NetworkNode {
  code: string;
  kind: "stock" | "index" | "macro";
  covered: boolean;
  community: number; // 1 = largest; 0 = alone
  degree: number;
  betweenness: number;
  x: number; // 0 to 1
  y: number;
  volume: number | null;
}

export interface MarketNetwork {
  start: string;
  end: string;
  sessions: number;
  modularity: number;
  method: { window_sessions: number; top_shares: number; min_presence: number; min_overlap: number; max_daily_move: number };
  nodes: NetworkNode[];
  edges: { a: string; b: string; rho: number }[];
  codes: string[];
  rho: (number | null)[][];
}

export type MacroEventKind = "copom" | "oil" | "dollar" | "ore" | "news";

export interface EventReaction {
  code: string;
  car: number;
  z: number;
  significant: boolean;
  flags: ("corporate_action" | "partial_window")[];
}

export interface MacroEvent {
  id: string;
  kind: MacroEventKind;
  day: string;
  effective_on: string;
  title: string;
  size: number | null;
  urls: string[];
  overlaps: string[];
  reactions: EventReaction[];
}

export interface MacroEvents {
  start: string;
  end: string;
  news_days: number;
  method: {
    model: string;
    event_window: [number, number];
    estimation_sessions: number;
    estimation_gap: number;
    significance_z: number;
    shock_sigmas: number;
    shock_lookback: number;
    news_sigmas: number;
    news_lookback: number;
  };
  events: MacroEvent[];
}
