# Axiom Deployment Guide

## Architecture

Axiom runs as a **Vercel edge/rewrite frontend** paired with a **containerized Python 3.13 backend** (`Dockerfile` + `scripts/research_start.py`):

```text
Evaluator Browser (HTTPS)
   │
   ▼
Vercel Edge (`vercel.json` rewrites /:path* -> backend)
   │  (same-origin TLS, zero browser CORS friction)
   ▼
Container Backend (`src/axiom/local_ui.py` on port 8765, ThreadingTCPServer)
   ├── /captures (read-only authorized data bundle)
   ├── /var/lib/axiom (persistent SQLite state & external evidence cache)
   ├── GroqCloud API (`GROQ_API_KEY`, `openai/gpt-oss-120b` planner)
   └── Tavily Search (`TAVILY_API_KEY`, official/research web retrieval)
```

Because `src/axiom/local_ui.py` serves `/ask`, `/demo`, `/live`, static assets (`/research.js`, `/research.css`, `/workbench.js`), and JSON APIs (`/research/jobs`, `/research/catalogue`, `/workbench/run`, `/health`) from one process, proxying through `vercel.json` preserves all interactive views, session cookies, and plan-confirmation flows without rewriting the UI.

## Environment Variables

Copy `.env.example` to `.env` for local Docker Compose, or set secrets in your hosting provider:

| Variable | Purpose | Default / Example |
|---|---|---|
| `GROQ_API_KEY` | GroqCloud API key for `openai/gpt-oss-120b` planner | Required for `AXIOM_CPI_PROVIDER=groq` |
| `TAVILY_API_KEY` | Tavily API key for hybrid web research | Optional; disables live web search if unset |
| `AXIOM_CPI_PROVIDER` | Planner provider (`groq` or `ollama`) | `groq` |
| `AXIOM_BUNDLE_ROOT` | Path to validated capture bundle inside container | `/captures` |
| `AXIOM_RUNTIME_ROOT` | Persistent runtime state directory | `/var/lib/axiom` |
| `AXIOM_ALLOWED_HOSTS` | Comma-separated allowed `Host` headers (cloud proxy) | Unset (loopback-only) |
| `AXIOM_ALLOWED_ORIGINS` | Comma-separated allowed `Origin` headers (CORS) | Unset (loopback-only) |
| `AXIOM_RATE_LIMIT_RPM` | Per-IP `POST` requests per minute on `/research/jobs` & `/workbench/run` | `20` (unset = disabled) |
| `AXIOM_DEMO_TOKEN` | Optional shared evaluator token (`X-Axiom-Demo-Token` or cookie) | Unset (no token gate) |

## Authorized Data Provisioning

The capture bundle is **not** included in the public repository or Docker image because Kerala DES and PPAC captures lack blanket public redistribution rights (see [DATA-ACCESS.md](research-platform/DATA-ACCESS.md)). Provision the authorized bundle onto a private read-only volume mounted at `/captures` before starting the backend.

## Local Container Deployment

```sh
cp .env.example .env
# Populate GROQ_API_KEY, TAVILY_API_KEY, and AXIOM_DATA_DIR in .env
docker compose up --build --wait
curl -sf http://127.0.0.1:8765/health
```

## Hosting Comparison: Render Free vs Fly.io (₹0 Constraint)

| Dimension | Render Free Web Service (`render.yaml`) | Fly.io (`fly.toml`) |
|---|---|---|
| **Cost / Billing** | **₹0 / month** (no credit card required) | Requires credit card / billing activation; risk of overage charges |
| **RAM** | **512 MB** (verified: Axiom uses **46.1 MiB** idle, **59.3 MiB** post-execution) | 256 MB–2 GB (paid) |
| **Cold Starts** | Spins down after 15 min idle (~30–50s wake-up) | Auto-stop/auto-start (~2–5s wake-up, paid) |
| **Storage** | Ephemeral only (no free persistent disk) | Persistent volumes (paid) |
| **HTTP Timeouts** | 100s per HTTP request; compatible with Axiom's `202` async job + polling | 60s default |
| **Recommendation** | **Recommended for ₹0 hosted demo** (serves UI + backend together) | Alternative if paid hosting is approved later |

## Cloud Deployment (Render Free — ₹0, Single Service)

1. Push the clean public release commit to GitHub (see safe publication strategy; never push `outputs/final-benchmark/ground-truth/` to `main`).
2. Connect the repository in Render using `render.yaml` (`plan: free`, `runtime: docker`).
3. Set `GROQ_API_KEY`, `TAVILY_API_KEY`, `AXIOM_DEMO_TOKEN`, and `AXIOM_ALLOWED_HOSTS=<your-app>.onrender.com` in Render's environment dashboard.
4. **Data Provisioning Constraint:** Because Render Free has no persistent disk and Kerala DES/PPAC captures lack blanket public redistribution rights, a public hosted demo must provision **only MoSPI Category A CPI data** (`cpi.sqlite`, `data/raw/cpi/`, `current_filters.json`, `weights.xlsx`). Complete multi-dataset evaluation (including Kerala DES and PPAC) runs locally via `docker compose up --build --wait`.
5. *(Optional)* If you also front the service with Vercel Hobby (`$0/mo`), set `vercel.json`'s destination to your Render URL and add the Vercel hostname to `AXIOM_ALLOWED_HOSTS` and `AXIOM_ALLOWED_ORIGINS`.

## Estimated Monthly Hosting Costs

| Component | Tier | Estimated Cost |
|---|---|---|
| Render Web Service (`render.yaml`) | Free (512 MB RAM, ephemeral disk) | **₹0 / month** |
| Vercel Frontend (`vercel.json`, optional) | Hobby | **₹0 / month** |
| GroqCloud & Tavily APIs | Free tier (protected by `AXIOM_RATE_LIMIT_RPM` & `AXIOM_DEMO_TOKEN`) | **₹0 / month** |
MDEOF
Overwrite:true,Path: