# Phase 9C.2 implementation architecture

**Status:** Implemented through the Phase 9D programmatic handoff boundary. The deterministic projection, shared graph contracts, governance, candidate export and CLI are present. The selected runtime model did not produce a usable semantic claim in the bounded live tranche; that quality gate remains open.

## Runtime flow

```mermaid
flowchart LR
  S["Six pinned source captures"] --> P["Deterministic structure projection"]
  P --> I["SQLite token and n-gram index"]
  I --> E["Semantic Explorer"]
  E --> T["Typed source and binding tools"]
  T --> V["Capture-pinned evidence ledger"]
  V --> C["Scoped draft claims and obligations"]
  C --> A["Semantic Adjudicator"]
  A --> C
  C --> G["Versioned shared Axiom graph"]
  G --> Q["Phase 9D relationship candidates"]
  Q --> X["Registered analysis profiles"]
  H["Trusted local review"] --> G
```

The model chooses which returned source term to inspect and may select later searches, counterexamples, bindings or a claim proposal. Application code supplies the pinned packet, constrains each action, retrieves data and validates every citation. Model output cannot create a source identity, choose an unobserved capture, set a claim's publication status or write to an economic data authority.

## Native identity and structural coverage

`src/axiom/semantic_projection.py` projects publisher codes and paths for all six available captures. Source term IDs are stable across captures for the same `(dataset, namespace, code)`; evidence references include the capture, locator, content and digest. Full area paths and all available native scope dimensions remain on the exact series descriptor.

The first pinned projection contains **2,161 source terms** and **1,801 publisher hierarchy edges**. It reports these source-term / observed native-series counts:

| Source | Terms | Native series |
| --- | ---: | ---: |
| CPI | 668 | 137,614 |
| WPI | 1,139 | 1,137 |
| Kerala market | 190 | 662 |
| Kerala DES state prices | 72 | 72 |
| Kerala agriculture | 90 | 495 |
| PPAC | 2 | 16 |

The two-term WPI difference is kept visible as structural categories versus observed native series. CPI coverage is counted from the existing CPI store; it is not materialized as 137,614 bindings. The term index uses SQLite token and character-trigram postings. Native series are bound lazily, in bounded pages, through the existing `EconomicCatalogue`. A recorded binding is accepted only when its capture, selector, exact native series ID and descriptor digest all replay.

No source database was rebuilt or modified. The isolated semantic store is `.axiom/semantic.sqlite` and is ignored by Git. The model traces and small structural receipts contain no raw dataset payloads or model weights.

The executed screen and live runs are pinned to projection schema `phase9c2-structure-v1`. After those runs, the projector was tightened to filter stored descriptors and series counts by the exact selected capture, and PPAC coverage was changed from a fixed count to one bounded catalogue page. The implementation version is now `phase9c2-structure-v2`; structural tests cover it, but no live model run used that new projection ID. Both projection versions remain separate in the local store.

## Shared ontology, claims and review

`src/axiom/semantic_ontology.py` adds `SOURCE_TERM` and `NATIVE_SERIES` nodes plus publisher classification, exact binding and scoped semantic relation types to the existing `SemanticGraph` contracts. Legacy callers and legacy edge fingerprints remain intact. Native claim edges retain scope and claim identity so competing drafts do not collapse into a single triple.

`src/axiom/semantic_contracts.py`, `semantic_store.py` and `semantic_governance.py` add immutable evidence references, versioned claims, relation-specific obligations, event history, source-term/evidence dependencies and compare-and-swap graph publication. Deterministic checks verify that citations were emitted by tools, replay their content digests, resolve their captures and satisfy the relation's required obligation names. An attributed local operator must make the publish/reject/unresolved decision against the expected active graph version. The model may explore, draft, request evidence, revise, reject or abstain without that review step.

The refresh path compares added, changed and removed source terms. New terms and unchanged semantic definitions do not stale existing claims. A changed or removed endpoint, missing evidence or unavailable dataset adds an unresolved event for affected claims. Revalidation leaves unaffected claims and human rejections alone. Graph snapshots preserve which reviewed claims were visible at each version. Same-ID conflicting descriptor metadata remains rejected by the Phase 9B economic store. Arbitrary in-place source metadata revision is not supported; it follows the unresolved path.

## Agents and typed tools

`src/axiom/semantic_agent.py` implements:

- **Explorer:** `search_terms`, `inspect_term`, `find_counterexample`, `list_bindings`, `inspect_series`, `propose` and `finish`. Each batch allows four action rounds, and a run is capped at 18 model calls, 40 tool calls and three batches.
- **Adjudicator:** `request_counterexample`, `support`, `revise`, `reject` or `unresolved`. A requested counterexample must target a claim endpoint. A revision is checked against the same strict claim contract and always remains unresolved pending human or later agent review.
- **Deterministic coordinator:** assigns capture scope, enforces budgets, retains raw outputs and tool results, checks term/evidence handles and obligation names, and records failures instead of retrying invisibly.

`src/axiom/semantic_tools.py` is the only model-facing tool gateway. It does not accept a model-supplied provenance digest, source URL, native binding or review status. Fields such as `summary` or out-of-action `evidence_ids` are stored as explicitly untrusted annotations and never passed into tool execution.

After the live tranche exposed incomplete `propose` objects, the Explorer and Adjudicator prompts were amended to enumerate exact required fields. The JSON/action validators and scripted tests cover those contracts, but this prompt correction has **not** been re-run against a live model. See [EVALUATION.md](EVALUATION.md).

## Qualification and Phase 9D boundary

`src/axiom/semantic_qualification.py` returns six separate fields: semantic identity, raw-level comparability, temporal overlap, descriptive eligibility, mechanism plausibility and causal evidence. The day-one profile is one bounded demonstration policy: same exact geography, monthly calendar alignment, positive levels and at least 24 contiguous paired changes. Registered profiles also permit cross-geography percentage changes and index-versus-price growth. Those profiles do not make raw levels comparable and do not change semantic authority.

`src/axiom/semantic_graph.py` extends the existing graph with version-aware traversal, exact binding lookup, native history retrieval, claim/evidence inspection and a typed candidate export. The exact API and its limits are in [PHASE9D_CONTRACT.md](PHASE9D_CONTRACT.md). It exports candidates from claims already present; it does not run the full combinatorial discovery engine or promote drafts.

## CLI and reproduction

`src/axiom/semantic_cli.py` provides `project`, `run`, `graph`, `bindings`, `claim`, `candidates`, `review` and `trace` commands. Explorer and Adjudicator models can be routed separately with flags or `AXIOM_EXPLORER_MODEL` / `AXIOM_ADJUDICATOR_MODEL`.

The repository's existing `.venv` points at unsupported Python 3.15 and was missing declared packages. Checks in this handover used an ignored Python 3.13 environment:

```sh
python3.13 -m venv .venv-phase9c2
.venv-phase9c2/bin/python -m pip install -r requirements.lock
.venv-phase9c2/bin/python -m src.axiom.semantic_cli project
.venv-phase9c2/bin/python -m src.axiom.semantic_cli run \
  --mode targeted --query brinjal \
  --explorer-model qwen3:8b-q4_K_M \
  --adjudicator-model qwen3:8b-q4_K_M \
  --max-calls 9 --max-tools 20 --batches 2
```

The exact one-time model screen and live-tranche runners are `scripts/phase9c2/model_screen.py` and `scripts/phase9c2/live_evaluation.py`. They refuse to overwrite existing traces and verify the frozen projection/model digests before inference. See the evidence files in this folder for the executed runs.

## Deliberate limits

- No final UI, broad pair-enumeration engine, hosted model route or new model download.
- No product conclusion, coconut relation, causal claim or Phase 9A result is embedded in runtime logic.
- No independent human annotation, held-out acceptance score or causal validation occurred.
- The small live run produced no usable claim, so there is no agent-generated Phase 9D candidate or independently replayed descriptive association in this handover.
- The post-tranche explicit prompt-contract correction is scripted-test covered but requires the next bounded live trial described in [EVALUATION.md](EVALUATION.md).
