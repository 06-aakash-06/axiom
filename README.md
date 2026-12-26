# Axiom — Evidence-Verified Economic Statistics Workspace

**Experimental branch:** [Post-submission experiment summary](docs/experiments/README.md). The release implementation remains unchanged.

Axiom is an evidence-aware analytical workspace for investigating bounded questions about India's official economic statistics (**MoSPI CPI**, plus local full-mode **OEA WPI**, **PPAC** retail fuel prices, and **Kerala DES** datasets). Instead of letting an LLM generate ungrounded SQL or unverified numbers, Axiom compiles natural-language questions into typed, scope-bound plans (`PlanV1`), executes read-only SQLite queries against pinned publisher snapshots, independently replays every observation against raw publisher bytes and workbook weights, and surfaces source receipts, release-vintage status, and claim-level limitations in the browser.

## Start the interactive evaluator

Open the [hosted Overview](https://axiom-demo-20wr.onrender.com/) and sign in with the separately supplied evaluator token. Follow the three platform layers, walk through all twelve recorded questions in the [Benchmark Explorer](https://axiom-demo-20wr.onrender.com/benchmark), then submit a fresh CPI question in [Live Workspace](https://axiom-demo-20wr.onrender.com/ask).

[Evaluator delivery index](docs/release/EVALUATOR-INDEX.md) · [Demo runbook](docs/release/EVALUATOR-DEMO.md) · [Submission links](docs/release/EVALUATOR-SUBMISSION.md)

## Key Evaluator Deliverables

| Deliverable | Document |
| --- | --- |
| **Final Benchmark Report** (historical `04b1298` + fresh `ab67a3f` metrics, separated) | [docs/final/BENCHMARK-REPORT.md](docs/final/BENCHMARK-REPORT.md) |
| **Exclusive Agent & Component Implementation Docs** (Layer B flagship, diagrams, exact code/schemas/budgets) | [docs/final/AGENTS.md](docs/final/AGENTS.md) |
| **Transport Investigation Report** (graph traversal, Ministral actions, accounting, negative control) | [docs/final/TRANSPORT-REPORT.md](docs/final/TRANSPORT-REPORT.md) |
| **Kerala Investigation Report** (cross-dataset alignment, sensitivity, browser acceptance) | [docs/final/KERALA-REPORT.md](docs/final/KERALA-REPORT.md) |
| **Deployment Guide** (Render Free CPI-only + local Docker full mode) | [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) |
| **Data Access & Redistribution Boundaries** | [docs/research-platform/DATA-ACCESS.md](docs/research-platform/DATA-ACCESS.md) |

## Demo Links & Recommended Workflows

- **Public Hosted CPI-Only Demo (Render Free, ₹0/mo):** [Evaluator overview](https://axiom-demo-20wr.onrender.com/) *(cold start ~30–50 s after 15 min idle; check `/health` for `mode: "cpi_only"` and `build` commit SHA).*
  - Supports **MoSPI Category A CPI** structured series lookup/execution and (when provider credentials are active) natural-language CPI planning with confirmation.
  - Non-CPI datasets (Kerala DES, PPAC, WPI) and live Transport workbench routes are disabled (`422` / `503`) in public hosting due to redistribution boundaries. Published aggregate findings remain available under Investigations.
- **Public GitHub Repository:** [https://github.com/06-aakash-06/axiom](https://github.com/06-aakash-06/axiom)
- **Full-Mode Local Demo (with authorized private bundle):**
  - `/` — Overview and recorded evaluator walkthroughs.
  - `/ask` — Natural-language CPI, structured scope selection, and Kerala DES #86 association/sensitivity.
  - `/demo?stage=findings` — Recorded Transport investigation replay (works without Ollama).
  - `/live` — Live Transport investigation using pinned local Ollama `ministral-3:8b-instruct-2512-q4_K_M`.
  - `/graph` — Semantic graph neighborhood traversal over reviewed publisher links.
  - `/explore` — Direct CPI lookup and November 2026 release provenance.

## Problem Statement

General-purpose NL2SQL and RAG systems routinely fail on official economic statistics because they:
- Confuse native hierarchy levels (`general`, `division`, `group`, `class`, `sub_class`, `item`) and mixed baskets (e.g., `01.1.7` includes pulses alongside vegetables).
- Reconstruct year-over-year inflation from rounded display indices instead of using published YoY fields or fixed-weight matched-period baskets.
- Silently default unresolved geographies to `All India`, silently rebind `Back-series` requests to `Current`, or silently drop secondary subtasks in compound queries.
- Treat `NULL` imputation flags as non-imputed, or assert causal claims from undated/off-scope web passages.

Axiom solves this by separating **bounded LLM proposal** from **deterministic semantic binding, read-only SQL execution, independent source replay, and explicit completion gates**.

## Architecture

```text
Question or Structured Scope (Browser UI: /ask, /demo, /live, /graph, /explore)
        │
        ▼
Semantic Proposal Model (Groq: recommended AXIOM_GROQ_MODEL=qwen/qwen3.8-27b; code-level MODEL_ID default is openai/gpt-oss-120b; or local Ollama)
        │  ──► 3-field strict JSON proposal (operation, concepts, ambiguities)
        ▼
Deterministic Semantic Binder (SemanticCatalogue + cpi_conventions.py + PlanV1)
        │  ──► Confirmation Gate (or Clarification for ambiguous/unsupported/compound requests)
        ▼
Isolated Analytical Executor (RO SQLite + authorizer + Annexure 5.3d workbook weights)
        │
        ├──► QuantitativePlanVerifier (independent SQL + source_page SHA-256 byte replay)
        ├──► Optional WebResearch + ClaimVerifier (Tavily, HTTPS-only, isolated PDF/HTML fetch)
        └──► CompletionGate (answered / partial / failed + causal restraint)
```

See [docs/final/AGENTS.md](docs/final/AGENTS.md) for full architecture and sequence diagrams, Layer B details, and exact class/function mappings.

## One-Command Local Setup (< 15 Minutes)

**Prerequisites:** Python 3.13 (`>=3.13,<3.14`), Poppler (`pdftotext`), and Docker with Compose. Obtain the authorized private capture bundle through the evaluator handoff (see [docs/research-platform/DATA-ACCESS.md](docs/research-platform/DATA-ACCESS.md)).

```sh
git clone https://github.com/06-aakash-06/axiom.git && cd axiom
python3 scripts/research_data.py install /path/to/axiom-research-data-v1.zip evaluator-data \
  --sha256 3adf7b02bf847a84063ef09351ce6ca993ee44dfd3fcb11a7c8c03ef8da3c416
cp .env.example .env
# Add GROQ_API_KEY (and optional TAVILY_API_KEY, AXIOM_GROQ_MODEL=qwen/qwen3.8-27b) to .env
docker compose up --build --wait
```

Open [http://127.0.0.1:8765/ask](http://127.0.0.1:8765/ask). Native setup without Docker:

```sh
python3.13 -m venv .venv
.venv/bin/python -m pip install --no-deps -r requirements.lock
.venv/bin/python scripts/research_start.py
```

## Four Mandatory CPI Reference Pairs & Data Vintage

Frozen benchmark snapshot (`cpi.sqlite` SHA-256 `21d3c57753ad6f5fa68ee6323d5a4f536f3efe4c6616fd09bcdcfebe3e3bdf6a`) and archived **November 12, 2026 MoSPI release** match all four reference pairs exactly:

| Period | Geography | Category (Combined, Current, Base 2024) | Frozen / Release Index | Frozen / Release YoY | Fresh eSankhyiki API |
| --- | --- | --- | ---: | ---: | --- |
| `2026-10` | All India | `CPI (General)` | `110.05` | `6.09%` | **`110.06`** / `6.09%` *(vintage difference)* |
| `2026-09` | All India | `CPI (General)` | `109.49` | `5.54%` | `109.49` / `5.54%` |
| `2026-10` | All India | `Food and beverages` | `112.78` | `8.51%` | `112.78` / `8.51%` |
| `2026-10` | Tamil Nadu | `CPI (General)` | `111.01` | `7.29%` | `111.01` / `7.29%` |

Both the frozen release (`110.05`) and the newer publisher API response (`110.06`) report **`6.09%`** inflation for October 2026 national headline CPI. Axiom preserves the frozen benchmark snapshot and its hashes without modification; the publisher's reason for the `0.01` index-point discrepancy is not established in the inspected artifacts.

## Model & Environment Configuration

| Variable | Description | Default |
| --- | --- | --- |
| `GROQ_API_KEY` | GroqCloud API key (loaded externally; never committed) | Unset |
| `TAVILY_API_KEY` | Optional Tavily API key for hybrid web research | Unset |
| `AXIOM_CPI_PROVIDER` | Planner backend (`groq` or `ollama`) | `groq` |
| `AXIOM_GROQ_MODEL` | Groq model ID (`qwen/qwen3.8-27b`, `openai/gpt-oss-20b`, `openai/gpt-oss-120b`) | `openai/gpt-oss-120b` (`MODEL_ID` constant; set `qwen/qwen3.8-27b` for recommended config) |
| `AXIOM_CPI_ONLY` | Restrict deployment to MoSPI Category A CPI only (`1`/`0`) | `0` |
| `AXIOM_DEMO_TOKEN` | Shared evaluator access token enforced on HTML views and API reads/writes | Unset |
| `AXIOM_RATE_LIMIT_RPM` | Per-IP `POST` rate limit on job and auth endpoints | `20` (in `.env.example`) |
| `AXIOM_ALLOWED_HOSTS` | Allowed `Host` headers behind a reverse proxy | Loopback-only |
| `AXIOM_ALLOWED_ORIGINS` | Allowed CORS `Origin` headers | Loopback-only |
| `AXIOM_BUILD_SHA` | Non-sensitive build SHA exposed on `/health` (auto-reads `RENDER_GIT_COMMIT` on Render) | `local` |

## Testing & Verification

```sh
python -m pytest -q tests/test_analytical_contracts.py tests/test_cpi_analytics.py \
  tests/test_semantic_planner.py tests/test_hybrid_stream.py tests/test_research_claims.py \
  tests/test_research_workspace.py tests/test_phase9g2_graph.py tests/test_research_web.py \
  tests/test_cloud_deployment.py
```

No secrets, raw private datasets, model weights, or private benchmark ground-truth answers are committed to this repository.

## Known Limitations

- **External explanatory coverage:** Historical hybrid claim verification supported only `1/17` claims (`0/5` Q10, `1/12` Q11) because undated/off-scope web passages are rejected rather than overclaimed.
- **Data redistribution:** Only MoSPI Category A CPI is authorized for public CPI-only hosting; Kerala DES and PPAC captures remain private for authorized local evaluation.
- **Single-tenant demo auth:** `AXIOM_DEMO_TOKEN` gates evaluator access across all routes and API endpoints; it is not multi-tenant per-user RBAC.
- **Compound intents:** Single `PlanV1` execution handles one primary operation/measure at a time and clarifies explicit compound requests (e.g., count + list, or mixed index + YoY).
- **Observational scope:** Axiom measures association and arithmetic decomposition; it does not identify causal economic effects.

## AI Coding Assistant Disclosure

AI coding assistants (Codex and Antigravity / Gemini) were used during repository development, refactoring, test authoring, remediation, documentation drafting, and verification orchestration. All architectural boundaries, security exclusions, benchmark evaluations, and outgoing public diffs were reviewed against the actual implementation and reproducible test runs.
