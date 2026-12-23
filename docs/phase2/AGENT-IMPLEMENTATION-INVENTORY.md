# Agent and Deterministic Component Inventory

> **Superseded notice:** Earlier revisions pinned `openai/gpt-oss-120b` as the sole Groq model with fixed 60-second spacing. That configuration was superseded by `04b1298` (`qwen/qwen3.8-27b`, `openai/gpt-oss-20b`, `openai/gpt-oss-120b` with `quota_aware=True` via `AXIOM_GROQ_MODEL`) and remediated in `ab67a3f`.
>
> For the **complete, exclusive granular agent documentation** (architecture diagrams, sequence diagrams, exact source files/classes/functions, schemas, prompts, budgets, execution traces, and evaluation evidence), see **[docs/final/AGENTS.md](../final/AGENTS.md)**.

## Quick Summary Table

| Component | Type | Primary Source Modules | Model / Config | Authority |
| --- | --- | --- | --- | --- |
| **CPI Semantic Proposal Model** | Model-driven role | `src/axiom/semantic_planner.py`, `src/axiom/groq_provider.py`, `src/axiom/semantic_providers.py` | Groq: recommended `AXIOM_GROQ_MODEL=qwen/qwen3.8-27b` (code-level `MODEL_ID` default `openai/gpt-oss-120b`; `gpt-oss-20b` also supported; `quota_aware=True`, `curl_exchange`), or Ollama | Proposes 3-field JSON only (`operation`, `concepts`, `ambiguities`). Zero SQL/verify/review authority. |
| **Transport Specialist Stages** | Model-driven specialist | `src/axiom/investigation_agent.py`, `src/axiom/investigation_workbench.py`, `src/axiom/graph_reader.py` | Local Ollama `ministral-3:8b-instruct-2512-q4_K_M` | 5 bounded enum-constrained slots under deterministic 10-obligation controller. |
| **Semantic Governance Roles** | Offline/lab model-driven roles | `src/axiom/semantic_agent.py`, `src/axiom/semantic_governance.py` | Configurable `ProposalProvider` | Draft candidate exploration & adjudication only; cannot publish without human review. |
| **Deterministic Semantic Binder** | Deterministic service | `src/axiom/semantic_planner.py`, `src/axiom/semantic_catalogue.py`, `src/axiom/cpi_conventions.py`, `src/axiom/analytical_contracts.py` | No LLM | Reconciles proposal + original text into typed `PlanV1`; enforces geo, Back-series, compound-intent, and budget guards. |
| **ResearchJobs & Coordinator** | Deterministic service | `src/axiom/research_jobs.py`, `src/axiom/research_coordinator.py`, `src/axiom/research_integration.py` | No LLM | Job queue, confirmation gate, bounded HTTP body caps (4 KiB / 64 KiB structured), token auth enforcement, CPI-only restriction. |
| **Analytical Compiler & Engine** | Deterministic service | `src/axiom/cpi_query_compiler.py`, `src/axiom/cpi_analytics.py`, `src/axiom/cpi_workbook_weights.py` | No LLM | Read-only SQLite (`?mode=ro&immutable=1` + authorizer), Annexure 5.3d workbook weights, `Decimal` math. |
| **Quantitative Verifier** | Deterministic service | `src/axiom/quantitative_verifier.py`, `src/axiom/cpi_analytics_verify.py` | No LLM | Independent SQL & raw publisher byte/hash replay; authorizes analytical obligations. |
| **External Research & Claim Verifier** | Deterministic service | `src/axiom/research_web.py`, `src/axiom/research_claims.py` | No LLM (Tavily API) | Domain allowlist, isolated HTTPS/PDF fetch, verbatim quote + geo/period checks, causal restraint. |
| **Completion Gate** | Deterministic service | `src/axiom/research_gate.py` | No LLM | Maps verifier attestations + claim reports + obligations into `answered`, `partial`, or `failed`. |
| **Human-Reviewed Semantic Graph** | Store + human authority | `src/axiom/semantic_store.py`, `src/axiom/semantic_governance.py`, `src/axiom/graph_neighborhood.py` | No LLM | Immutable graph versions & human `publish`/`reject`/`leave_unresolved` decisions. |
