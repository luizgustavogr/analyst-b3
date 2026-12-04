"""Central configuration: everything comes from environment variables (or the .env file).

No other module reads os.environ directly. This keeps configuration typed,
validated at startup and easy to switch between local, Docker and production.
"""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # Looks for .env at the monorepo root (when running from backend/) or in the current folder.
    model_config = SettingsConfigDict(env_file=("../.env", ".env"), extra="ignore")

    app_env: str = "local"
    log_level: str = "INFO"

    database_url: str = "postgresql+psycopg://analista:analista@localhost:5432/analista_b3"
    rabbitmq_url: str = "amqp://analista:analista@localhost:5672//"

    s3_endpoint_url: str = "http://localhost:8333"
    s3_access_key: str = "analista"
    s3_secret_key: str = "analista-secret"
    s3_bucket: str = "cvm-documents"

    # CVM open data portal and collection settings.
    cvm_base_url: str = "https://dados.cvm.gov.br/dados/CIA_ABERTA"
    cvm_http_timeout_seconds: float = 120.0
    # First year collected when /ingest is called without years (up to the current year).
    collect_first_year: int = 2024
    # Per worker process: keeps us a polite client of CVM's document server.
    cvm_download_rate_limit: str = "30/m"

    # Parsing: PDF -> chunks. The embedding model reads at most 512 tokens; the rest
    # is headroom for the "passage: " prefix and a context header added at embedding.
    embedding_model: str = "intfloat/multilingual-e5-base"
    chunk_max_tokens: int = 400
    chunk_overlap_tokens: int = 50  # only when a long paragraph must be cut
    parse_time_limit_seconds: int = 600

    # Embedding: ONNX export of embedding_model (see app/embedding/encoder.py).
    embedding_onnx_file: str = "onnx/model.onnx"
    embedding_threads: int = 0  # 0 = one per core
    embedding_batch_size: int = 16
    # Prepend "company | document | date" to each chunk before embedding.
    embedding_context_header: bool = True
    embed_time_limit_seconds: int = 900

    # Required (X-Admin-Token header) by routes that change state: collect, retry.
    # Unset = those routes refuse.
    admin_token: str | None = None

    gemini_api_key: str | None = None
    # gemini-3.5-flash-lite: the free-tier model with the largest quota on this
    # project (500 calls/day, 15/minute; the other free models allow 20/day).
    gemini_model: str = "gemini-3.5-flash-lite"
    gemini_timeout_seconds: float = 60.0
    # Quota guard, below Google's limits so a burst never reaches them.
    # Google's daily quota resets at midnight Pacific time.
    llm_daily_limit: int = 450
    llm_minute_limit: int = 14
    llm_quota_timezone: str = "America/Los_Angeles"
    # Questions (/ask, /agent) per client (IP; IPv6 /64) per quota day, so one visitor
    # can't spend everyone's quota. An agent question costs up to 4 LLM calls.
    client_daily_limit: int = 15
    # Forum (app/api/forum.py): topics + replies per client per day, counted apart
    # from the questions above; and how many distinct clients must report a post
    # before it is hidden until the operator looks at it.
    forum_daily_limit: int = 20
    forum_report_threshold: int = 3

    # Evaluation judge for open-text answers. A different model would avoid
    # self-preference bias, but on 2026-12-03 both free candidates failed every call
    # with "503 high demand" (gemini-4-hydrogen 6/6, gemini-3.8-flash 7/7), so the
    # answering model judges itself and the report says so. The limits below apply
    # only when the judge is a different model (its own 20/day pool).
    eval_judge_model: str = "gemini-3.5-flash-lite"
    eval_judge_daily_limit: int = 18
    eval_judge_minute_limit: int = 4

    # Market data (dados-b3 MCP, no key: 150 queries/day per IP; we stop a bit below).
    market_provider_url: str = "https://dadosb3.com/mcp"
    market_timeout_seconds: float = 20.0
    market_daily_limit: int = 140
    # dados-b3's free plan is for personal use ("montar um serviço sobre os dados pede
    # o Plano Empresarial"). Off by default: each person who runs the project turns it on
    # for their own personal use (MARKET_DATA_ENABLED=true).
    market_data_enabled: bool = False

    # Agent (/agent): at most this many LLM calls per question; the last one may
    # only answer (no more tools), so the loop always ends.
    agent_max_llm_calls: int = 4

    # Retrieval for /ask
    rag_candidates: int = 50  # per search (vector and keyword) before fusion
    rag_top_k: int = 8  # passages sent to the LLM (8 x <=400 tokens)

    sentry_dsn: str | None = None
    sentry_traces_sample_rate: float = 0.0

    @property
    def is_local(self) -> bool:
        return self.app_env == "local"


@lru_cache
def get_settings() -> Settings:
    """Reads the configuration once and reuses it (cached)."""
    return Settings()
