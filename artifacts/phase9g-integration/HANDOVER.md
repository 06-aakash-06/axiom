# Phase 9G integration and stabilization

**Branch:** `codex/phase9g-integration`

**Base workstream head:** G3 `e4276a53ca5e744c505a41da134b7cd7b8639cec`

**Merged workstream head:** hosted G2 `cb0c1e053744758b5b9c19e9e59a8ab86e562791`

**Shared baseline:** `ce59784a02828eafe44b368d6bc6bdd1288ccf5e`

**Merge commit:** `d61f119a95789a654f48c451ebbfb3cb2a8c2be6`

**Topic-preview compatibility fix:** `0142bf44406b3885b78d87366e83adc5fa5d38b8`

## Integration record

The integration branch was created from the G3 head and merged the hosted branch with a no-fast-forward merge commit. Both supplied heads descend from the shared baseline. Their baseline-relative changed-file sets were disjoint: 10 G3 paths and 8 hosted-provider paths, with no overlap. The hosted branch files, G3 application, and both parent histories are retained. No conflicts occurred.

The remote hosted branch advanced after the supplied head was verified: `origin/codex/phase9g2-hosted-final` now points to descendant `daaf393594b943fc912f344d8451f35d39210a5e`. Its public `diagnostic_results.json` records two HTTP 400 submissions, `hosted_calls_remaining=0`, no usable output, and billed USD/INR of zero. The frozen request and rubric objects match the supplied `cb0c1e0` versions byte-for-byte. This integration branch remains pinned to the requested `cb0c1e0` parent; it does not import the later hosted commit. I made no hosted request and did not read or modify the external worktree or private ledger. Do not describe the latest remote hosted diagnostic as unused or retry it.

The first real topic-scoped preview exposed a null-handling defect in the G3 summary when a frontier page had no catalogue-frame object. The summary is now null-safe, and `test_topic_survey_accepts_absent_catalogue_frame_summary` covers it. The topic CLI preview and execution both completed after the fix.

`main` was not changed. At verification, the existing local `main` ref was `e02b77b3a468eab506200be24f972b4833bc4e5d`, while `origin/main` was `4bc67d80d8bec44a3277a7811342759f06911589`; this pre-existing local/remote divergence was not reconciled. Phase 9E remains at `6c49154f07a79b4a87602600c46ddbc07d56bed8`. Existing ignored datasets and semantic stores were left in place; the route checks append ordinary local discovery run records. The hosted private attempt ledger and external hosted worktree were not read or modified. No model inference, model download, paid request, Groq request, or official CPI source request was made in this phase; hosted spend remained `$0`.

## Capability matrix

| Area | Classification | Integrated evidence and limit |
|---|---|---|
| Factual CPI retrieval and verification | Implemented; fixture-verified | The actual loopback `/` route returned verified Tamil Nadu onion inflation `104.31` using a proposal fixture. The factual planner, native binding, local capture retrieval and verifier ran; no model inference ran. |
| CPI decomposition | Implemented and live-verified on captured data | The actual `/investigation` preview and execute route returned HTTP 200 and a finding with `scope_and_operands_replayed`; deterministic calculation and independent replay used zero model calls. |
| Topic-focused economic investigation | Implemented and live-verified numerically | Shared CLI preview found 16 candidates. Execution with `--max-model-calls 0` returned `partial`, 9 numerical results, zero model calls, and 9/9 independent replay receipts. The final disposition was `no_validated_model_hypothesis`; this verifies the numerical fallback, not a model explanation. |
| Commodity-free catalogue discovery | Implemented and live-verified | The shared CLI and UI returned a bounded deterministic survey: 62 sampled terms from 2,161, 112 qualified pair opportunities, 24 attempted, 12 evaluated and replayed, zero blocked attempts and zero model calls. This is not comprehensive or model-owned discovery. |
| Signed, lagged and sensitivity diagnostics | Implemented and live-verified on the pinned local capture | The survey contains positive and negative associations, lag estimates, half-window/sensitivity dispositions, and a retrospective Cabbage anomaly. These are descriptive findings, not causal effects or validated triggers. |
| Versioned graph neighborhood | Implemented and live-verified | Actual CLI `neighborhood` and UI `/graph` returned the pinned projection/version, a connected 2-node/1-edge neighborhood and two ordered paths, with zero dangling edges. No statistical result was promoted to a semantic edge. |
| Ontology proposal and evidence validation | Implemented; fixture-verified | The G2 continuation pipeline tests exercise a source-bound proposal, evidence obligations, challenge/reconsideration contracts and retrieval after a fixture publication. No live model proposal was accepted in the G2 diagnostic. |
| Human review, publication and version evolution | Implemented; fixture-verified | Governance and stale-version checks exist; a fixture review changes the test graph and its retrievable path. No actual reviewer decision or new authoritative publication occurred during this integration. |
| Graph reader retrieval and citation validation | Implemented; fixture-verified | Tests check path/evidence citation binding, draft and historical-version rejection, and causal-authority limits. A live reader answer using a newly learned published relationship remains unproven. |
| Hosted Groq adapter and diagnostic runner | Implemented; runtime-blocked | Strict-schema compilation, one-request transport, no-retry behavior, privacy allowlists and execution-state guards pass mocked offline tests. At the pinned `cb0c1e0` input head, preflight stopped at Cloudflare before inference. The remote branch subsequently advanced to `daaf393`, whose public artifact records two HTTP 400 submissions, zero calls remaining, no usable semantic output and zero reported spend. The frozen request and rubric files are unchanged. |
| Live model-led ontology-to-reader proof | Missing/unevaluated | The prior four-call Qwen3/Qwen2.5 diagnostic did not identify an eligible model: boundary responses failed contract checks and reconsideration citations were not machine-bound. The integrated reader proof therefore remains fixture-only. |
| Independent human scoring and final submission package | Missing/unevaluated | Independent semantic scoring, timed clean installation, official-source CPI reference run, final report, slides and three-minute video are not established by this phase. |

## Integrated route evidence

The Python environment used was Python 3.13.11 (`.venv-phase9c2/bin/python`). Actual shared CLI commands were:

```sh
.venv-phase9c2/bin/python -m src.axiom.semantic_cli discovery preview \
  "Investigate monthly tomato price relationships in Kerala." --scope Kerala
.venv-phase9c2/bin/python -m src.axiom.semantic_cli discovery execute \
  run:discovery-e35a82f42358404d9cbdb1dd33167b14 --scope Kerala --max-model-calls 0

.venv-phase9c2/bin/python -m src.axiom.semantic_cli discovery preview \
  "Explore Kerala's economy and identify interesting relationships worth investigating." --scope Kerala
.venv-phase9c2/bin/python -m src.axiom.semantic_cli discovery execute \
  run:discovery-4f90ca99d95e4feaac0443eb892decda --scope Kerala --max-model-calls 0
```

The topic-focused result was `partial` because no semantic hypothesis was produced with zero calls; all nine displayed numerical results replayed. The catalogue result was `complete` with 12/12 results replayed and 32/36 lag cells used. It classified 3 strong positive, 5 moderate positive, 2 weak positive, 1 moderate negative and 1 weak negative result. Ten results involved Kerala DES Brinjal; one was CPI–DES Tomato and one CPI–CPI Onion/Coconut oil. The sample had only one qualified cross-source opportunity, so just one cross-source pair was evaluated.

The actual loopback HTTP smoke returned 200 for factual retrieval, decomposition preview/execute, versioned graph inspection and catalogue preview/execute. Factual retrieval used a mocked proposal provider; the answer verifier and captured CPI retrieval were real. Decomposition, graph traversal and catalogue discovery made zero model calls. Discovery UI rendered the signed and lagged results, independent replay status, anomaly diagnostic and follow-up list. Graph CLI integrity checks found no dangling edges and verified every displayed path was contiguous.

The Cabbage diagnostic used the frozen statewide DES binding. The baseline had 24/24 usable changes and the June–November 2026 scan had 6/6; June 2026 was the single flag at signed score `+3.678`. It is retrospective and has no predictive or causal authority.

The four mandatory CPI expectations are unchanged in `tests/test_references.py`: All India CPI General October 2026 `110.05 / 6.09`; All India CPI General September 2026 `109.49 / 5.54`; All India Food and beverages October 2026 `112.78 / 8.51`; Tamil Nadu CPI General October 2026 `111.01 / 7.29` (index / inflation). `tests/test_references.py` was excluded from offline regression and was not run; it requests the official CPI endpoint and reads the archived release PDF.

## Brinjal endpoint concentration

The concentration is not caused by one factor alone. The sample chose 12 Kerala DES terms including Brinjal; the 12-term DES stratum therefore offers 66 within-source pairs, 11 of which use Brinjal as an endpoint. The descriptor enumerator placed 11 Brinjal pairs in the first 24 attempted candidates. The deterministic selector represents `product_family` as a pair of products, so every Brinjal-plus-other-product edge counts as a new product stratum; it does not track how often an individual endpoint has already appeared. It selected 6 Brinjal pairs among the 8 initial screens. Outcome-aware follow-up then selected 4 more Brinjal pairs among 4 follow-ups. Together those steps explain 10 of 12 evaluated pairs.

The minimal future correction is to represent endpoint coverage explicitly: track per-native-product selection counts and prefer qualified pairs with underrepresented endpoints, with an optional per-endpoint cap. Preserve the same exact binding, support, replay and lag budgets; keep coefficients out of selection. Do not tune this against the observed survey. Freeze the correction and compare against the current deterministic comparator on a separate captured or held-out window before making it the default. The 62/2,161 frame and single cross-source opportunity remain separate sampling constraints.

## Product readiness and blockers

- **Layer A:** the catalogue, local captured histories, factual CPI verification and CPI decomposition work on the restored local bundle. The bundle/database are excluded from Git; exact historical replay requires restoring and hash-checking the authorized files described in `docs/repository-data.md`.
- **Layer B:** Explorer, Adjudicator, proposal validation, graph governance and reader roles are implemented in code. Live semantic model quality and the ontology-to-reader acceptance chain remain unestablished. The hosted adapter is isolated from default factual/discovery routing and remains blocked before inference.
- **Layer C:** source-bound factual answers and graph-reader citation checks have offline test coverage. The factual UI smoke used a fixture proposal; graph-reader answers are fixture-backed. No live local or hosted model answer was exercised here.
- **Setup and handoff:** Python 3.13.11 and `requirements.lock` are pinned. README gives the installation and data-restore entry points, but no clean timed reviewer installation has passed. The UI is functionally reachable on loopback; this phase did not redesign it. Agent roles and orchestration are visible in modules/CLI, while the UI gives limited explanation of which role produced each stage.
- **Evaluation gates:** numerical replay is demonstrated on this captured sample; independent statistical confirmation is not. Gate C is not passed, Gate CD is not passed, and independent human semantic scoring remains outstanding.

## Smallest final execution sequence

1. Restore and verify the authorized data bundle and local semantic projection from their manifests; confirm Python 3.13.11 and install from the locked requirements. Record setup duration rather than claiming the 15-minute target in advance.
2. Run the four official CPI reference checks separately when source access is intended. Run the offline regression below without that network test.
3. Rehearse the factual CPI route and verified decomposition, then topic-scoped and commodity-free discovery with exact scope confirmation. Show sample denominators, `partial` topic disposition under zero calls, replay receipts, negative/unstable findings and the connected graph inspector.
4. Do not resume the hosted diagnostic recorded by the latest remote artifact: its two-call allowance is exhausted. The integration branch keeps the supplied earlier snapshot for history, but the newer public result governs the current remote status. Any new hosted test requires a separately approved call budget and frozen diagnostic. Until then, label ontology and reader coverage as fixtures and make no live semantic-claim assertion.
5. Complete the three-page report, eight-slide deck and three-minute video with the boundary between live deterministic functionality, fixture evidence and blocked model execution stated plainly.

## Regression record

Focused integrated contracts were run with:

```sh
.venv-phase9c2/bin/python -m pytest -q \
  tests/test_phase9g2_hosted_groq.py \
  tests/test_phase9g2_continuation_pipeline.py \
  tests/test_phase9g2_context_budget.py \
  tests/test_phase9g2_diagnostics_contract.py \
  tests/test_phase9g2_graph.py tests/test_phase9g2_reader.py \
  tests/test_phase9g3.py tests/test_phase9e.py \
  tests/test_factual_phase6b.py tests/test_factual_phase6b2.py \
  tests/test_factual_phase6b1.py tests/test_factual_phase6c.py \
  tests/test_factual_phase7a.py \
  tests/test_investigation_phase6e.py tests/test_investigation_phase6f.py
```

Result: **98 passed, 99 subtests passed in 14.78s**. The G3 topic-frame null regression also passed in the focused nine-test G3 run. All Groq provider tests use mocked transport. No hosted test made a request.

Combined full offline regression used:

```sh
.venv-phase9c2/bin/python -m pytest -q --ignore=tests/test_references.py
```

Result: **208 passed, 154 subtests passed in 109.92s**. The live official-source CPI test is the only excluded test file. Historical Phase 9E/G2/G3 test totals are not added to these integrated counts.
