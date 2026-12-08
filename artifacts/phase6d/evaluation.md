# Phase 6D evaluation

The complete offline suite passed **77/77**. Eight new tests cover independently specified candidate permissions, identity, direction, cycle and depth limits, scope, temporal and vintage policy, independent comparator arithmetic, observed divergence and controlled extension. The Phase 6C candidate script did not generate the graph expectations. Its independent raw extraction supplies the numeric oracle where its source sample overlaps. This is deterministic evaluation authored in the same development effort. Independent natural-language acceptance remains outstanding. [Offline test log](offline-tests.log)

## Executed demonstrations

The reference window was September–October 2026. Each case used the same typed traversal and qualification interface.

| Target CPI scope | Direct obligations | Contextual candidates | Rejected | Hypotheses | Result |
| --- | ---: | ---: | ---: | ---: | --- |
| Tamil Nadu Combined transport | 2 | 12 | 0 | 6 | Crude WPI rose 6.1754% while both Chennai pump series and CPI fuel were flat. Passenger-service CPI rose 0.3241%. Published Transport YoY rose 0.72 pp. |
| Kerala Combined onion | 2 | 4 | 0 | 1 | Published YoY rose 2.05 pp. The numerator term was −6.7044 pp and the denominator term was +8.7558 pp. DES grades remain distinct context. |
| Kerala Combined brinjal | 2 | 3 | 0 | 0 | Published annual inflation rose 1.05 pp while annual growth in DES prices fell 5.0214 pp. CPI and national WPI monthly index movements were both negative. |
| All India Combined onion | 2 | 2 | 2 | 1 | Monthly CPI rose 0.7557% while WPI fell 6.4706%. Annual changes diverged as well. Both Kerala DES grades were rejected for national use. |
| Tamil Nadu Urban onion | 2 | 2 | 2 | 1 | The published rate fell 0.79 pp. The query retained Urban sampling, excluded Kerala DES and allowed WPI as national context. This scope was outside the Phase 6A investigation scripts. |

Direct obligations refer to the published CPI movement and the exact-scope CPI indices for the comparator diagnostic. Counts include separate measures and obligations within the same dataset. All 76 selected operand occurrences replayed against their source bindings. Sixty matched an independent read of the original SQLite snapshot or the archived WPI, DES and PPAC source. Twenty-eight native comparisons, five mechanical decompositions and five scoped observed relationships replayed successfully. Twenty-two same-series comparisons were also independently reproduced from the raw extraction. The outside-scope test and additional CPI fuel-item pairs were checked by the native source verifier where the Phase 6C extraction had no matching entry. [Query and evidence records](demonstrations.json) · [Counts](summary.json)

Transport's index-derived change of +0.7243 pp comprised +0.1490 pp from the current numerator and +0.5753 pp from the prior-year denominator under the numerator-first convention. The separately verified published change was +0.72 pp. This supports a mechanical comparator explanation. Landed cost, pricing decisions, state exposure and fare controls remain unresolved. [Observed relationships](observed-relationships.json)

## Negative and preservation results

- A query that genuinely requires published 2025 CPI YoY is rejected. In the same run, the index comparator requiring unavailable 2024 indices is rejected separately. Available 2026 published rates and 2025 index operands qualify when the evidence purpose asks for those values.
- A strict publication policy rejects context with unknown metadata. An unknown-accepting policy makes that status explicit. Exact unavailable editions and incompatible posted-table/final requirements are covered by tests.
- Simulated review added an existing daily PPAC native series without changing traversal. The daily series was rejected in a monthly query and directly usable for its exact daily Chennai target. The petrol-to-diesel proposal failed validation and was rejected.
- The first new test run expected CPI and national WPI brinjal monthly directions to differ. The frozen data returned alignment. The corrected test keeps that result and checks the separate CPI/DES annual divergence documented in Phase 6A and reproduced in Phase 6C. No source data changed.
- The old Phase 6C preservation command stopped on the already-committed public authorization change to `AGENTS.md`. The Phase 6D checker verifies the older manifest against its pinned Git bytes for authorized changes, validates the operational worktree against the actual Phase 6D baseline, checks the historical rule ledger and evidence manifests, verifies 119 Phase 6A sidecars plus 115 archived samples and two Phase 6C capture hashes, and checks SQLite integrity in read-only mode. All Phase 6D checks passed. [Negative cases](negative-cases.json) · [Mapping review](mapping-review.json) · [Preservation log](preservation.log)

## Reproduction

Run from the repository root with Python 3.13, Poppler's `pdftotext`, and the original ignored snapshot, archived captures, source documents and ledger restored. Existing paths and hashes are documented in the repository's data policy. Exact replay requires the matching frozen inputs.

```sh
PYTHONPATH=. .venv313/bin/python artifacts/phase6d/check_preservation.py
.venv313/bin/python -m unittest discover -s tests -v
PYTHONPATH=. .venv313/bin/python artifacts/phase6d/demonstrate.py artifacts/phase6d
```
