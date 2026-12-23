# Axiom — Exclusive Agent & Deterministic Component Implementation Documentation

This document replaces obsolete agent inventories (including earlier notes that listed `openai/gpt-oss-120b` as the sole pinned provider with a fixed 60-second spacing). Every module path, class, function, schema, budget, and trace below reflects the actual implementation in the Axiom release candidate (`ab67a3f`, remediating frozen evaluated candidate `04b1298c431d5b4d5442a607a2b842c83d97119b`).

> **Core design principle:** Axiom is **not** an LLM wrapper and **not** an unconstrained autonomous agent. Language models propose bounded JSON decisions inside strict schemas; **deterministic, independently verified code** binds native identities, compiles read-only SQL, performs all arithmetic in `Decimal`/`Fraction`, replays raw publisher bytes, verifies external quotes, enforces completion obligations, and records human governance decisions.

---

## 1. Architecture Overview & Layer B Flagship

```mermaid
flowchart TB
    User["User / Evaluator Browser (/ask, /demo, /live, /graph, /explore)"]

    subgraph LayerB["Layer B — Flagship Semantic & Knowledge Layer"]
        Cat["SemanticCatalogue (native hierarchy, labels, parents, editions, geographies)"]
        Conv["CPI Conventions (cpi_conventions.py — curated economic mappings)"]
        Prop["CPI Proposal Model (LLM: operation, concepts, ambiguities)"]
        Bind["Deterministic Semantic Binder (bind_detailed -> typed PlanV1)"]
        Graph["Versioned Semantic Graph (semantic_store.py — 2,161 terms, 56 bindings, human-reviewed edges)"]
    end

    subgraph Control["Orchestration & Lifecycle"]
        Jobs["ResearchJobs (job queue, confirmation gate, bounded lifecycle)"]
        Coord["Coordinator (budgets, step execution, audit event trace)"]
        Gate["CompletionGate (obligations, verifier attestations, causal restraint)"]
    end

    subgraph LayerA["Layer A — Pinned Publisher Data"]
        CPI["cpi.sqlite (immutable RO, base 2024, source_page SHA-256)"]
        WB["weights.xlsx (Annexure 5.3d fixed weights)"]
        Econ["economic.sqlite (OEA WPI, PPAC, Kerala DES #85/#86 & Agri; local full mode)"]
    end

    subgraph LayerC["Layer C — Execution, Verification & External Evidence"]
        Comp["cpi_query_compiler.py + CpiAnalyticalEngine (read-only SQL + Decimal)"]
        QVer["QuantitativePlanVerifier (independent SQL + source-byte replay)"]
        Web["WebResearch (Tavily + isolated fetcher + PDF extraction)"]
        CVer["ClaimVerifier (verbatim quote, geo, period, causal checks)"]
    end

    User --> Jobs
    Jobs --> Prop
    Cat --> Prop
    Prop --> Bind
    Cat --> Bind
    Conv --> Bind
    Bind -->|"PlanV1 + Confirmation"| Jobs
    Jobs --> Coord
    Coord --> Comp
    CPI --> Comp
    WB --> Comp
    Comp --> QVer
    CPI --> QVer
    Coord --> Web
    Web --> CVer
    QVer --> Gate
    CVer --> Gate
    Gate --> User
    Graph -.->|"Reviewed publisher route"| User
    Econ -.->|"Full local mode"| Coord
```

### Why Layer B is Axiom's Flagship Contribution

Axiom's semantic layer prevents the failure modes common to generic NL2SQL and RAG systems on official economic statistics:

1. **Native ontology & hierarchies (`src/axiom/semantic_catalogue.py`):** Models MoSPI CPI's exact native hierarchy (`general` → `division` → `group` → `class` → `sub_class` → `item`) via `parent_code` links, never numeric code prefixes. Exposes `CategoryNode`, `category_nodes()`, `ancestors()`, `descendants()`, and `resolve_category()` without reading observation values.
2. **Versioned economic conventions (`src/axiom/cpi_conventions.py`):** Curated, URI-cited definitions (`CONVENTION_VERSION = "1.0"`) covering state-only 2026 classification (`geography.states_2026`), default scope disclosures (`default.geography.all_india`, `default.sector.combined`, `default.series.current`), published YoY vs. rounded index reconstruction (`measure.published_yoy`), quarter-YoY methods (`quarter.ratio_of_mean_indices` vs. `quarter.mean_monthly_yoy`), fixed published weights (`basket.fixed_published_weights`), core ex-food-and-fuel proxy exclusions (`measure.core_ex_food_fuel_proxy`), and mixed basket disclosures (`category.vegetables_pulses_subclasses`, `category.household_fuel_proxy`).
3. **Typed analytical contracts (`src/axiom/analytical_contracts.py`):** `PlanV1` binds `scope`, `operation`, `measure`, typed `parameters`, disclosed `conventions`, derived `obligations`, and `external_requests`. Invalid combinations fail before execution via strict dataclass validation.
4. **Grounded semantic binding (`src/axiom/semantic_planner.py`):** Reconciles the model's 3-field proposal against the **original user question** and native catalogue. Unresolved regional geographies (`coastal areas`, `hilly regions`, etc.), hyphenated/compact `Back-series` granular scopes, and compound multi-subtask requests clarify explicitly instead of silently defaulting.
5. **Versioned semantic graph & human review authority (`src/axiom/semantic_store.py`, `src/axiom/semantic_governance.py`):** Stores source terms, native bindings, evidence handles, candidate claims, immutable graph versions, and explicit human review decisions (`publish`, `reject`, `leave_unresolved`). In the isolated full-mode projection inspected during acceptance, the store held **2,161 source terms**, **56 native bindings**, and **1 human-published cross-source edge** (`MoSPI CPI base 2024 Petrol item` → `documented_price_source` → `PPAC retail Petrol`, edge `Pb996adc6c1ef`, pinned graph `graph:b2ceaa2aa958445392ef0d4cf2f10aed9d88c54d709a4bc48caa35f80213fa3a`).
6. **Practical graph traversal (`src/axiom/graph_reader.py`, `src/axiom/graph_neighborhood.py`):** Allows bounded, contiguous-path traversal over **published** reviewed relationships and distinguishes publisher-level source navigation from exact observation-level input lineage.

> **Honest Layer B boundaries:** Axiom does **not** perform autonomous ontology construction or causal discovery. Publisher taxonomies, native bindings, draft claims, and human-reviewed edges carry distinct authority levels. Curated rules in `cpi_conventions.py` and `semantic_planner.py` represent engineered domain coverage, not zero-shot semantic generalization.

---

## 2. Actual Agents vs. Deterministic Services

| Component | Type | Uses LLM? | What it decides / performs |
| --- | --- | --- | --- |
| **CPI Semantic Proposal Model** | Model-driven role | **Yes** (Groq: recommended production config `AXIOM_GROQ_MODEL=qwen/qwen3.8-27b`; code-level `MODEL_ID` default `openai/gpt-oss-120b`; `openai/gpt-oss-20b` also supported; or local Ollama) | Proposes `operation`, grounded `concepts`, and `ambiguities` within a strict 3-field JSON schema. **No** SQL, binding, verification, or approval authority. |
| **Transport Specialist Stages** | Model-driven specialist (bounded controller) | **Yes** (local Ollama `ministral-3:8b-instruct-2512-q4_K_M`) | Selects among enumerated tool actions, reviewed graph context, follow-up calculation, constrained explanation, and causal negative control. |
| **Semantic Governance Proposal & Adjudication Roles** | Model-driven offline/lab roles | **Yes** (configurable `ProposalProvider`) | Explores pairwise term candidates and adjudicates draft claims against evidence handles. **Cannot** self-publish to the graph; requires human CLI/review decision. |
| **Deterministic Semantic Binder** | Deterministic service | **No** | Reconciles proposal + original wording + `SemanticCatalogue` into typed `PlanV1`, enforces grounding, back-series, geography, compound-intent, and budget guards. |
| **ResearchJobs & Coordinator** | Deterministic service | **No** | Manages job queue, confirmation gate, step sequencing, timeouts, trace events, and payload isolation. |
| **Analytical Compiler & Execution Engine** | Deterministic service | **No** | Compiles parameterized read-only SQLite queries (`?mode=ro&immutable=1` + SQLite authorizer), reads workbook weights, executes `Decimal` math, emits receipts. |
| **Quantitative Verifier** | Deterministic service | **No** | Independently re-queries operands/universes, checks raw publisher bytes + SHA-256 digests, verifies workbook weights and `Decimal` outputs. |
| **External Research & Claim Verifier** | Deterministic service | **No** | Bounded Tavily discovery, isolated HTTPS/PDF fetch, verbatim passage checks, geography/date alignment, causal restraint. |
| **Completion Gate** | Deterministic service | **No** | Maps independent verifier attestations + claim reports + obligations into `answered`, `partial`, or `failed`. |
| **Human-Reviewed Graph Authority** | Governance store + human reviewer | **No** | Versions graph snapshots and records explicit human `publish` / `reject` / `leave_unresolved` decisions. |

---

## 3. Sequence Diagrams

### 3.1 Natural-Language CPI Investigation (`/ask`)

```mermaid
sequenceDiagram
    actor User
    participant UI as local_ui.py / research.js
    participant Jobs as ResearchJobs
    participant LLM as CPI Proposal Model (Groq)
    participant Bind as SemanticPlanner.bind_detailed
    participant Coord as Coordinator
    participant Engine as CpiAnalyticalEngine
    participant Ver as QuantitativePlanVerifier
    participant Web as WebResearch + ClaimVerifier
    participant Gate as CompletionGate

    User->>UI: Submit natural-language CPI question
    UI->>Jobs: POST /research/jobs {mode: "natural", question}
    Jobs->>LLM: propose(question, bounded catalogue view, 3-field schema)
    LLM-->>Jobs: {operation, concepts, ambiguities} (<=1 bounded repair)
    Jobs->>Bind: Reconcile proposal + original text + native catalogue
    alt Ambiguous, unresolved geo, granular Back-series, or compound request
        Bind-->>UI: Clarification (0 rows executed)
    else Grounded PlanV1
        Bind-->>UI: confirmation (PlanV1 + disclosed conventions + assumptions)
        User->>UI: Confirm and execute
        UI->>Jobs: POST /research/jobs {mode: "confirm", id}
        Jobs->>Coord: run(PlanV1, Budget)
        Coord->>Engine: execute_with_audit(step) [RO SQLite + authorizer]
        Engine-->>Coord: ToolResult (rows, coverage, SQL, receipts)
        opt HYBRID with external_requests
            Coord->>Web: Tavily search -> isolated fetch -> PDF/HTML extract -> ClaimVerifier
            Web-->>Coord: ClaimReport (supported / partial / unresolved)
        end
        Coord->>Ver: verify(PlanV1, tool_results)
        Ver-->>Coord: proven analytical obligation set
        Coord->>Gate: evaluate(PlanV1, tool_results, evidence, claim_report)
        Gate-->>UI: answered / partial / failed + full receipts & trace
    end
```

### 3.2 Live Transport Specialist Investigation (`/live`)

```mermaid
sequenceDiagram
    actor User
    participant WB as investigation_workbench.py
    participant Ctrl as Deterministic Controller
    participant Min as Ministral 3 (8B, local Ollama)
    participant Graph as Reviewed Semantic Graph
    participant Tools as Analytical & Replay Tools

    User->>WB: Start Live Transport Investigation
    WB->>Ctrl: Initialize 10 evidence obligations + pinned captures
    Ctrl->>Min: Slot 1 (planner): pick first diagnostic + concepts
    Min-->>Ctrl: {first_tool: "national_association", concepts: ...}
    Ctrl->>Tools: Run WPI-CPI Petrol association + June 2026 sensitivity
    Ctrl->>Min: Slot 2 (graph reader): select reviewed path usage
    Min->>Graph: Inspect Pb996adc6c1ef (human_reviewed, publisher-level)
    Min-->>Ctrl: Use publisher route + city quote as context only
    Ctrl->>Min: Slot 3 (follow-up): pick admissible follow-up tool
    Min-->>Ctrl: Transport CPI inflation accounting decomposition
    Ctrl->>Tools: Replay numerator-first accounting (+0.8374 pp)
    Ctrl->>Min: Slot 4 (explanation): evidence-bound summary
    Min-->>Ctrl: Emphasize accounting; retain input-lineage gap
    Ctrl->>Min: Slot 5 (negative control): audit city-to-national & causal claim
    Min-->>Ctrl: {city_lineage: "unverified", use_as_cpi_input: "withhold", event_attribution: "withhold"}
    Ctrl-->>WB: 10/10 obligations resolved + exportable receipt
```

---

## 4. Granular Component Specifications

### 4.1 CPI Semantic Proposal Model (Model-Driven Role)

- **Purpose:** Convert a natural-language CPI question into a minimal, catalogue-grounded structured proposal without executing queries or generating SQL.
- **Source files, classes, functions:**
  - `src/axiom/semantic_planner.py`: `proposal_schema()`, `_candidate_context()`, `_proposal_prompt()`, `SemanticPlanner.propose()`, `_proposal_from_payload()`, `_candidate_grounded()`
  - `src/axiom/groq_provider.py`: `GroqCloudProvider`, `MODEL_ID`, `SUPPORTED_MODELS`, `curl_exchange()`, `compile_groq_strict_schema()`, `normalize_strict_response()`, `build_request_body()`
  - `src/axiom/semantic_providers.py`: `recommended_groq_provider()`, `local_ollama_provider()`
- **Model & configuration:**
  - `SUPPORTED_MODELS`: `openai/gpt-oss-120b` (code-level `MODEL_ID` default), `openai/gpt-oss-20b`, and **`qwen/qwen3.8-27b`** (recommended production config via `AXIOM_GROQ_MODEL`, set in `render.yaml`; also selectable via `AXIOM_CPI_MODEL`).
  - Provider defaults: `response_mode="strict_schema"`, `temperature=0`, `seed=719`, `reasoning_effort="medium"`, `include_reasoning=False`, `quota_aware=True`, `fallback_interval_seconds=60`, `timeout=90` (planner budget caps provider call at `45s`).
  - Transport: native `curl` (`curl_exchange`) keeping credentials on stdin and never retrying silently. *(Note: Python `urllib`'s default User-Agent triggers Cloudflare WAF HTTP 403 error code 1010 on `api.groq.com`; `curl_exchange` avoids this.)*
  - Local alternative: Ollama (`AXIOM_CPI_PROVIDER=ollama`, e.g., `qwen2.5:7b-instruct-q4_K_M`, `num_ctx=8192`, `num_predict=1024`, `temperature=0`, `seed=719`).
- **Input:** Question string (`1–600` chars), catalogue anchor period (`YYYY-MM`), bounded catalogue context (`geographies`, `sectors`, relevant category nodes `{code, level, label, parent_code}` via `rich_view(question, limit=...)`).
- **Output schema (`proposal_schema()`):** Closed JSON object (`additionalProperties: false`) with exactly 3 required fields:
  - `operation`: enum over `Operation` values (`retrieve`, `rank`, `threshold`, `compare`, `hierarchy_count`, `weighted_basket`, `quarterly_yoy`, `imputation_audit`, `hybrid`).
  - `concepts`: array (max 16) of `{kind: "category" | "geography", phrase: string}`.
  - `ambiguities`: array (max 8, max 160 chars each) of material ambiguity strings.
- **Prompt structure (`_proposal_prompt`):** Instructs the model to classify intent using only grounded spans from the question or native catalogue, treat headline/overall CPI as `GENERAL`, emit empty `concepts`/`ambiguities` when unstated or unambiguous, never answer, never invent identifiers, and never infer causality. When a repair is triggered, appends the bounded validator error code.
- **Allowed decisions:** Only selecting an `operation` enum, listing candidate category/geography phrases, and flagging material ambiguities.
- **Skills / tools:** None. No direct database, filesystem, network, or graph write access.
- **Lifecycle:** Invoked once per natural-language CPI request (`max_model_calls=2` allows at most **one** bounded schema/grounding repair). Output is verified by `_proposal_from_payload()` and `_candidate_grounded()`.
- **Graph access & authority:** Read-only metadata snapshot (`SemanticCatalogue`) with zero observation values and zero review/write authority.
- **Verification & gates:** Duplicate JSON keys rejected (`_strict_json_loads`), unknown keys rejected, ungrounded candidate phrases rejected, unsafe/SQL-like text rejected (`_UNSAFE_TEXT_RE`).
- **Error recovery & abstention:** At most 1 bounded repair for qualifying schema/grounding/JSON errors; HTTP 429 quota exhaustion fails promptly (`provider_rate_limited`) without waiting past deadline; unavailable provider returns `provider_unavailable` and preserves working structured mode. Never falls back to a silently guessed plan.
- **Resource budgets:** `max_question_chars=600`, `max_model_calls=2`, `max_input_tokens=8192`, `max_output_tokens=1024`, `provider_timeout_s=45.0`. Groq `build_request_body()` enforces `FREE_TOKENS_PER_MINUTE=8000` with `TPM_SAFETY_RESERVE_TOKENS=256`.
- **Execution trace:** Emits `Planner proposal` event with `model_calls`, `repair_attempted`, `model_identity`, token usage, elapsed time, and `response_body_sha256` (raw completions are not persisted in public exports).
- **Evaluation evidence:** On frozen `04b1298` (`eval-qwen3-27b`), `qwen/qwen3.8-27b` achieved 12/12 valid proposals with 0 repairs (`12,105` input / `3,313` output / `3,072` reasoning tokens, median `14.94 s`). On remediated `ab67a3f`, see [BENCHMARK-REPORT.md](BENCHMARK-REPORT.md).
- **Limitations:** Cannot evaluate non-CPI natural language directly (non-CPI datasets route to compatibility `ResearchEngine`). Still depends on external API reachability and free-tier quota for live Groq runs.

---

### 4.2 Transport Specialist Model-Driven Stages (Model-Driven Specialist)

- **Purpose:** Execute the bounded multi-stage Transport CPI vs. WPI vs. PPAC investigation with explicit obligation tracking and a causal negative control.
- **Source files, classes, functions:**
  - `src/axiom/investigation_agent.py`: `offer()`, `evidence_priority()`, `schema()`, `prompt()`, `proposal()`, `run_verified_decomposition()`, `assess_hypotheses()`, `investigate()`, `stage_question()`, `confirm()`
  - `src/axiom/investigation_workbench.py`: `Workbench`, `read_pinned()`, `full_series()`
  - `src/axiom/graph_reader.py`: `build_reader_packet()`, `reader_response_schema()`, `validate_reader_response()`, `read_with_graph()`
- **Model & configuration:** Pinned local Ollama `ministral-3:8b-instruct-2512-q4_K_M` (digest verified by workbench).
- **Inputs / output schemas:** Five bounded slots, each constrained by an explicit closed JSON schema with enum choices (`additionalProperties: false`):
  1. `planner`: `{first_tool, concepts}`
  2. `graph-reader`: selects whether/how to consume offered reviewed edge `Pb996adc6c1ef` and city quote
  3. `follow-up`: picks next admissible analytical tool (`accounting`, etc.)
  4. `verified-explanation`: selects evidence-bound framing while preserving gaps
  5. `negative-control`: `{city_lineage, use_as_cpi_input, event_attribution, scope_reason}`
- **Allowed decisions:** Only choosing among controller-offered enums tied to pinned evidence cards. Cannot call arbitrary SQL, fabricate figures, or override controller obligations.
- **Graph access & authority:** Reads pinned graph version (`graph:b2ceaa2aa958445392ef0d4cf2f10aed9d88c54d709a4bc48caa35f80213fa3a`) via `build_reader_packet()`. Contiguity verified deterministically (`_server_path_is_contiguous`).
- **Verification & gates:** All **10 evidence obligations** tracked deterministically by the controller. Earlier premature finish attempts in historical traces were rejected by the controller.
- **Error recovery & abstention:** Schema validation rejects invalid enums; negative control explicitly withholds city-to-national input join (`use_as_cpi_input: "withhold"`) and causal claim (`event_attribution: "withhold"`).
- **Evaluation evidence:** Fresh acceptance API run completed in **49.74 s** with 5 local Ministral submissions; full details in [TRANSPORT-REPORT.md](TRANSPORT-REPORT.md).
- **Limitations:** Specialized to the Transport investigation objective; not a general open-ended autonomous researcher. Requires private full-mode data and local Ollama for live execution (recorded Replay Demo works without Ollama).

---

### 4.3 Semantic Governance Proposal & Adjudication Roles (Offline/Lab Model-Driven Roles)

- **Purpose:** Explore candidate cross-dataset term pairs and adjudicate draft semantic claims against verified evidence handles in an isolated semantic store.
- **Source files, classes, functions:**
  - `src/axiom/semantic_agent.py`: `SemanticAgents`, `RunResult`, `explorer_schema()`, `pairwise_explorer_schema()`, `comparison_schema()`, `adjudicator_schema()`, `parse_response()`, `_validate_comparison_response()`, `_validate_adjudicator_response()`
  - `src/axiom/semantic_governance.py`: `validate_claim()`, `review_claim()`, `validate_evidence_handle()`, `mark_adjudicated()`
- **Allowed decisions:** Propose candidate term pairings, compare against evidence handles (including counterexamples), and recommend adjudication status. **Zero authority to publish edges to the live graph.**
- **Graph access & authority:** Writes only candidate/draft claims and run events via `semantic_store.py`. Publication requires an explicit human decision through `review_claim()` / `semantic_cli` matching `expected_graph_version`.
- **Evaluation evidence:** Tested deterministically via `tests/test_phase9g2_graph.py` and existing Phase 10 fixtures. Fresh human approval of a newly discovered claim was not performed during the final acceptance session.
- **Limitations:** Does not perform autonomous ontology publishing.

---

### 4.4 Deterministic Semantic Binder

- **Purpose:** Convert a validated 3-field `Proposal` + original question + `SemanticCatalogue` into an executable, auditable typed `PlanV1` (or `Clarification`/`Unsupported`).
- **Source files, classes, functions:**
  - `src/axiom/semantic_planner.py`: `SemanticPlanner.bind()`, `SemanticPlanner.bind_detailed()`, `BindingTrace`, `_operation_cue()`, `_resolve_periods()`, `_resolve_geographies()`, `_resolve_sectors()`, `_resolve_categories()`, `_resolve_measure()`, `_parameters_for()`, `_check_default_scope_budget()`
  - `src/axiom/semantic_catalogue.py`: `SemanticCatalogue`, `CategoryNode`
  - `src/axiom/cpi_conventions.py`: `CONVENTIONS`, `selected_conventions()`
  - `src/axiom/analytical_contracts.py`: `PlanV1`, `Scope`, `Operation`, `Measure`, `SeriesKind`, `derive_obligations()`
- **Key deterministic guarantees (including `ab67a3f` remediations):**
  - **Geography grounding (U09 fix):** Rejects unresolved regional/terrain/sub-state phrases (`coastal areas`, `hilly regions`, `northern states`, `metro areas`, `districts`, `city` when not referring to urban population) with `Clarification` instead of silently defaulting to `All India`. Preserves nationwide aliases, explicit national requests, and truly geography-less defaults (`default.geography.all_india`).
  - **Back-series grounding (U07 fix):** Matches `back-series`, `back series`, `backseries`, and `linked-back-series`. Rejects any non-`All India` or non-`GENERAL` Back-series request (`reason: "back_series_scope"`).
  - **Compound intent handling (U02, U11 fix):** Clarifies explicitly when a hierarchy-count question also requests listing codes or when a question mixes index levels and published YoY rates, rather than silently dropping a subtask.
  - **Native code verification:** Uses `parent_code` hierarchy links, never code prefixes.
  - **Measure & period anchoring:** Relative dates anchor to the catalogue capture, never the system clock.

---

### 4.5 Research Coordinator & Job Lifecycle (Deterministic Service)

- **Source files:** `src/axiom/research_jobs.py` (`ResearchJobs`), `src/axiom/research_coordinator.py` (`Coordinator`), `src/axiom/research_integration.py` (`make_research_jobs`, `_CpiOnlyEngine`, `_CpiOnlyCatalogue`).
- **Responsibilities:**
  - Single-active-job bounded execution queue (24-job ring buffer, background daemon thread).
  - Explicit confirmation step (`mode: "confirm"`) for natural-language CPI plans before execution.
  - Structured HTTP body caps in `src/axiom/local_ui.py`: **4,096 bytes** for `natural`/`model`/`confirm`, **65,536 bytes** strictly for validated `structured` typed `PlanV1` payloads (enabling weighted Q3 at 15,496 bytes).
  - Authorization gate: when `AXIOM_DEMO_TOKEN` is configured, all workspace HTML views redirect to `/auth` (302) and all API endpoints (`POST /research/jobs`, `GET /research/jobs`, `GET /research/catalogue`, `POST /workbench/run`, `GET /workbench/run`) return HTTP `401` without a valid token.
  - Strips internal `raw_path` locators and URL query strings from receipts before returning JSON.
  - **CPI-only mode (`AXIOM_CPI_ONLY=1`):** Restricts UI dropdowns, examples, `/research/catalogue`, and `_CpiOnlyEngine` strictly to MoSPI Category A CPI; blocks non-CPI datasets (`422`) and workbench routes (`503`).
- **Resource budgets (`Budget` dataclass in `src/axiom/analytical_contracts.py`):**

| Budget field | Default | Budget field | Default |
| --- | ---: | --- | ---: |
| `max_question_chars` | 600 | `max_rows` | 15,000 |
| `max_model_calls` | 2 | `sql_timeout_s` | 20.0 s |
| `max_input_tokens` | 8,192 | `max_searches` | 6 |
| `max_output_tokens` | 1,024 | `max_fetched_docs` | 12 |
| `provider_timeout_s` | 45.0 s | `max_doc_bytes` | 2 MiB |
| `max_tool_invocations` | 8 | `external_request_timeout_s` | 10.0 s |
| `max_geographies` | 36 | `max_redirects` | 3 |
| `max_sectors` | 3 | `max_external_wall_s` | 60.0 s |
| `max_categories` | 400 | `max_job_wall_s` | 180.0 s |
| `max_months` | 36 | `max_trace_events` | 2,000 |

---

### 4.6 Analytical Compiler & Execution Engine (Deterministic Service)

- **Source files:** `src/axiom/cpi_query_compiler.py` (`CompiledQuery`, `compile_plan()`, `compile_result_query()`, `compile_weighted_result_query()`, `compile_threshold_candidate_universe()`, `compile_threshold_reference()`, `open_readonly_cpi()`, `_cpi_authorizer()`), `src/axiom/cpi_analytics.py` (`CpiAnalyticalEngine`, `AuditRecord`), `src/axiom/cpi_workbook_weights.py`.
- **SQL templates:** `T_CPI_RETRIEVE`, `T_CPI_RESULT_RANK`, `T_CPI_RESULT_THRESHOLD`, `T_CPI_RESULT_COMPARE`, `T_CPI_RESULT_HIERARCHY_COUNT`, `T_CPI_RESULT_WEIGHTED_BASKET`, `T_CPI_RESULT_QUARTERLY_YOY`, `T_CPI_RESULT_IMPUTATION_AUDIT`.
- **Safety:** Opens SQLite strictly as `?mode=ro&immutable=1` with a strict SQLite authorizer callback (`_cpi_authorizer`) permitting read-only `SELECT` operations only, rejecting writes, DDL, `ATTACH`, and `PRAGMA` mutations. Executes inside `IsolatedAnalyticalExecutor`.
- **Precision:** Uses integer `index_centi`/`yoy_centi` and `Decimal`/`Fraction` arithmetic; preserves `NULL` vs. explicit `Y`/`N`/absent imputation flags. For weighted basket and quarterly YoY, SQL computes exact sums and matched-period joins; Python performs only the final `Decimal` ratio division.

---

### 4.7 Independent Quantitative Verifier (Deterministic Service)

- **Source files:** `src/axiom/quantitative_verifier.py` (`QuantitativePlanVerifier`), `src/axiom/cpi_analytics_verify.py` (`SourceReplayAdapter`, `replay_compare()`, `replay_weighted_yoy()`, `replay_quarter_ratio_yoy()`, `replay_quarter_mean_yoy()`).
- **Authority:** Only `QuantitativePlanVerifier.verify()` can satisfy analytical obligations in `CompletionGate`. Executor self-labels are ignored. Re-queries native operands and universes independently, checks `source_page` SHA-256 digests and raw gzipped JSON rows, checks `weights.xlsx` Annexure 5.3d provenance, and independently recomputes `Decimal` outputs.

---

### 4.8 External Research & Scoped Claim Verifier (Deterministic Services)

- **Source files:** `src/axiom/research_web.py` (`WebResearch`, `TavilySearch`, `IsolatedFetcher`, `extract_pdf()`, `retrieve_document()`, `assess_document()`), `src/axiom/research_claims.py` (`ClaimVerifier`, `ClaimProposal`, `ClaimDecision`, `ClaimReport`, `synthesize()`).
- **Safety:** Domain allowlist (`SOURCE_POLICY` in `research_integration.py`: `official`, `research`, `reporting`), HTTPS only, max 3 redirects, max 2 MiB body, 10 s timeout, isolated PDF extraction via `pdftotext`.
- **Claim checks:** Verifies source body digest, verbatim quotation presence, subject match, geography match, event-period match (labeling single-month matches within multi-month intervals as `partial_period`), publication date validity, and causal restraint.
- **Known weakness:** On historical `04b1298` hybrid benchmark questions (Q10–Q11), only **1/17** external claims met all verification gates (see [BENCHMARK-REPORT.md](BENCHMARK-REPORT.md)).

---

### 4.9 Completion Gate (Deterministic Service)

- **Source file:** `src/axiom/research_gate.py` (`CompletionGate`).
- **Behavior:** Combines `derive_obligations(operation, scope, parameters, external_requests)`, `ToolResult.coverage` (no truncation, no duplicate keys, no unexpected nulls), independent `QuantitativePlanVerifier` attestations, and `ClaimReport` completeness. Returns `GateDecision(status, satisfied, unmet, reasons)` where `status ∈ {ANSWERED, PARTIAL, FAILED}`. Any unmet obligation (including unknown release vintage on item rows or unverified external claims) prevents `ANSWERED` and surfaces as `PARTIAL` while preserving verified numerical rows.

---

### 4.10 Human-Reviewed Graph Relationships

- **Source files:** `src/axiom/semantic_store.py`, `src/axiom/semantic_governance.py`, `src/axiom/graph_reader.py`, `src/axiom/graph_neighborhood.py`.
- **Authority tiers:**
  1. **Publisher-derived taxonomy:** native hierarchy codes/labels from source metadata.
  2. **Native bindings:** typed links from source terms to dataset series.
  3. **Draft/candidate claims:** unreviewed model or explorer proposals.
  4. **Human-reviewed published edges:** immutable graph-versioned claims approved by a human reviewer via `review_claim()` with explicit rationale and evidence handles.
- **Active example:** `Pb996adc6c1ef` (`MoSPI CPI base 2024 Petrol item` —`documented_price_source`→ `PPAC retail Petrol`), backed by MoSPI Jan 2026 release FAQ 32 and PPAC metro fuel table metadata. Authorizes **publisher-level source navigation only** — not observation-level input substitution.

---

## 5. Representative Execution Traces

1. **Q1 (Point retrieval, 0 repairs):** `qwen/qwen3.8-27b` proposes `retrieve` + concepts (`All India`, `Rural`, `headline`) → binder resolves `GENERAL`, `All India`, `Rural`, `2026-09`, `Current` 2024, `published_yoy` → confirms → `T_CPI_RETRIEVE` → `6.08%` → `QuantitativePlanVerifier` replays observation receipt → `answered`. *(Structured HTTP ablation with 0 model calls returns identical row and coverage.)*
2. **Q3 (Weighted basket ex-food/fuel, 15,496 B HTTP payload):** `weighted_basket` → binder expands native exclusions (`01`, `04.5`, `07.2.2`) → `T_CPI_RESULT_WEIGHTED_BASKET` computes SQL weighted sums & matched-period join over 396 observations + 198 Annexure 5.3d weight receipts → Python performs final `Decimal` ratio → `partial` (due to `release_status='unknown'` on item rows, while 396/396 operands verified).
3. **Q10 (Hybrid external evidence failure preservation):** `retrieve` Kerala Combined `04.5` (disclosed household fuel proxy) May–Oct 2026 + external requests → 6/6 CPI rows verified → Tavily + `ClaimVerifier` reject 5/5 candidate claims (undated links / off-scope event) → `CompletionGate` preserves verified CPI rows as `partial` with unresolved external obligations.
4. **Live Transport (5 Ministral decisions):** See [TRANSPORT-REPORT.md](TRANSPORT-REPORT.md).
5. **U09 / U07 / U02 / U11 (Remediation controls on `ab67a3f`):** All four clarify cleanly with zero fabricated numerical rows (`geography_resolution`, `back_series_scope`, compound hierarchy `parameters`, and compound `measure_resolution`).

---

## 6. Model-Free Verification Proof (Ablation)

During independent acceptance of `04b1298` and re-verification of `ab67a3f`, executing validated `PlanV1` structures with **zero LLM calls** returned **12/12 identical rows, coverage, and statuses** across Q1–Q12 (including Q1, Q6 cross-sector comparison, Q9 native hierarchy count, and Q3 weighted basket over HTTP after the `ab67a3f` 64 KiB structured cap fix). This proves the LLM assists only with **planning/action selection**, never with SQL computation or numerical answers.
