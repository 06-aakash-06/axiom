# Phase 9G.3 — catalogue discovery and analytical expansion

**Branch:** `codex/phase9g3-economic-discovery`

**Base:** Phase 9G.2 continuation `ce59784a02828eafe44b368d6bc6bdd1288ccf5e`

**Evidence:** [SURVEY_EVIDENCE.json](SURVEY_EVIDENCE.json)

## Outcome

Axiom can now accept a commodity-free request, derive the explicit Kerala scope, screen a bounded cross-source candidate frame, replay a deterministic set of descriptive analyses, and carry each result into the existing versioned graph inspector. The survey makes **zero inference calls**. The result is a deterministic comparator study, not model-owned selection, semantic learning, or publication.

## Implemented contracts

- `semantic_frontier.py` builds a deterministic descriptor frame of at most 12 native terms per source, retaining exact native IDs. Native-label strata are sampling hints only; they are not mappings or claims of economic equivalence.
- The 62-term sample is used for metadata-only profile qualification. Twelve terms are selected as graph seeds; up to 12 additional nodes may be added only through accepted graph paths. This capture had no accepted traversable neighbours, so the graph expansion returned zero. The remaining 50 sampled terms were still eligible for descriptor pairing.
- `semantic_discovery.py` screens no more than 24 descriptor pairs. `_round_robin_groups` interleaves available source-pair families so a large within-source family cannot consume the entire attempt budget before cross-source opportunities. Each pair still has to pass the existing native binding and profile qualification.
- `survey_selection.py` adds the typed `FollowupSelectionHook`, request and decision contracts. The active `DeterministicSurveyComparator` selects up to eight initial screens, then up to 12 total evaluations using coverage, outcome and stability strata under a 36-lag-cell budget. Coefficient magnitude is not a selection input. The model hook is an extension point only.
- Selection ties use stable exact native-binding keys, not run-scoped candidate IDs. Catalogue-wide pair-family interleaving is confined to catalogue mode; existing topic-scoped ordering remains intact.
- `DiscoveryCoordinator` routes blank/generic catalogue questions through the existing coordinator and replay path. `semantic_cli.py` exposes preview and execution; `local_ui.py` exposes the same flow, findings, exact binding identifiers, signed and lagged results, replay state, unexecuted follow-ups and versioned graph links.
- No semantic graph version or authoritative claim was changed. Statistical findings remain statistical and are not rendered as semantic edges.

## Captured survey

The local pinned projection contains **2,161 terms** across CPI (668), Kerala agriculture (90), Kerala DES (72), Kerala market (190), PPAC (2) and WPI (1,139). The bounded candidate frame contains 62 terms: 12 from each source with at least 12 terms, and both PPAC terms. The other **2,099 terms** are outside the sample; their pair eligibility is unknown.

Within the sampled Kerala frame, the metadata screen found **112 profile-qualified opportunities**: 45 CPI–CPI, one CPI–Kerala DES and 66 Kerala DES–Kerala DES. It attempted 24, all eligible, with zero blocked. The 24-attempt cap left 88 opportunities unattempted; the 12-evaluation cap left 12 eligible attempts unevaluated. The metadata pre-screen excluded 164 incompatible binding combinations. These counts do not estimate catalogue-wide prevalence.

The deterministic comparator used eight pre-outcome screens and four outcome-informed follow-ups. It evaluated 12 pairs using 32/36 lag cells. All 12 numerical results passed source verification and independent replay. Results included 10 DES within-source price pairs, one CPI–DES pair and one CPI within-source index pair. The captured classifications were three strong positive, five moderate positive, two weak positive, one moderate negative and one weak negative. Stability dispositions included stable, unstable, not stable/unstable, short-history sensitivity-consistent, and sensitivity-sign reversal; these are exploratory profile labels, not validated triggers.

Representative results:

| Native pair | Descriptive result | Qualification |
| --- | --- | --- |
| Kerala DES Brinjal–Potato prices | `r=+0.505`, `n=30`; lag −1 `+0.158`, 0 `+0.505`, +1 `+0.161` | Stable under the existing profile; association only |
| Kerala DES Onion small–Brinjal prices | `r=+0.539`, `n=30` | Stable under the existing profile; association only |
| Kerala CPI Tomato index–DES Tomato price | `r=+0.964`, `n=21`; leave-one-out `+0.959` | Short-history sensitivity-consistent cross-source descriptive result |
| Kerala CPI Onion–Coconut oil indices | `r=−0.074`, `n=21`; leave-one-out `+0.001` | Weak negative with a sensitivity sign reversal |
| Kerala DES Tapioca Raw–Brinjal prices | `r=−0.216`, `n=30`; lag −1 `−0.046`, 0 `−0.216`, +1 `−0.091` | Moderate negative; stability profile did not qualify it as stable |
| Kerala DES Carrot–Brinjal prices | `r=+0.342`, `n=30`; lag +1 `−0.215`, `n=29` | Same-period and lagged signs differ |

One separately pinned DES Cabbage monthly price history passed the frozen MAD diagnostic and independent replay. Its baseline (May 2024–May 2026) had 24/24 usable changes and its scan (June–November 2026) had 6/6. The diagnostic flagged June 2026 at signed score `+3.678`. This is a retrospective abnormal-movement screen, not a forecast, validated trigger or causal explanation.

Five deterministic follow-up opportunities are preserved in the JSON evidence and shown as unexecuted in the UI. The final run stopped at its 12-evaluation cap.

## Application and compatibility checks

The command-line preview and execute routes completed on the local captures. The execute command returned exit code 0, `status=complete`, `selection_strategy=deterministic_comparator`, `model_calls=0` and `model_owned_selection=false`.

The loopback UI returned HTTP 200 for its initial GET, preview POST and execution POST. The rendered result shows the deterministic zero-call path, signed and lagged findings, replay, anomaly diagnostics and follow-ups. The versioned graph inspector rendered against the pinned projection and graph version; its native-term neighbourhood contained two nodes, one connected edge and two ordered paths, with zero dangling edges. No statistical result was promoted into that graph.

The existing deterministic CPI decomposition route also completed with zero model calls: one finding, four source observations, a calculation replay and an independent result replay. Factual-route regression tests use a deterministic proposal fixture, so they exercise the factual verifier without calling a model. The four mandatory CPI reference expectations remain in `tests/test_references.py`; its official-source request test was not run in this zero-hosted-request phase.

## Reproduction

Run from the repository root after restoring the authorized pinned local data described in [docs/repository-data.md](../../docs/repository-data.md):

```sh
python -m src.axiom.semantic_cli discovery preview \
  "Explore Kerala's economy and identify interesting relationships worth investigating." \
  --scope Kerala
python -m src.axiom.semantic_cli discovery execute <RUN_ID> \
  --scope Kerala --max-model-calls 0
python -m src.axiom.local_ui --port 8765
```

The preview prints a new run ID. Confirm that exact ID and geography in the execute command. The UI is at `http://127.0.0.1:8765/discovery`. README setup uses Python 3.13.11 and the locked core dependencies; a fresh clean install and timed setup have **not** been verified.

## Verification and limits

- Focused catalogue, factual and Phase 9E application checks: **30 passed, 39 subtests passed**.
- Focused investigation and Phase 9G.2 graph/reader compatibility: **23 passed**.
- Full offline regression: `.venv-phase9c2/bin/python -m pytest -q --ignore=tests/test_references.py` — **200 passed, 154 subtests passed in 139.09s**.
- No external data requests, model inference, model download, database rebuild or ingestion were performed. The live official-source CPI reference test was deliberately excluded because it issues hosted requests.
- **Engineering/replay:** passes for this bounded captured sample: zero blocked attempted pairs, all 12 displayed numerical results independently replayed, and zero dangling graph edges in the inspected neighbourhood.
- **Gate D:** partial evidence only. The bounded descriptive run is reproducible, but this is not independent statistical validation or confirmation on an unseen time window.
- **Gate C:** not evaluated; semantic-model suitability and semantic acceptance remain unresolved.
- **Gate CD:** not passed or evaluated; there was no model-built semantic knowledge used by a second reasoning agent.
- Independent human evaluation, causal tests, cross-geography analysis and catalogue-wide coverage beyond the sampled frame remain outstanding.
