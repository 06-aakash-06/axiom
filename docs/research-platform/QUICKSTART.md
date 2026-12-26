# Evaluator Quickstart

This quickstart describes the hosted CPI-only experience and authorized local setup with no committed secrets. For the full public deliverable index, start with [README.md](../../README.md) and [docs/final/AGENTS.md](../final/AGENTS.md).

## 1. Public Online Demo (No Setup Required)

- **CPI-Only Hosted Demo (Render Free):** [https://axiom-demo-20wr.onrender.com/ask](https://axiom-demo-20wr.onrender.com/ask)
  - Check `https://axiom-demo-20wr.onrender.com/health` for `mode: "cpi_only"` and the deployed `build` commit SHA.
  - Cold start takes ~30–50 seconds after 15 minutes of idle time.
  - Unlock with the evaluator token if `AXIOM_DEMO_TOKEN` is enabled, expand **Structured scope selection**, pick **MoSPI CPI**, search `GENERAL`, select a series, enter `2026-10`, and click **Run selected scope**.

Structured scope selection runs without a model call. Natural-language planning requires an available configured model provider. The frozen GitHub release has no public CPI data bundle; local reproduction requires an authorized matching bundle.

## 2. Full-Mode Local Setup (All Datasets + Graph + Transport Replay)

**Prerequisites:** Python 3.13, Poppler (`pdftotext`), and Docker with Compose. Obtain the private capture bundle (`axiom-research-data-v1.zip` or `evaluator-bundle-v2`) through the authorized evaluator handoff (see [DATA-ACCESS.md](DATA-ACCESS.md)).

```sh
# 1. Clone the public repository
git clone https://github.com/06-aakash-06/axiom.git
cd axiom

# 2. Install the authorized data bundle outside Git
python3 scripts/research_data.py install /path/to/axiom-research-data-v1.zip evaluator-data \
  --sha256 3adf7b02bf847a84063ef09351ce6ca993ee44dfd3fcb11a7c8c03ef8da3c416

# 3. Configure environment (never commit .env)
cp .env.example .env
# Optional: set GROQ_API_KEY, AXIOM_GROQ_MODEL=qwen/qwen3.8-27b, and TAVILY_API_KEY

# 4. Build and start
docker compose up --build --wait
```

Verify health:

```sh
curl -sf http://127.0.0.1:8765/health
```

## 3. Recommended Evaluator Walkthrough

1. **Research Workspace (`http://127.0.0.1:8765/ask`):** Try a CPI question (natural language if `GROQ_API_KEY` is set, or **Structured scope selection** with zero model calls). Inspect SQL, coverage, warnings, and source receipts.
2. **Kerala Investigation (`http://127.0.0.1:8765/ask`):** Run *"Sensitivity of the correlation between CPI Carrot and DES #86 Carrot monthly changes in Kerala Combined Current from January 2025 to October 2026."* Verify 44 observations, 21 pairs, `r = 0.9728`, sensitivity `r = 0.9696` (excl. June 2025).
3. **Transport Recorded Replay (`http://127.0.0.1:8765/demo?stage=findings`):** Works with zero model calls; inspect the 10 evidence obligations, inflation accounting (`+0.8374 pp`), reviewed graph edge `Pb996adc6c1ef`, and causal negative control.
4. **Live Transport (`http://127.0.0.1:8765/live`):** Requires host Ollama with `ollama pull ministral-3:8b-instruct-2512-q4_K_M`.
5. **Semantic Graph (`http://127.0.0.1:8765/graph`):** Traverse canonical native aliases and inspect authority tiers.
6. **CPI Lookup (`http://127.0.0.1:8765/explore`):** Check October 2026 national headline CPI provenance.

## 4. Native Setup (Without Docker)

```sh
python3.13 -m venv .venv
.venv/bin/python -m pip install --no-deps -r requirements.lock
.venv/bin/python scripts/research_start.py
```

Configure `AXIOM_PORT`, `AXIOM_BUNDLE_ROOT`, `AXIOM_RUNTIME_ROOT`, `AXIOM_CPI_PROVIDER`, `AXIOM_GROQ_MODEL`, and `AXIOM_OLLAMA_URL` as needed.

## 5. Run Verification Tests

```sh
.venv/bin/python -m pytest -q tests/test_analytical_contracts.py tests/test_cpi_analytics.py \
  tests/test_semantic_planner.py tests/test_hybrid_stream.py tests/test_research_claims.py \
  tests/test_research_workspace.py tests/test_phase9g2_graph.py tests/test_research_web.py \
  tests/test_cloud_deployment.py
```
