# Analista B3

[![CI](https://github.com/luizgustavogr/analyst-b3/actions/workflows/ci.yml/badge.svg)](https://github.com/luizgustavogr/analyst-b3/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-0d7480.svg)](LICENSE)

A RAG (retrieval-augmented generation) system for the Brazilian stock market.

Ask in English or Portuguese about Petrobras, Vale, Itaú, WEG and Ambev, and get answers built only from
the public filings those companies send to CVM, Brazil's securities regulator, with every
number linked to its source: the exact page of the PDF, or the line of the financial
statements.

![The research agent answering whether Petrobras' P/E is above or below Vale's: each step is
streamed live, and each citation in the answer jumps to its source](docs/images/agent.gif)

- **RAG with cited answers (`/ask`).** Hybrid search (vectors + full text) over the filings, plus exact
  figures from the quarterly and annual statements. Each claim carries its source inline,
  `[F1]`, `[P2]`, and ids the model invents are dropped before you see them.
- **A research agent (`/agent`).** For questions that need several steps: it picks its tools
  (filings, CVM figures, market multiples, a calculator that never rounds), and you watch
  each step as it happens.
- **A pipeline you can operate.** Collection, download, parsing and embedding run as queued
  workers with retries and dead-letter queues; the operations page shows where every document
  is and lets you collect or reprocess with an admin token.
- **Measured, not assumed.** A labeled evaluation set scores interpretation, retrieval and
  answers layer by layer ([Evaluation](#evaluation)).
- **English or Portuguese.** The interface opens in English; a switch beside the theme button
  turns it to Portuguese and is remembered. Answers, figures and dates follow the chosen
  language, while the filings searched stay in Portuguese, as CVM publishes them.
- **Free to run.** Gemini's free tier for generation, guarded by a quota counter; embeddings
  run locally on ONNX Runtime. No paid service anywhere.

| Answer with CVM figures (light theme) | Operations panel |
| --- | --- |
| ![Answer about Petrobras' 3Q26 net income with two CVM figures and the cited release](docs/images/ask-light.png) | ![Operations page: headline numbers and a bar per document type](docs/images/ops-light.png) |
| **Agent answer and its sources (dark theme)** | **On a phone** |
| ![Agent timeline, answer and market sources in the dark theme](docs/images/agent-dark.png) | ![Operations page on a 390px screen, dark theme](docs/images/ops-phone-dark.png) |

## Architecture

Three views of the same system (labels in Portuguese).

**Layers.** The browser talks only to nginx, which serves the build and forwards `/api` to
FastAPI. The API's routes fall into four groups and lean on Gemini, the dados-b3 MCP server,
Postgres (pgvector) and SeaweedFS.

![Layers: browser, nginx, the FastAPI route groups and the services they use](docs/diagrams/layers.svg)

**A question.** `/ask` runs a fixed sequence: interpret, hybrid search, CVM figures, one Gemini
call, citations checked. `/agent/stream` lets Gemini pick tools in a loop until it calls
`responder`, and streams every step.

![A question: the fixed /ask sequence beside the agent's tool loop](docs/diagrams/question.svg)

**Data coming in.** Celery Beat starts three daily collections. CVM documents go through one
queue per stage, and a task that fails for good lands in that stage's dead letter queue and
in Sentry. Market and macro collections fill the tables the network, the events and the
impact study read; `/sources` watches how old each one is.

![Data coming in: the CVM document queues beside the market and macro collections](docs/diagrams/data-in.svg)

## Stack

Python 3.12 · FastAPI · PostgreSQL + pgvector · RabbitMQ + Celery · LangChain · LangGraph ·
Gemini (generation) · multilingual-e5-base (local embeddings) · Sentry · Docker
React · TypeScript · Vite · Tailwind CSS · TanStack Query (web interface, served by nginx)

## Structure

```
analista-b3/
├── docker-compose.yml   # Postgres, RabbitMQ, SeaweedFS, migrations, API, workers, scheduler, web
├── .env.example         # copy to .env
├── frontend/            # React interface (Vite): questions, agent steps, ops panel
└── backend/
    ├── app/
    │   ├── api/         # FastAPI routes
    │   ├── core/        # configuration, logging, Sentry
    │   ├── cvm/         # CVM open data: URLs, download, CSV parsing, collection scope
    │   ├── db/          # database connection and models
    │   ├── storage/     # S3-compatible object storage (the PDFs)
    │   ├── parsing/     # PDF -> page Markdown -> chunks (structure-aware)
    │   ├── embedding/   # chunks -> vectors (multilingual-e5-base on ONNX Runtime)
    │   ├── workers/     # Celery: collection, parsing, embedding, prices
    │   ├── llm/         # LLM interface (Gemini) + free-tier quota guard
    │   ├── rag/         # question -> filters, hybrid search, CVM facts, cited answer
    │   ├── agent/       # LangGraph research agent and its tools
    │   ├── market/      # market data (dados-b3, off by default) and B3's COTAHIST prices
    │   ├── impact/      # event study: how the price reacted to each filing
    │   ├── network/     # market network: correlations, minimum spanning tree, communities
    │   ├── events/      # macro events (Copom, oil and dollar shocks, news spikes) and reactions
    │   └── eval/        # evaluation harness
    ├── alembic/         # database migrations
    └── tests/
```

## Running

Only [Docker](https://www.docker.com/products/docker-desktop/) is needed.

1. **Configure.**

   ```bash
   cp .env.example .env
   ```

   In `.env`, set:
   - `GEMINI_API_KEY`: a free key from [Google AI Studio](https://aistudio.google.com/apikey).
   - `ADMIN_TOKEN`: any long random value (`openssl rand -hex 24`). It unlocks collecting and
     reprocessing; without it those actions are refused.
   - `POSTGRES_PASSWORD`, `RABBITMQ_PASSWORD` and `S3_SECRET_KEY`: random values, generated the
     same way. They have no default, so `docker compose` refuses to start without them.

2. **Start.**

   ```bash
   docker compose up --build -d
   ```

3. **Collect.** Open http://localhost:8080/operacao, paste the admin token and collect, for
   example, `2025, 2026`. The workers download, parse and embed the filings; the panel shows
   progress. The first run also downloads the e5 model (~1.1 GB) once.

4. **Ask** at http://localhost:8080.

Other addresses: API docs at http://localhost:8000/docs, health at
http://localhost:8000/health/ready, RabbitMQ at http://localhost:15672. These, like Postgres
and the S3 server, listen on `127.0.0.1` only: on a server, only the web port (8080) is
reachable from outside. Docker's published ports bypass `ufw`, so that binding is what keeps
them closed, not the firewall.

**Market data is off by default.** Quotes and multiples come from
[dados-b3](https://dadosb3.com), an independent project whose free plan is for personal use
only. To use it yourself, set `MARKET_DATA_ENABLED=true`; never turn it on to serve other
people. Without it, the agent says market data isn't available and answers the rest.

## Asking questions

```bash
curl -X POST localhost:8000/ask -H 'content-type: application/json' \
     -d '{"question": "Qual foi o lucro líquido da Petrobras no 4T25?"}'
curl localhost:8000/usage        # LLM calls used today vs. the free-tier limit
```

One question costs at most one Gemini call (`gemini-3.5-flash-lite`, free tier: 500/day per
project), and none when nothing relevant is found:

1. **Interpretation by rules** (no LLM): company (names, tickers), period (`4T25`, `1Q26`,
   `terceiro trimestre de 2025`, `2025`, `último trimestre`) and metrics (`lucro líquido`,
   `dívida líquida`...).
2. **Hybrid search** restricted to that company and period: e5 vectors + Postgres full-text
   search in Portuguese, merged with Reciprocal Rank Fusion; only `searchable_documents`.
3. **Exact figures** from `company_metrics` (CVM's DFP/ITR) for the metrics asked. The 4th
   quarter, absent from CVM's ITRs, is derived as 12M − 9M and flagged as calculated.
4. **Gemini answers in a JSON schema** with the ids of the facts and passages it used; ids that
   weren't in the prompt are discarded, and `grounded` tells whether the answer is supported.

The first question after an API restart takes ~40 s: the e5 model (~1.1 GB) that embeds the
question is loaded on first use, which keeps the API at ~200 MB until someone asks something.
After that, answers take ~1-1.5 s.

A quota guard in Postgres refuses calls locally (HTTP 429 with `Retry-After`) before Google's
limits are reached (`LLM_DAILY_LIMIT=450`, `LLM_MINUTE_LIMIT=14`).

That quota is shared by every visitor, so each client also gets a share of it: nginx refuses
bursts (5 questions a minute per IP), and the API caps each client per day
(`CLIENT_DAILY_LIMIT=15` questions per IP, or per IPv6 /64). The API reads the client's IP from
`X-Forwarded-For` only on requests from the `web` container (`FORWARDED_ALLOW_IPS`), so a forged
header can't dodge the limit.

## Collecting data from CVM

Routes that change state (collect, retry) require the `X-Admin-Token` header to match `ADMIN_TOKEN`
in `.env`; with no token configured they refuse. Reading routes and questions stay open.

```bash
curl -X POST localhost:8000/ingest -H "X-Admin-Token: $ADMIN_TOKEN" \
     -H 'content-type: application/json' -d '{"years": [2025, 2026]}'
# -> {"job_id": "...", "status": "queued"}
curl localhost:8000/jobs/<job_id>
```

Without a body, `/ingest` collects from `COLLECT_FIRST_YEAR` to the current year. The scheduler
(`beat`) also runs a collection of the current year every day at 07:00 (São Paulo time).

A job, for the companies in [`app/cvm/scope.py`](backend/app/cvm/scope.py):

1. updates the companies from CVM's registry;
2. registers the year's IPE filings (material facts, earnings releases, analyst presentations)
   as `pending` documents;
3. loads the structured DFP/ITR statements into `financial_statements` (values in reais);
4. queues one download per pending PDF, which goes to the S3 bucket and becomes `downloaded`.

Every step can be repeated safely: nothing is duplicated. Queues: `collect` (jobs) and `download`
(PDFs, rate limited). A task that keeps failing ends up in `<queue>.dead`, visible in the
RabbitMQ UI.

### Financial metrics

Never query `financial_statements` by account code directly: banks use a different chart of
accounts (net income is `3.11` for industrial companies and `3.09` for banks; `2.03` is equity for
one and financial liabilities for the other). Use the `company_metrics` view, which maps each
metric to the right accounts for each company's layout (declared in `app/cvm/scope.py`):

```sql
SELECT ticker, metric, months, value, source_report_types
  FROM company_metrics
 WHERE metric = 'lucro_liquido_controladores' AND period_end = '2025-12-31' AND consolidated;
```

The `metrics` table lists what exists and what each metric means. When a period appears in
several filings, the most recent one wins (it carries restatements); a metric missing any of its
accounts is not returned. `months` is 3 for a quarter, 6/9 for year to date, 12 for a year.

### Parsing (PDF -> chunks)

Each downloaded document of a parsed type (`PARSED_DOC_TYPES` in `app/cvm/scope.py`: material
facts, press releases, bank managerial reports; analyst presentations are collected but not
parsed) that is in `searchable_documents` goes to the `parse` queue and becomes chunks of at most
`CHUNK_MAX_TOKENS` (400) tokens, counted with the embedding model's tokenizer:

- pages are extracted as Markdown with pymupdf4llm, so tables keep header, rows and columns;
- a table is never cut inside a chunk; a table too big for one is split by rows, repeating its
  title and header row in every piece;
- each chunk keeps its page range (`page_start`, `page_end`) for citations.

Parsing costs ~0.7 s/page (the table layout model); the `worker-parse` service uses all cores
with 2 processes. After changing chunking rules, re-parse the corpus:

```bash
docker compose run --rm dev python -m app.workers.reparse --dry-run   # what would run
docker compose run --rm dev python -m app.workers.reparse             # also --doc-type, --document
```

### Embedding (chunks -> vectors)

Every parsed document goes to the `embed` queue: its chunks become 768-dimension vectors with
multilingual-e5-base, run on ONNX Runtime (the model repository's official ONNX export; no
PyTorch), identical (cosine 1.0) to the reference sentence-transformers implementation. Before
embedding, each chunk gets a short header with the company, document and period
(`EMBEDDING_CONTEXT_HEADER`); it is part of the vector, not of `chunks.content`.
`chunks.embedding_model` records how each vector was made (model, ONNX file, header version).

Throughput on CPU is ~2.5 chunks/s (one process, 6 threads); the whole corpus takes ~40 min once.
Re-parsing (`app.workers.reparse`) also re-embeds.

### Reprocessing failures

Documents (the business view):

```bash
curl 'localhost:8000/documents?status=failed'           # also ?ticker=PETR4, &limit, &offset
curl -X POST localhost:8000/documents/<id>/retry -H "X-Admin-Token: $ADMIN_TOKEN"   # one
curl -X POST localhost:8000/documents/retry-failed -H "X-Admin-Token: $ADMIN_TOKEN" # all failed
```

Dead letter queues (operations; not exposed in the API):

```bash
docker compose run --rm dev python -m app.workers.dlq list collect     # nothing is removed
docker compose run --rm dev python -m app.workers.dlq replay download  # back to the queue
docker compose run --rm dev python -m app.workers.dlq purge collect --yes
```

Replayed messages get a fresh set of retries. A collection job that failed runs again; a
download that failed is downloaded again.

### Collection health (`/sources`)

```bash
curl localhost:8000/sources
```

Every automatic collection with the date of the newest data we hold and whether it is late,
shown on the operations page ("Saúde das coletas"). A failed run only shows up in the logs;
here it shows up as data that stopped moving. Each source has its own tolerance: CVM's daily
collection 2 days, B3 closes and PTAX 5 (weekends, holidays), payouts 3, Brent 14 (FRED publishes
EIA's series days late), iron ore 10 (Dalian stops for the Chinese holidays; Golden Week is 8
days), Copom 60 (it meets every ~45 days), GDELT 3 (complete days only). Read from our own
tables; nothing is fetched.

## Research agent (`/agent`)

```bash
curl -X POST localhost:8000/agent -H 'content-type: application/json' \
     -d '{"question": "Qual foi a margem líquida da WEG no 3T26?"}'
```

For questions `/ask` can't answer: market data, calculations and multi-step comparisons. A
LangGraph ReAct loop where Gemini picks tools, sees their results and answers by calling a
`responder` tool:

- `buscar_documentos`: the same hybrid search as `/ask`, with document and page;
- `metricas_cvm`: exact figures from `company_metrics` (the catalog comes from the `metrics` table);
- `dados_mercado`: end-of-day price, multiples (P/L, P/VP, EV/EBITDA) and dividends from the
  community [dados-b3](https://github.com/Val7h/dados-b3-mcp) MCP server (no key), behind our own
  interface, trimmed and cached per ticker and day in `market_cache`;
- `impacto_evento`: how the price reacted to a material fact or earnings release (see below),
  filtered by date and by words of the title; cited as `I#`;
- `rede_mercado`: how an asset moves with the Ibovespa, Brent, the dollar, iron ore and its closest
  peers
  (see below); cited as `R#`;
- `caminho_contagio`: the chain of most correlated assets from a shock's origin (Brent, the dollar,
  iron ore, a share) to another asset, with each link's strength; cited as `R#`;
- `evento_macro`: Copom meetings, oil, dollar and iron ore shocks and news spikes of the last year, and how
  the assets reacted; cited as `E#`;
- `calculadora`: exact arithmetic (parsed with `ast`, no `eval`).

A typical question costs 2 Gemini calls; the cap is `AGENT_MAX_LLM_CALLS=4`, enforced by structure
(the last call can only answer). The response lists the tool calls, the cited sources (validated
ids, as in `/ask`) and the time of each LLM call. Market data is end of day and limited to the
covered companies.

**dados-b3 terms:** its free plan is for personal use (queries, analysis, backtests); "montar um
serviço sobre os dados" (building a service on the data) requires its enterprise plan. Running this
project on your own machine fits personal use, so the switch is **off by default** and each person
turns it on for themselves (`MARKET_DATA_ENABLED=true`). Never turn it on in a deployment that
serves other people. With it off, the market tool leaves the agent and everything else keeps working.
Answers that use market data carry dados-b3's disclaimer (independent project, not affiliated with
B3 or CVM, not investment advice).

## Price impact of filings (`/impact`)

```bash
curl localhost:8000/impact/WEGE3
```

An event study for every material fact and earnings release of a company: did the price move
more than the market explains? Shown in the **Impacto** tab, as a badge on cited filings and through
the agent's `impacto_evento` tool. Computed on request from our own tables (no LLM, no quota).

- **Day 0** is the first session on or after the filing reached CVM (IPE's `Data_Entrega`, stored as
  `documents.delivered_on`). Not the reference date: an earnings release refers to the quarter's
  last day but becomes public weeks later.
- **Market model**: 120 sessions, ending 10 before the event, fit the stock's daily returns against
  BOVA11 (the Ibovespa ETF; indexes are not in COTAHIST). The abnormal return is the actual return
  minus the model's; the **CAR** sums sessions [-1, +1] (leaks the day before, filings after the close
  the day after); `z = CAR / (σ·√3)`, significant at |z| ≥ 2.
- **Prices**: closes from B3's official COTAHIST files (free, no key), kept for the covered tickers
  and BOVA11 in `daily_prices`. `collect.sync_prices` (daily at 07:30) loads past years once from the
  yearly files and recent sessions from the daily ones.
- **Payouts**: COTAHIST prices are not adjusted, and an ex-dividend drop would look like a reaction.
  With `MARKET_DATA_ENABLED=true`, the same task loads each ticker's payout history from dados-b3
  (once a day, within its daily limit) into `payouts`, and returns add the payout back on the ex
  date. Results always say when they need caution: payouts not adjusted, payout history starting
  after the window (dados-b3 knows ABEV3's only from Dec 2025), a >20% session (likely a split),
  another filing in the same window, a window not over yet.

It is statistical association, not proof of cause: other news on the same day moves the price too.

After upgrading, fill the delivery dates of filings already collected (re-collect their years) and
load the prices:

```bash
curl -X POST localhost:8000/ingest -H "X-Admin-Token: $ADMIN_TOKEN" \
     -H 'content-type: application/json' -d '{"years": [2025, 2026]}'
docker compose run --rm dev python -c "from app.workers.prices import sync_prices; print(sync_prices())"
```

## Market network (`/network`)

```bash
curl localhost:8000/network
```

Who moves with whom: the most traded shares, the Ibovespa, oil and the dollar as a graph. Shown in
the **Rede** tab and through the agent's `rede_mercado` tool ("PETR4 anda mais com o Brent ou com o
Ibovespa?"). Computed from our own tables (no LLM, no quota) and cached per day in memory.

- **Assets**: the 40 shares with the highest traded volume over the window (one class per company,
  in at least 90% of the sessions), always with the covered companies; BOVA11 for the Ibovespa;
  Brent (EIA's `DCOILBRENTEU` via FRED, public domain), the dollar (Banco Central's PTAX, SGS
  series 1) and iron ore (the main futures contract of the Dalian Commodity Exchange, `I0`, in
  CNY/tonne, from Sina Finance's feed, no key). `collect.sync_prices` keeps every round-lot share of
  COTAHIST with its volume and loads them into `daily_prices` as `BRENT`, `USDBRL` and `IRONORE`;
  iron ore has its own try, so a failure of its unofficial feed leaves Brent and PTAX in.
- **Correlation**: Pearson on daily log returns over the last 252 sessions, pair by pair over the
  days both have (Brent follows the U.S. calendar, iron ore the Chinese one), at least 200 in common. Moves above 20% in a
  day (splits, reverse splits) are dropped.
- **Tree**: Mantegna's distance `√(2(1 − ρ))` and Kruskal's minimum spanning tree: each asset hangs
  on the one it moves most with. Drawn radially from the most central asset.
- **Communities**: Louvain (fixed seed) on the positive correlations; the modularity Q says how
  separate they are. **Centrality**: degree and betweenness on the tree.

Limits, also on the page: BOVA11 contains the shares themselves, which lifts their correlation with
it; PTAX is fixed around 13h, not at the close; Dalian closes at 4h in Brasília, before B3 opens, and
its continuous series can step by a few percent when the main contract rolls (January, May,
September). The Sina feed is unofficial; it matches the IMF's monthly iron ore price (monthly
changes since 2023, ρ = 0.91). In the year to December 2026 iron ore barely moved with Vale day to
day (ρ ≈ 0.06, weekly ≈ −0.1, against 0.36 weekly since 2024), so the tree hangs it on Brent by a weak
link: a finding of the period, not a data error.
Correlation is association, not cause, and it changes over time.

**Contagion path**: Dijkstra on the tree (Mantegna distance), unique there. On the complete graph a
metric distance always picks the direct link, so only the tree shows a chain: Brent → PRIO3 → PETR4 →
… → IBOV → ITUB4, with the weakest link and the direct correlation for comparison. In the **Rede** tab
("De" picks the origin, the selected asset is the end) and in the agent's `caminho_contagio`.

## Macro events (`/events`)

```bash
curl localhost:8000/events
```

Events outside the companies and how each asset of the market network reacted, drawn on the same
tree in the **Rede** tab (an event paints every asset by its reaction) and in the agent's
`evento_macro` tool. Three sources, all automatic, read by `collect.sync_events` (daily at 07:45):

- **Copom**: every meeting from Banco Central's site API (`copom/comunicados`, no key) into
  `copom_meetings`. The statement comes out after B3's close, so day 0 is the next session.
- **Oil, dollar and iron ore shocks**: sessions where Brent, the PTAX or iron ore moved ≥ 3 standard deviations of
  their previous 120 returns, read straight from `daily_prices` (no table of their own).
- **News spikes**: GDELT's raw event files (every 15 minutes, ~80 KB each, no key and no rate
  limit; its search API is throttled and covers only 3 months). Each day's 96 files are read in
  memory and only one row is kept in `gdelt_days`: distinct articles about root events located in
  Brazil, their mean tone and the five most covered links. A spike is a day ≥ 3 standard deviations
  above the previous 60. GDELT's coding is automatic and errs (a town called Brazil in the U.S.):
  only volume spikes count, never a single article.

Shocks and spikes on consecutive days (within 5) are one event. The reaction is a **constant-mean
event study**: the asset's return beyond its own mean over 120 sessions, summed over [-1, +1] around
day 0, z = CAR / (σ·√n), significant at |z| ≥ 2. Unlike the filings' market model it does not
subtract the market: a shock that moves the whole exchange shows in every share. Events in the same
window are flagged.

The daily task reads at most 3 missing GDELT days (~4 s each, ~8 MB in all); load the year once:

```bash
docker compose run --rm dev python -c "from app.workers.events import sync_events; print(sync_events())"
docker compose run --rm dev python -c "from app.workers.events import sync_gdelt; from app.market import gdelt; from app.market.service import today; from app.db.session import SessionLocal; db = SessionLocal(); print(sync_gdelt(db, gdelt.gdelt_client(60), today(), max_days=None))"
```

The second one takes about 25 minutes (~2.8 GB downloaded, nothing stored but a row a day) and
resumes where it stopped.

## Evaluation

30 labeled questions ([`backend/eval/questions.yaml`](backend/eval/questions.yaml)), scored layer
by layer: interpretation (rules), retrieval (is a passage with the answer among those sent to the
LLM?) and answers (numbers at the answer's precision, refusals, citations; an LLM judge only for
open-text answers).

| | Baseline | Latest (tuned on this set) |
| --- | --- | --- |
| Answers: overall score | 0.83 | 0.92 |
| Correct refusals (out of scope, missing data) | 1.00 | 1.00 |
| Grounded (cites what was really in the prompt) | 1.00 | 1.00 |
| Retrieval: answer among the passages sent | 0.92 | 0.92 |

Read with care: the questions were written by the system's author (an upper bound of what real
users would see), the latest run was tuned on the same set, and open-text answers are judged by
the answering model itself (the stronger free judges were unavailable). Details and known failures:
[`baseline.md`](backend/eval/baseline.md), [`latest.md`](backend/eval/latest.md).

The agent has its own set of 26 questions ([`agent_questions.yaml`](backend/eval/agent_questions.yaml)):
market data, calculations over CVM figures, and since December 2026 the market network, the
contagion path, macro events and the filings' impact. Those move with every session, so their
labels are resolved at evaluation time from the same tables the tools read
([`live.py`](backend/app/eval/live.py)): "did the agent report the correlation, the path or the
reaction its tool gives today". Latest run: 26/26 right, with the right kind of citation, and both
out-of-scope questions refused (bitcoin, Copom of 2022), at 2.4 LLM calls and 5.4 s per question
([`agent-latest.md`](backend/eval/agent-latest.md)). Reading the answers turned up what the score
can't: the tools wrote z-scores with a decimal point and named overlapping events by their internal
id; both fixed.

```bash
docker compose run --rm dev python -m app.eval run --layers interpretation,retrieval  # no LLM calls
docker compose run --rm dev python -m app.eval run                    # ~38 Gemini calls
docker compose run --rm dev python -m app.eval run --into eval/runs/<run>.json  # re-run failures
docker compose run --rm dev python -m app.eval promote eval/runs/<run>.json --as latest
docker compose run --rm dev python -m app.eval run --system agent    # agent set (26 questions)
```

## Development

Everything runs inside Docker, through the `dev` service (no local Python needed).
It mounts `backend/` into the container, so files generated there show up locally.

```bash
docker compose run --rm dev pytest                       # tests
docker compose run --rm dev ruff check .                 # lint
docker compose run --rm dev ruff format .                # format
docker compose run --rm dev alembic upgrade head         # apply migrations
docker compose run --rm dev alembic revision --autogenerate -m "describe the change"
docker compose run --rm dev bash                         # shell inside the container
```

Tests come in two kinds:

- `tests/*.py`: unit tests, no database or network (`pytest tests --ignore=tests/integration`).
- `tests/integration/`: run against a real Postgres, in a separate `<database>_test` database
  created and migrated automatically, so development data is never touched. CVM and S3 are
  faked; the SQL is real.

GitHub Actions ([`.github/workflows/ci.yml`](.github/workflows/ci.yml)) runs ruff and the whole
suite on every pull request and on pushes to `main`, with Postgres (pgvector) and RabbitMQ as
services. It needs no secrets: the LLM, CVM, S3 and dados-b3 are faked, so CI spends no Gemini
quota. Dependencies come from `uv.lock`, and the e5 model (~1.1 GB) is cached between runs. A
third job checks the frontend: oxlint, TypeScript, Vitest and the production build. A fourth runs
the end-to-end tests (below) against the platform built from the commit.

### Frontend

The interface lives in `frontend/` (React 19, TypeScript, Vite, Tailwind). In production nginx
serves the build and forwards `/api/*` to FastAPI, so the browser talks to one origin (no CORS);
the agent's steps arrive live through Server-Sent Events (`POST /agent/stream`).

```bash
docker compose --profile dev up web-dev    # hot reload at http://localhost:5173 (proxies /api too)
docker run --rm -v "$PWD/frontend:/app" -w /app node:lts-alpine sh -c "npm ci && npm run lint && npm run typecheck && npm test && npm run build"
```

The **Operação** page shows documents per pipeline stage and the latest collections; starting a
collection or reprocessing failures asks for `ADMIN_TOKEN` (kept only in the browser tab's
session); it leads with headline numbers and a bar per document type showing how its documents
split across the pipeline. Citations in the answer ([F1], [P2]...) jump to their source, which
opens our copy of the PDF at the cited page, plus the original on CVM. Light and dark themes
(following the system, or picked in the header); `/` focuses the question.

### End-to-end tests

Playwright opens the platform in a real browser (desktop and phone) against the whole stack:
nginx, the API and Postgres in Docker (`frontend/e2e/`). It walks the tabs, the home page guide, the
market network (selecting an asset with the mouse and the keyboard, the contagion path, a macro
event), the impact chart, the collection health and the slash commands. The flows only read and
never ask the LLM, so the same suite runs in CI, on a database filled with synthetic data
(`backend/tests/e2e_seed.py`, which refuses a database that already has prices), and against
your own data:

```bash
docker run --rm -v "$PWD/frontend:/src:ro" -e E2E_BASE_URL=http://host.docker.internal:8080 \
  mcr.microsoft.com/playwright:v1.65.2-noble \
  sh -c "cp -r /src /app && cd /app && rm -rf node_modules && npm ci && npx playwright test"
```

The image version follows `@playwright/test` in `package.json` (pinned): the browsers must match it.

### Backend dependencies

After changing dependencies in `pyproject.toml`, refresh the lockfile and rebuild:

```bash
docker compose run --rm dev uv lock
docker compose build
```

## License

[MIT](LICENSE). Filings are public documents from CVM; market data belongs to dados-b3 and
follows its own terms. Nothing here is investment advice.
