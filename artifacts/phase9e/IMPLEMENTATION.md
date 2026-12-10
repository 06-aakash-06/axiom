# Phase 9E · Implementation and evidence

**Branch:** `codex/phase9e-integration`
**Base:** Phase 9D.2B handover `9c734e47da1e0778d462ff14458445343adecffb`
**Evidence date:** 2026-12-10
**Scope:** reusable production discovery, compact semantic decisions, bounded local evaluation, and CLI/local UI integration. No independent human evaluator participated.

## Production workflow

`DiscoveryCoordinator` in `src/axiom/discovery_workflow.py` is shared by `src/axiom/semantic_cli.py` and the existing local application's `/discovery` route. It supports focused pre-outcome investigations and retrospective surveys. Both paths begin with natural-language metadata preview, exact native scope confirmation, paged frontier discovery, bounded graph expansion, operation-specific qualification, and deterministic deduplication. Preview does not read numeric observations.

The coordinator persists typed, append-only run events for scope, reservations, failed actions, enumerated candidates, pair plans, results, replay, criticism, evidence delivery, revisions, and terminal state. Pair plans preserve endpoint bindings, source captures, profiles, windows, strata, comparator and selection lineage. Repeated submissions reuse the reserved run. The typed states are `preview`, `needs_clarification`, `executing`, `screened`, `selected`, `hypothesis_formulated`, `criticized`, `evidence_delivered`, `analyst_reconsidered`, `terminal`, and `failed`.

Execution ceilings are two frontier pages, 24 descriptor-pair attempts, 12 graph neighbours, eight initial survey evaluations, 12 full pair evaluations total, 36 lag cells, six discovery model actions, and 500 question characters. Work and inference are reserved before execution. Outside-frontier coverage remains `unknown`.

### Agent roles and authority

| Agent or component | Responsibility | Authority boundary |
| --- | --- | --- |
| Semantic Explorer | Existing Phase 9C source-term exploration, concept formation and mapping | Produces versioned proposals; does not publish. |
| Semantic Adjudicator | Existing independent challenge, counterexample direction and adjudication | Review does not create publication authority. |
| Discovery Analyst | Selects a run-local candidate, forms an economic mechanism and statistical hypothesis, then reconsiders a challenged decision | May abstain, narrow, correct, test a rival, maintain with reasons, reject or remain unresolved. One configured model serving multiple actions is not independent review. |
| Critic action | Tests scope, applicability, statistical language and rival explanations; can request evidence or a new test | A request or existing handle is not evidence delivery. A retrieved applicable passage or qualified rival replay is required. |
| Deterministic executor and replay | Resolves pinned operands, qualifies and computes the declared profile, then independently replays it | Statistical and reproducibility authority only; no semantic equivalence, causal or publication authority. |
| Human publisher | Reviews versioned ontology and claim proposals | Remains the only publication authority. |

Typed tools available through the shared workflow include preview and scope resolution, graph/frontier traversal, qualification and candidate enumeration, cached history loading, bounded pair execution, independent replay, source passage retrieval and applicability checking, critic/refinement actions, and verified factual/decomposition receipt attachment. Administrative IDs, timestamps, versions, bindings, execution and validation are deterministic. Model decisions use action-specific compact contracts in `src/axiom/semantic_decisions.py` with run-local candidate, concept, evidence, binding and receipt handles. Source assertions are applicability-checked by type and exact scope; domain priors remain attributed. The mechanism guard preserves selected operands and permits additional variables only as separately qualified or explicitly unbound.

The graph view at `/discovery/graph` is read-only. Replayed associations and exploratory hypotheses do not alter semantic mapping, claims or publication state. The existing factual `/` and scoped CPI investigation `/investigation` routes remain in the application. Decomposition uses the existing verified calculation and independent result replay, and attaches its receipt to the discovery run.

## Analytical profiles

Profiles are operation-specific; there is no universal lowered threshold. Monthly operations use exact month keys, positive levels and pinned native captures. They do not interpolate, bridge gaps, pool raw levels or convert index bases.

| Profile | Eligible operands and minimum | Operation and limits |
| --- | --- | --- |
| `monthly_percent_change_lags_v1` | Existing compatible monthly price or same-base index pairs; exact native geography; 25 contiguous common levels and at least 24 usable paired changes | Existing −1/0/+1 fractional-change Pearson and split-window stability contract is preserved. |
| `monthly_index_change_short_v1` | Two CPI Current Combined base-2024 item indices; matching geography, population and base; 19 contiguous positive common levels and 18 adjacent changes | Contemporaneous Pearson and predeclared influential-month deletion; at least 17 retained changes. Short-history descriptive authority only. |
| `monthly_wpi_index_change_short_v1` | Two distinct All India WPI base-2022–23 item indices, not derived series; 19 contiguous positive common levels and 18 adjacent changes | Contemporaneous Pearson and the same sensitivity. Kept separate from the CPI profile. |
| `cpi_des_price_change_short_v1` | CPI Current Combined base-2024 item index and literal-name-matched Kerala DES monthly commodity price; exact Kerala geography and known native quote unit; 19 contiguous levels and 18 adjacent changes | Typed index/price contrast. Units, collection stage, population and vintage remain distinct; no pass-through or equivalence claim. |
| `cpi_wpi_index_change_short_v1` | Literal-name-matched All India CPI Current Combined base-2024 and WPI base-2022–23 item indices; exact national scope; 19 contiguous levels and 18 adjacent changes | Typed index contrast. Native bases and populations stay separate; no conversion or pooling. |
| `robust_monthly_mad_v1` | One exact monthly series; frozen historical baseline of at least 24 usable changes, at least 80% coverage, followed by a frozen scan window | Signed `0.67448975 × (change − median) / MAD`; predeclared two-sided threshold 3.5. Gaps and zero MAD have explicit dispositions. Seasonal assessment requires 36 baseline changes and three earlier observations per calendar month. Not a validated trigger. |

The survey qualifies metadata before values, stratifies by source/product/geography/profile, round-robins strata, deduplicates native pair identity and caches monthly histories. Ranking considers replay, relationship class, strength band, stability, coverage and support; correlation magnitude alone cannot decide. Aggregate/component and rebased relationships are separately classified. Focused hypotheses are frozen before outcome reads; retrospective hypotheses are labeled as outcome-exposed.

Annual agriculture records are context-only at crop-year grain. Cross-geography inference, threshold fitting, causal identification and conditional multivariable estimation remain deferred. Exact contracts and replay details are also recorded in the Phase 9D.2B implementation evidence.

## Deterministic application results

The reproduction record is `application_smoke.json`; the compact structured summary is `evaluation_summary.json`. Discovery execution used pinned local captures with semantic-model inference disabled.

- The focused Kerala CPI Tomato run previewed 16 descriptor opportunities, of which 16 qualified. It evaluated CPI Tomato–Kerala DES Tomato (`r=0.9639846365`, `n=21`, sensitivity `r=0.9590128087`) and CPI Tomato–CPI Brinjal (`r=0.2616725910`, `n=21`, sensitivity `r=0.1119849343`). Both results independently replayed and passed captured-artifact source integrity. The latter is labeled magnitude-unstable. The CLI and the local UI reused the same run ID; the UI labels the execution as deterministic fallback.
- A retrospective Kerala survey enumerated the same 16 opportunities and executed nine of them within the pair and lag budgets. Seven eligible pairs remained unvisited. All nine replayed. The set contained one weak positive result and two magnitude-instability labels; the other seven passed the declared short-history sensitivity label. All nine happened to be positive. This selected, short window is not representative, confirmatory or causal evidence; no negative relationship was observed in this run.
- The All India CPI–WPI profile has a separately recorded cross-source result in `artifacts/phase9d2b/survey_receipts.json` (`r=0.9569006`, sensitivity `r=0.9477163`) with replay. Its different index bases remain explicit; this relationship is not an independent mechanism or equivalence claim.
- The diesel question returned no profile-qualified descriptor pair in Kerala. The metadata preview read no values; the execution ended `blocked`. This does not establish a weak or absent diesel relationship. See `metadata_blocked_example.json`.
- The CPI Tomato robust MAD diagnostic is blocked: the baseline contains nine usable changes, below the 24-change requirement; the scan has 12. Replay verified the blocked plan. `total_flags=0` is not evidence that the series has no abnormal movements. A prior Phase 9D.2B DES Tomato diagnostic is separate evidence and is not represented as a new CPI result.
- The local UI's existing CPI decomposition route produced one finding, one verified calculation replay and one independent result replay, with a verified receipt attached to the discovery run. Its arithmetic is not a causal explanation. The factual retrieval page rendered but factual retrieval was not run because the model experiment's Stage C gate failed. The read-only exploratory graph rendered without semantic or causal promotion.
- Captured-source integrity verifies the pinned artifact used in replay; it is not fresh independent confirmation from the publisher. Vintage/publication status remain attached to the observations.

The full list of pair results, unvisited counts, replay receipts, decomposition status and blocked disposition is in the JSON evidence. No raw observations, private model packets, raw model responses, credentials, databases or model weights are included.

## Local model gate

The zero-call preflight initially reported a pass using an estimate of four characters per token. Stage B observed 6,518 and 6,531 prompt tokens for the two hypothesis requests against the 5,500 ceiling, so that initial pass is invalidated. The stage runner then continued through the remaining authorized actions despite the stop-on-first-failure condition; all four Stage B calls were used, no retry occurred, and the process deviation is preserved in `stage2_evaluation.json`. Raw responses remain in the ignored, permission-restricted `.axiom/phase9e/runtime.jsonl` and are not published.

The two refinement requests fit the input ceiling. Qwen3 returned a complete, stopped refinement that passed the schema and source assertions. Qwen2.5 returned a complete, stopped response whose cited annual agriculture passage failed evidence applicability. Both hypothesis cases failed the input ceiling and the semantic contract gate. No semantic scoring or model ranking was performed. Stage C was not authorized; it used zero calls. There was no live integrated refinement run and no independent human scoring.

A later zero-call recheck is separately reported in `contract_recheck.json`: the compact prompts fit an 11,000-character ceiling and a conservative two-characters-per-token estimate under 5,500; maximum fixtures satisfy the stated output budgets and headroom; schemas, failure envelopes and stop behavior passed offline checks. This recheck did not resume or authorize inference. Qwen3 uses `think=false`; Qwen2.5's thinking setting is unspecified. Both used the already installed Ollama models, temperature 0, seed 719, requested context 8,192 and loopback generation. No hosted request, model download or paid inference occurred.

## Acceptance gates

| Gate | Verdict | Evidence boundary |
| --- | --- | --- |
| **C — Semantic intelligence** | **PARTIAL / not passed** | Compact contracts, grounded-citation applicability, scope guard, Explorer/Adjudicator preservation and revision lineage are implemented and unit-tested. The campaign did not produce a complete valid hypothesis comparison, successful critic-to-evidence-to-refinement sequence, or independent human semantic acceptance. |
| **D — Statistical discovery** | **PASS for the bounded captured CPI survey** | Multiple qualified pairs executed, the CPI–DES result and preserved CPI–WPI result independently replayed, and weak/unstable/blocked/unvisited outcomes have explicit accounting. Generalization, prediction, fresh publisher confirmation and untouched confirmation are not established. |
| **CD — Integrated intelligence** | **NOT PASSED** | The shared coordinator, deterministic analysis, replay and existing-route receipts work through application entry points. No model-owned decision changed the investigation and no live analyst reconsideration followed genuinely new applicable evidence. |

See `PRESERVATION_AUDIT.md` for the Phase 9C retention and regression record. No independent human acceptance is claimed.

The final offline regression passed: **169 tests and 148 subtests** using `.venv-phase9c2/bin/python -m pytest -q` (103.55 seconds, exit 0). This verifies software regression behavior; it does not establish scientific validity or independent semantic acceptance.

## Reproduction

Start the local application with discovery inference disabled:

```sh
AXIOM_DISCOVERY_MAX_MODEL_CALLS=0 .venv-phase9c2/bin/python -m src.axiom.local_ui --port 8765
```

Open `http://127.0.0.1:8765/discovery`, enter an economic question, inspect the metadata-only exact-scope preview, and explicitly execute. The CLI uses the same coordinator:

```sh
.venv-phase9c2/bin/python -m src.axiom.semantic_cli discovery preview \
  "Compare Kerala CPI Tomato item-index and DES Tomato monthly price changes" \
  --scope Kerala --mode focused
.venv-phase9c2/bin/python -m src.axiom.semantic_cli discovery execute RUN_ID \
  --scope Kerala --max-model-calls 0
```

The `scripts/phase9e/verify_application.py` source documents the deterministic CLI/UI/decomposition smoke sequence. It is a reproduction aid; `application_smoke.json` records the execution already performed in this phase.
