# Phase 9D.2B · Implementation and evidence

**Branch:** `codex/phase9d2b-implementation`

**Base:** approved Phase 9D.2A revision `f0e3fd560f6b5c23bcf36d16a1f7f27ffba91b4a`

**Implementation revision:** `e28e1ae` (`feat(discovery): add bounded CPI-centered workflow`)

**Evidence date:** 2026-12-10
**Scope:** reusable production discovery workflow, exact CPI-centred profiles, local CLI and `/discovery` integration. This is not independent human acceptance.

## Implemented workflow

`DiscoveryCoordinator` in [discovery_workflow.py](../../src/axiom/discovery_workflow.py) is provider-neutral and called by both [semantic_cli.py](../../src/axiom/semantic_cli.py) and the existing loopback [local_ui.py](../../src/axiom/local_ui.py). It supports a focused pre-outcome investigation or retrospective survey. Preview resolves topic and candidate geographies, enumerates native bindings and coverage only, and asks for clarification when scope is ambiguous. Execution requires explicit exact-scope confirmation and atomically reserves the preview so repeated form submissions cannot run it twice.

```mermaid
flowchart LR
  A[Question] --> B[Metadata preview and scope]
  B -->|confirm| C[Reserve bounded execution]
  C --> D[Frontier and graph expansion]
  D --> E[Qualify and enumerate strata]
  E --> F[Select or comparator fallback]
  F --> G[Freeze hypothesis before values in focused mode]
  G --> H[Execute qualified pairs]
  H --> I[Independent replay]
  I --> J[Criticism and rival or evidence request]
  J --> K[New applicable evidence]
  K --> L[Analyst reconsideration]
  L --> M[Exploratory disposition; human publication gate]
```

Every run has append-only typed events for preview, exact scope, reserved work, attempted and failed actions, pair plans and outcomes, replay, criticism/evidence/refinement when reached, and terminal disposition. Pair plans pin native bindings, capture, descriptors, window, profile and selection lineage. Action reservations and pair-evaluation reservations precede work. Interrupted runs retain their trace and are explicitly non-resumable; this phase prevents silent replay but does not implement restart from the last saved stage.

### Roles and authority

| Role | Responsibility | Boundary |
| --- | --- | --- |
| Semantic Explorer | Existing Phase 9C source-term exploration, concept formation and mapping | Proposals remain drafts; citations must support the source-backed part of the decision. |
| Semantic Adjudicator | Existing independent claim challenge, counterexample request and revision | Cannot publish or convert its review into authority. |
| Discovery Analyst | Optional configured local model selects a run-local candidate, forms a concept or hypothesis, and later reconsiders a challenged decision | One provider may serve multiple actions; its stages are not independent model reviewers. It may abstain, maintain, narrow, reject, test a rival or remain unresolved. |
| Critic action | Challenges scope, evidence applicability and statistical authority; may request a document, rival or narrower claim | A requested source is not treated as delivered or applicable until a matching passage is retrieved and checked. |
| Deterministic executor and replay | Qualifies exact operands, computes, records and independently recomputes | Statistical authority only; no semantic equivalence, causal or publication authority. |
| Human publisher | Reviews versioned concept/claim proposals and controls graph publication | This remains the only publication authority. |

Model-facing decisions are compact and action-specific in [semantic_decisions.py](../../src/axiom/semantic_decisions.py). Run-local handles bind exact candidates, concepts, native series, source passages and replay receipts. Output ceilings are selection 384, concept 512, hypothesis 768, critic 384 and refinement 512 tokens. IDs, native identity, timestamps, versions, numerical results and administrative fields are compiled deterministically. Source-backed interpretations require applicable evidence citations; attributed domain priors are labeled separately. The mechanism guard rejects substitution of a selected endpoint by CPI/PDS/policy/production/transport concepts while permitting those concepts as explicitly unbound or separately qualified follow-up variables.

The coordinator exposes these typed operations: `preview(question, scope, mode)`, `execute(preview_run_id, exact_scope)`, bounded candidate selection, concept/hypothesis/critic/refinement decision schemas, exact profile qualification, pair execution, replay, evidence retrieval/applicability, and existing-route receipt attachment. Core states are `preview`, `needs_clarification`, `executing`, `screened`, `selected`, `hypothesis_formulated`, `criticized`, `evidence_delivered`, `analyst_reconsidered`, `terminal`, and `failed`. Hard limits are 500 question characters, two diverse frontier pages, 12 graph neighbours, 24 descriptor-pair attempts, eight initial survey evaluations, 12 total full-pair evaluations, 36 lag cells, six model actions per investigation, and a ten-call experiment-wide inference ceiling. Exceeding a limit, failing validation or missing a required source check fails closed; the inference experiment stops on the first failed completion gate.

## Profiles and survey contract

[discovery_statistics.py](../../src/axiom/discovery_statistics.py), [discovery_verification.py](../../src/axiom/discovery_verification.py), and [semantic_discovery.py](../../src/axiom/semantic_discovery.py) retain the existing profile and add operation-specific contracts. All new monthly profiles use adjacent positive levels, common calendar keys, exact native scope and no interpolation, gap bridging, raw-level pooling or unsupported conversion. Captured artifact integrity does not establish current publisher confirmation.

| Profile | Exact eligible operands and minimum | Operation and limits |
| --- | --- | --- |
| `monthly_percent_change_lags_v1` (preserved) | Existing distinct monthly prices with known units or same-base index pairs; exact native geography; 25 contiguous common levels; at least 24 usable paired changes per evaluated lag | Existing −1/0/+1 fractional-change Pearson and split-window sensitivity, unchanged. |
| `monthly_index_change_short_v1` | Two CPI Current Combined base-2024 item indices, exact matching geography/population/base; 19 contiguous positive common levels and 18 adjacent changes | Contemporaneous Pearson only; predeclared most-influential-month deletion; at least 17 observations retained. Descriptive short-history sensitivity only. |
| `monthly_wpi_index_change_short_v1` | Two distinct All India WPI base-2022–23 item indices (`category_level=item`, not derived); 19 contiguous positive common levels and 18 adjacent changes | Same lag-zero short-history operation and sensitivity. Added as a separate versioned profile to preserve the existing CPI profile's receipt/replay contract. |
| `cpi_des_price_change_short_v1` | CPI Current Combined base-2024 item index and literal-item-matched Kerala DES monthly commodity price in Kerala with known quote unit; same 19/18 minimum | Typed contrast of consumer index and state market quote. Preserve unknown DES population/vintage; no pass-through estimate or equivalence claim. |
| `cpi_wpi_index_change_short_v1` | All India CPI Current Combined base-2024 item and literal-matched All India WPI base-2022–23 item; same 19/18 minimum | Typed contrast preserving different bases, populations and collection systems; no pooling or index conversion. |
| `robust_monthly_mad_v1` | One exact CPI or price/index monthly series; fixed historical baseline of at least 24 usable changes, at least 80% coverage, frozen following scan window | Signed `0.67448975 × (change − median) / MAD`, two-sided predeclared threshold 3.5; zero MAD and gaps have explicit dispositions. Seasonal sensitivity is eligible only with at least 36 baseline changes and three prior changes per calendar month. No predictive-trigger authority. |

The survey gets two diverse pages and one bounded graph expansion, qualifies metadata before reading numeric values, joins by exact geography and month, groups by source/product/geography/profile stratum, round-robins strata, deduplicates canonical native pairs and caches each monthly history once. It preserves attempted, blocked, eligible, screened and unvisited denominators, frontier/graph paths, choice and comparator lineage. Ranking uses verification, relationship class, association band, stability, coverage, support, magnitude and stable identity; correlation magnitude alone cannot win. Aggregate/component or rebased pairs are marked separately. Focused selection and hypothesis freeze precede outcome reads. Retrospective findings inherit outcome exposure. Screen replay is reproducibility, not untouched confirmation.

Cross-geography inference, threshold fitting, causal identification and conditional multivariable models remain deferred. Annual agriculture evidence is context-only at crop-year grain. Existing verified CPI contribution/movement decomposition remains on its validated route and is linked from discovery; that route can attach a verified scoped-investigation or decomposition receipt. This phase did not execute a new decomposition case.

## Actual local results

The compact result ledger is [survey_receipts.json](survey_receipts.json). It contains no raw observations, private model packets or raw model response. The three production runs used pinned local captures and no semantic-model provider:

- The `/discovery` focused Kerala tomato run enumerated 16/16 descriptor opportunities, 16 eligible. Before reading outcomes the deterministic fallback chose a frontier-relevant CPI Tomato↔Kerala DES Tomato pair. It executed that pair plus a CPI Tomato↔Brinjal comparator and independently replayed both. The cross-source pair had 21 changes and Pearson 0.9639846; the influential-month sensitivity was 0.9590128. The CPI comparator was sensitivity-unstable. These are descriptive captured-window results, not causal evidence.
- The CLI All India tomato run attempted 24 of 44 descriptor opportunities, found 16 eligible and eight blocked, and reported 20 unvisited opportunities. It independently replayed CPI Tomato↔WPI Tomato and a CPI-only comparator. The cross-source result had Pearson 0.9569006 and sensitivity 0.9477163. The native index-base contrast is deliberately not ranked as an independent economic lead.
- The retrospective Kerala tomato survey evaluated eight initial pairs and one post-screen selected pair (nine total); seven eligible pairs remained unvisited. Every stored pair result now independently replays after JSON reload. There were two strong, six moderate, and one weak positive results in this short, selected set, and no negative pair in those nine. This is not a representative or confirmatory sample. A final-rule review identified one stored WPI-run comparator whose magnitude-collapse badge should be unstable; the original event and ranking were retained, and the revised classification is separately disclosed in the receipt.
- The selected CPI Tomato series had only nine usable changes in the frozen MAD baseline. The 24-change support requirement blocked flags; replay confirmed the blocked disposition. New runs now persist the full diagnostic plan, observation receipt and replay result in the private local run log.
- A metadata-only same-source WPI probe qualified All India Potato↔Tomato item indices with 22 common levels. The current All India diesel preview qualifies ten WPI item-pair opportunities at 22 levels. Neither was numerically executed. The frontier result is not a verified diesel mechanism.

Metadata previews for coconut and rice also show 24 attempts each, with 31/49 enumerated opportunities unvisited respectively. None of these previews read numeric values. Across all runs outside-frontier coverage is explicitly unknown. The stored application run records preserve full selection lineage locally; the private SQLite database is ignored and not part of this branch.

## Replay, evidence and refinement

New profile replay re-resolves both pinned bindings, descriptors, capture identities, calendar observations, vintage and source-artifact checks, reconstructs the fractional changes and leave-one-out sensitivity using separate arithmetic, and withholds verification on mismatch. Pearson tolerance is `1e-10`. A targeted serialized reload exposed tuple/list receipt comparison errors; replay now compares JSON representations and all 13 stored pair plans/outcomes replayed fully after reload. The anomaly diagnostic now persists its frozen plan, full outcome and replay in a private append-only run event for later re-execution.

Evidence applicability is checked for item, scope, role and capture integrity, not just handle existence. Document source and extraction hashes are independent. Analyst refinement requires applicable new evidence or a replayed rival receipt, the challenged decision, exact candidate bindings and a versioned disposition. A request, old passage or irrelevant annual crop-year document cannot count as new applicable evidence. The actual local production runs had no configured provider, so no live criticism or evidence-led analyst refinement occurred. The unit tests exercise new-evidence gating, rival-result refinement lineage, citation applicability, scope guard and retained parent versions; they are not a substitute for live semantic acceptance.

## Application use

Start the existing local application shell:

```sh
.venv313/bin/python -m src.axiom.local_ui --port 8765
```

Open `http://127.0.0.1:8765/discovery`, enter a natural-language economic question, inspect the metadata-only native scope and coverage preview, confirm an exact scope, then execute. The result view labels `LIVE`, `RECORDED`, `FIXTURE` and `METADATA PREVIEW`, and exposes coverage, unvisited opportunities, profile, relation, replay, evidence and expandable provenance. Existing factual retrieval (`/`) and scoped CPI investigation/decomposition (`/investigation`) remain available and accept a discovery run link for verified receipt attachment. No human publication action is exposed by discovery.

CLI equivalent:

```sh
.venv313/bin/python -m src.axiom.semantic_cli discovery preview \
  "Compare tomato prices and CPI movement in Kerala" --scope Kerala --mode focused
.venv313/bin/python -m src.axiom.semantic_cli discovery execute RUN_ID --scope Kerala
```

Use the printed preview run ID. Omitting `--model` reproduces deterministic fallback and statistical execution without inference. `--model` accepts only an already installed local Ollama model. The actual form-to-service-to-replay path was exercised before the final persistence/replay hardening; focused UI rendering, origin labels, CLI calls and current JSON replays were separately checked. No final browser or visual redesign was attempted.

## Local model gate

Zero-call preflight passed against compact schemas, failure envelopes, output budgets, local Ollama telemetry, installed model identity, thinking settings, and an 8192-token context; prompt counting used an explicit UTF-8-byte proxy because no exact tokenizer package was installed. The new campaign used **one** local inference call: Qwen3 returned a complete stopped response (353/768 output tokens, 54% headroom) but failed the typed semantic validator because a mechanism variable was declared unbound while also carrying a selected binding. Its raw response remains only in ignored `.axiom/phase9d2b/runtime.jsonl` with local permissions; the public record contains its SHA-256 only. There was no retry. The remaining three Stage 2 calls were not run. Stage 3 used zero calls because its completion and semantic-score prerequisites failed. No model comparison, semantic quality score, live refinement demonstration, hosted request, download or paid usage occurred. The freeze file remains the pre-inference snapshot; profile/replay hardening continued after the failure, and the campaign was deliberately not refrozen or resumed. See [experiment_freeze.json](experiment_freeze.json), [stage2_completion.json](stage2_completion.json), and [stage3_authorization.json](stage3_authorization.json).

## Gates and preservation

| Gate | Verdict | Evidence and limit |
| --- | --- | --- |
| **C — Semantic intelligence** | **PARTIAL** | Compact action contracts, scope protection, applicable-citation checks, Explorer/Adjudicator preservation and versioned refinement code are present and targeted by tests. No successful production model judgment, complete critic/evidence/refinement turn, or independent human semantic acceptance was obtained. |
| **D — Statistical discovery** | **PASS in the demonstrated captured scope** | Bounded multi-pair surveys ran; CPI short-index and both approved CPI-centred cross-source contracts produced results with independent replay; enumerated denominators and unvisited opportunities are explicit. The WPI-only short profile has metadata and synthetic replay checks but no numeric production run. No untouched confirmation, prediction or broad generalization is claimed. |
| **CD — Integrated intelligence** | **PARTIAL** | The shared application path joins scope, discovery, deterministic analysis, replay and route links. No model-owned decision changed the investigation, and there was no new applicable evidence delivered to a live analyst for reconsideration. The Phase 9D.1 historic agent-selection delta is not counted as this gate. |

Phase 9C preservation audit:

- **Retained:** agent-led ontology construction; Semantic Explorer and Adjudicator; exact native identities and source captures; concept/series separation; counterexample-directed refinement; versioned claims and graph evolution; human publication authority; claim-independent discovery; and existing factual/CPI investigation routes.
- **Improved:** diverse graph-expanded discovery, typed exact candidate bindings, operation-specific qualification, private append-only run lineage, source/extraction integrity distinction, compact model decisions, explicit unbound mechanism variables and reloadable statistical replay receipts.
- **Regression status:** the single requested full offline suite passed, including Phase 9B, Phase 9C semantic/factual contracts, Phase 9D.1 and new Phase 9D.2B coverage. This is a code regression result, not scientific or human semantic acceptance.
- **Unverified:** independent human semantic acceptance; a successful live model-led critic and refinement; fresh publisher confirmation; untouched confirmatory data; actual numeric WPI-only short-profile output; and broader family generalization beyond the enumerated local frontiers.

## Verification and deferred work

Targeted Phase 9D.2B contract tests cover exact native scopes, 19-level boundaries, CPI/DES and CPI/WPI replay and tampering, WPI item qualification, robust MAD signs/zero-MAD/gaps and JSON reload, actual run receipt persistence, citation applicability, scope substitutions, inference ceilings, single-use execution reservations, evidence-led refinement and UI origin labels. The application used its existing pinned data. The full offline suite is run once after final integration:

```sh
.venv313/bin/python -m unittest discover -s tests -v
```

**Final offline regression:** PASS — `.venv313/bin/python -m unittest discover -s tests -v`; 160 tests, 130.963 seconds, exit 0. `py_compile`, JSON artifact parsing and CLI discovery help also passed. No test suite was rerun after this full run.

Deferred: longer and more recent independent histories, vintage-final sensitivity where unknown vintages dominate, broader producer/consumer mapping review, transport/quantities/weights/confounders needed for mechanisms, cross-geography inference, threshold fitting and predictive validation, conditional multivariable models, resumable crash recovery, independent human evaluation, and final visual redesign/submission materials.
