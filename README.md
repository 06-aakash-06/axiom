# Axiom — Evidence-Verified Economic Statistics Workspace

Axiom is an evidence-aware analytical workspace for investigating bounded questions about India's official economic statistics (MoSPI CPI, OEA WPI, PPAC retail fuel prices, and Kerala DES datasets). Instead of letting an LLM generate ungrounded SQL or unverified numbers, Axiom compiles natural-language questions into typed, scope-bound plans, executes read-only SQLite queries against pinned publisher snapshots, verifies every observation against raw publisher JSON and workbook weights, and surfaces source receipts, release-vintage status, and claim-level limitations in the browser.

![Axiom Research Workspace showing the question and investigation panels](docs/research-platform/workspace.png)

## Problem Statement

General-purpose NL2SQL and RAG systems routinely fail on official economic statistics because they:
- Confuse native hierarchy levels (division, group, class, subclass, item) and mixed baskets (e.g., `01.1.7` includes pulses alongside vegetables).
- Reconstruct year-over-year inflation from rounded display indices instead of using published YoY fields or fixed-weight matched-period baskets.
- Silently drop missing observations, treat `NULL` imputation flags as non-imputed, or fabricate causal explanations from undated or off-scope web passages.

Axiom solves this by separating **semantic planning** (LLM proposal + user/runner confirmation) from **deterministic execution, SQL replay, and provenance verification**.

## Implemented Capabilities

- **MoSPI CPI Analytical Engine (`src/axiom/cpi_analytics.py`):** Supports direct retrieval (`T_CPI_RETRIEVE`), executable result-level ranking (`T_CPI_RESULT_RANK`), threshold comparisons (`T_CPI_RESULT_THRESHOLD`), urban-rural spread comparisons (`T_CPI_RESULT_COMPARE`), recursive hierarchy counts (`T_CPI_RESULT_HIERARCHY_COUNT`), fixed-weight basket inflation (`T_CPI_WEIGHTED_BASKET` with Annexure 5.3d workbook weights), quarterly average index YoY (`T_CPI_RESULT_QUARTERLY_YOY`), and grouped division-quarter imputation auditing (`T_CPI_RESULT_IMPUTATION_AUDIT` preserving `Y`, `N`, `NULL`, and `absent`).
- **Publisher Provenance & Receipt Replay (`src/axiom/quantitative_verifier.py`):** Every computed output links to observation IDs, `source_page` SHA-256 digests, raw gzipped JSON row coordinates, and workbook weight hashes.
- **Hybrid Web Research & Claim Verification (`src/axiom/research_web.py`):** Bounded official/research domain search via Tavily with verbatim passage integrity checks, scope/date checks, and causal restraint enforcement.
- **Multi-Dataset & Transport Investigation (`/ask`, `/demo`, `/live`, `/explore`):** Supports OEA WPI, PPAC metro fuel prices, Kerala DES #85/#86 & agricultural statistics, plus the Transport investigation workflow (recorded **Demo** and model-backed **Live Demo**) and a versioned **Semantic Graph** (`/graph`, `/semantic`).

![Verified Kerala agriculture result from the generalized workspace](docs/research-platform/kerala-chart.png)

## Architecture

```text
Question or Structured Scope (Browser UI: /ask, /demo, /live, /explore)
        │
        ▼
Semantic Planner (GroqCloud openai/gpt-oss-120b or local Ollama)
        │  ──► Typed Plan (plan_v1) ──► Confirmation Gate
        ▼
Isolated Analytical Executor (Read-Only SQLite + Workbook Weights)
        │
        ├──► Result-Level & Verification SQL Replay
        ├──► Publisher Observation & Weight Receipts
        └──► Optional External Research + Claim Verification (Tavily)
                │
                ▼
Browser Response: Structured Rows, Coverage, Warnings, SQL & Trace Export
```

## Technology Stack

- **Backend & Analytical Engine:** Python 3.13, SQLite (`?mode=ro&immutable=1`), `ThreadingTCPServer` (`src/axiom/local_ui.py`), `openpyxl`, `pypdf`, `requests`, Poppler (`pdftotext`).
- **AI & External Research:** GroqCloud (`openai/gpt-oss-120b`) or local Ollama (`qwen2.5:7b-instruct-q4_K_M`, `ministral-3:8b-instruct-2512-q4_K_M`), Tavily Search API.
- **Deployment & CI:** Docker & Docker Compose, Fly.io (`fly.toml`), Vercel edge proxy (`vercel.json`), GitHub Actions (`.github/workflows/ci.yml`).

## Quickstart & Prerequisites

- **Prerequisites:** Python 3.13 (`>=3.13,<3.14`), Poppler (`pdftotext`), and Docker with Compose (for containerized runs).
- **Authorized Data:** Obtain the private capture bundle (`axiom-research-data-v1.zip` or `phase3-evaluator-private-v2.zip`) through the authorized evaluator handoff. See [Data Access & Redistribution](docs/research-platform/DATA-ACCESS.md).

```sh
# 1. Clone the release-preparation branch
git clone --branch codex/release-preparation https://github.com/06-aakash-06/axiom.git
cd axiom

# 2. Install the authorized data bundle outside Git
python3 scripts/research_data.py install /path/to/axiom-research-data-v1.zip evaluator-data \
  --sha256 3adf7b02bf847a84063ef09351ce6ca993ee44dfd3fcb11a7c8c03ef8da3c416

# 3. Configure environment and start via Docker Compose
cp .env.example .env
# Add GROQ_API_KEY (and optional TAVILY_API_KEY) to .env
docker compose up --build --wait
```

Open [http://127.0.0.1:8765/ask](http://127.0.0.1:8765/ask). For native execution without Docker:

```sh
python3.13 -m venv .venv
.venv/bin/python -m pip install --no-deps -r requirements.lock
.venv/bin/python scripts/research_start.py
```

## Environment Configuration

| Variable | Description | Default |
|---|---|---|
| `GROQ_API_KEY` | GroqCloud API key for `openai/gpt-oss-120b` planner | Unset |
| `TAVILY_API_KEY` | Tavily API key for official/research web retrieval | Unset |
| `AXIOM_CPI_PROVIDER` | Planner backend (`groq` or `ollama`) | `groq` |
| `AXIOM_PORT` | HTTP server port | `8765` |
| `AXIOM_DATA_DIR` | Host path to authorized capture bundle for Docker | `./evaluator-data` |
| `AXIOM_ALLOWED_HOSTS` | Allowed `Host` headers when behind a reverse proxy | Loopback-only |
| `AXIOM_ALLOWED_ORIGINS` | Allowed CORS `Origin` headers | Loopback-only |
| `AXIOM_RATE_LIMIT_RPM` | Per-IP `POST` rate limit on job endpoints | `20` (in `.env.example`) |
| `AXIOM_DEMO_TOKEN` | Optional shared evaluator token for `POST` endpoints | Unset |

## Testing & Deployment

Run the test suite with `pytest` (pinned `testpaths = ["tests"]` in `pyproject.toml`):

```sh
python -m pytest -q tests/test_cpi_analytics.py tests/test_quantitative_verifier.py \
  tests/test_semantic_planner.py tests/test_research_web.py tests/test_cloud_deployment.py
```

For production cloud hosting (Vercel edge proxy + Fly.io containerized backend), see [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).

## Known Limitations & Documentation

- **Data Redistribution:** MoSPI Category A data permits reuse, but Kerala DES and PPAC captures lack blanket public redistribution rights; the data bundle must remain private.
- **Hybrid Research & Clarification Boundaries:** Complex hybrid queries (e.g., socioeconomic impact or regional weather/mandi attribution) may return a clarification or partial external evidence when dated, jurisdiction-specific official sources are unavailable.
- **Detailed Documentation:** [Deployment Guide](docs/DEPLOYMENT.md) · [Data Access](docs/research-platform/DATA-ACCESS.md) · [Architecture](docs/research-platform/ARCHITECTURE.md) · [Integration Status](docs/phase2/INTEGRATION-STATUS.md) · [Capabilities](docs/research-platform/CAPABILITIES.md)
