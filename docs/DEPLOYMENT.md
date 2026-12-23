# Axiom Deployment Guide

Start at the [evaluator Overview](https://axiom-demo-20wr.onrender.com/). The [demo runbook](release/EVALUATOR-DEMO.md) covers recorded walkthroughs, live CPI queries and authorized full mode.

## Architecture

Axiom runs cleanly in **two modes** from the same containerized Python 3.13 service (`Dockerfile` + `scripts/research_start.py` + `src/axiom/local_ui.py`):

1. **Public CPI-Only Hosted Mode (`AXIOM_CPI_ONLY=1` on Render Free, ₹0/mo):**
   - Provisions only **MoSPI Category A CPI data** (`cpi.sqlite`, `data/raw/cpi/`, `current_filters.json`, `weights.xlsx`).
   - Serves `/ask` (structured CPI series picker + optional natural-language CPI planning when provider keys are configured), `/auth`, `/health` (with non-sensitive `build` SHA), `/research/catalogue?dataset=cpi`, and `/research/jobs`.
   - Disables non-CPI datasets (`422`) and Transport workbench routes (`503`).
   - Requires `AXIOM_DEMO_TOKEN` across `/ask`, `/research/jobs`, `/research/catalogue`, and `/workbench/run` when configured (`302 /auth` for HTML, `401` JSON for API endpoints).
2. **Local Full Mode (`AXIOM_CPI_ONLY=0`, Docker Compose):**
   - Mounts the authorized private bundle (`axiom-research-data-v1.zip` or `evaluator-bundle-v2`) read-only at `/captures`.
   - Enables all datasets (MoSPI CPI, OEA WPI, PPAC, Kerala DES #85/#86 & Agri), `/demo`, `/live` (with host Ollama `ministral-3:8b-instruct-2512-q4_K_M`), `/graph`, and `/explore`.

## Environment Variables

Copy `.env.example` to `.env` for local Docker Compose, or set secrets in the Render dashboard:

| Variable | Purpose | Default / Example |
| --- | --- | --- |
| `GROQ_API_KEY` | GroqCloud API key for semantic proposal model | Required for `AXIOM_CPI_PROVIDER=groq` |
| `AXIOM_GROQ_MODEL` | Groq model ID (`qwen/qwen3.8-27b`, `openai/gpt-oss-20b`, `openai/gpt-oss-120b`) | `openai/gpt-oss-120b` (`qwen/qwen3.8-27b` recommended) |
| `TAVILY_API_KEY` | Tavily API key for hybrid web research | Optional; disables live web search if unset |
| `AXIOM_CPI_PROVIDER` | Planner provider (`groq` or `ollama`) | `groq` |
| `AXIOM_CPI_ONLY` | Restrict routes/catalogue/engine to MoSPI CPI only | `0` (`1` in `render.yaml`) |
| `AXIOM_CPI_ONLY_URL` | Optional URL to bootstrap MoSPI Category A CPI-only bundle | Unset |
| `AXIOM_CPI_ONLY_SHA256` | Required SHA-256 verification digest for `AXIOM_CPI_ONLY_URL` | Unset |
| `AXIOM_BUNDLE_ROOT` | Path to validated capture bundle inside container | `/captures` |
| `AXIOM_RUNTIME_ROOT` | Persistent runtime state directory | `/var/lib/axiom` |
| `AXIOM_ALLOWED_HOSTS` | Comma-separated allowed `Host` headers (cloud proxy) | Loopback-only |
| `AXIOM_ALLOWED_ORIGINS` | Comma-separated allowed `Origin` headers (CORS) | Loopback-only |
| `AXIOM_TRUST_FORWARDED_PROTO` | Trust `X-Forwarded-Proto: https` for `Secure` auth cookie | `0` (`1` behind TLS proxy) |
| `AXIOM_RATE_LIMIT_RPM` | Per-IP `POST` requests per minute on job & auth endpoints | `20` (in `.env.example`) |
| `AXIOM_DEMO_TOKEN` | Shared evaluator token (`X-Axiom-Demo-Token` header or `axiom_demo_token` cookie) | Unset |
| `AXIOM_BUILD_SHA` | Non-sensitive build SHA exposed on `/health` (falls back to `RENDER_GIT_COMMIT`) | `local` |

## Request Size & Access Guards

- `POST /research/jobs`: **4,096 bytes** maximum for `natural`, `model`, and `confirm` modes; **65,536 bytes** maximum strictly for `structured` typed `PlanV1` payloads (accommodating legitimate weighted baskets such as Q3 at 15,496 bytes).
- `GET /research/jobs`, `GET /research/catalogue`, `GET /workbench/run`: require valid `AXIOM_DEMO_TOKEN` whenever configured (`401` otherwise).
- `GET /health`: open, returns `{"status": "ready", "mode": "cpi_only"|"full", "build": "<sha>"}` with zero secrets or private paths.

## Local Full-Mode Deployment

```sh
cp .env.example .env
# Populate GROQ_API_KEY, AXIOM_GROQ_MODEL=qwen/qwen3.8-27b, TAVILY_API_KEY, and AXIOM_DATA_DIR
docker compose up --build --wait
curl -sf http://127.0.0.1:8765/health
```

## Public Cloud Deployment (Render Free — ₹0 / Month)

1. Push the reviewed clean public release squash to `origin/main` on GitHub (`https://github.com/06-aakash-06/axiom`). Never push `outputs/final-benchmark/ground-truth/` or private datasets.
2. Render deploys `render.yaml` (`plan: free`, `runtime: docker`, 512 MB RAM, ephemeral disk, auto-sleep after 15 min idle, ~30–50 s cold start).
3. Configure in Render dashboard: `AXIOM_CPI_ONLY=1`, `AXIOM_ALLOWED_HOSTS=axiom-demo-20wr.onrender.com`, `AXIOM_TRUST_FORWARDED_PROTO=1`, `AXIOM_DEMO_TOKEN`, `AXIOM_GROQ_MODEL=qwen/qwen3.8-27b`, and optional `GROQ_API_KEY`, `AXIOM_CPI_ONLY_URL`, `AXIOM_CPI_ONLY_SHA256`.
4. Verify:
   - `GET /health` returns HTTP 200 with `mode: "cpi_only"` and matching `build` SHA.
   - `GET /ask` redirects to `/auth` (302) when `AXIOM_DEMO_TOKEN` is set.
   - Unlocking `/auth` and browsing `/research/catalogue?dataset=cpi&search=GENERAL` returns real CPI series and completes a browser structured lookup.
   - `GET /research/catalogue?dataset=kerala_des&search=carrot` returns `422` and `GET /demo` returns `503`.

## Hosting Cost Summary

| Component | Tier | Estimated Cost |
| --- | --- | --- |
| Render Web Service (`render.yaml`) | Free (512 MB RAM, ephemeral disk) | **₹0 / month** |
| GroqCloud API (`curl_exchange`) | Free tier | **₹0 / month** |
| Tavily Search API | Optional free tier | **₹0 / month** |
