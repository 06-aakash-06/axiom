# AXIOM Phase 6C executive handover

Phase 6C completed both work packages locally. The [bounded factual replay](factual/README.md) corrected the provisional CPI rate selection, the signed endpoint comparison, and the false geography rejection. The prior independent factual confirmation remains failed at 13/17 supported correctness, with one critical measure error. The new replay used exposed questions and provides regression evidence only.

The [typed dataset service](../../src/axiom/datasets.py) can serve the bounded Phase 6D design work. Its qualification output can inform candidate contextual relationships. Any future traversal still needs its own validation and a separate policy for mapping and inference.

## Catalogue and retrieval

| Dataset | Native scope and unit | Available source and limits |
| --- | --- | --- |
| OEA/DPIIT WPI via MoSPI eSankhyiki | All India, monthly index, base 2022–23. Crude petroleum 1204010001, onion 1101020103, brinjal 1101020104. | Three frozen request/response pairs, January 2025 through October 2026. Item code binds through the archived request and item label through the response. Publication vintage and provisional/final status are unknown. |
| PPAC metro fuel RSP | Daily petrol and diesel prices in INR/litre for Delhi, Mumbai, Chennai and Kolkata. Monthly arithmetic means require every calendar date. | Posted 6 November 2026. Parsed 3,431 dated rows from 16 June 2017 to 6 November 2026. Partial boundary months reject; for example November 2026 has 6/30 days. City prices are unweighted reference prices. |
| Kerala DES dataset 86 | State monthly retail prices in INR/kg. Onion big 4500, onion small 4487, brinjal 4501. | All 31 months from May 2024 to November 2026 in the capture. The CSV carries labels; the frozen dataset search pages identify codes. Market counts, composition, weights and edition history are unknown. |
| MoSPI CPI benchmark | Current base 2024 CPI snapshot. Published index points and YoY percent stay distinct. | The existing CPI lookup supplies scope, status and source references. Raw rows are replayed through the existing verifier. Snapshot vintage is retrieval time; the bounded factual path uses separate as-issued archives for named editions. |

`Request(dataset, code, geography, period, unit, frequency, population)` validates native dimensions before any lookup. `FrozenDatasets.retrieve` returns a typed observation. The catalogue binds publisher and statistical construct; the observation adds series identifiers, geographic granularity, population, native measure and base, period, release status, edition, vintage, retrieval time, source URL/hash, row or page/column locators, and completeness counts. Metadata uses separate `unknown` and `not_applicable` values. For PPAC, the evidence retains the contributing daily locations and exact calendar-day aggregation. Reported DES monthly averages retain the publisher's aggregation caveat.

`FrozenDatasets.compare(reference, baseline, operation)` supports reference-minus-baseline differences and relative percent changes for the same native series. Rates use percentage-point differences. Cross-series comparisons, incompatible units or base years, coincident periods, incomplete operands and nonpositive relative-change baselines reject. Exact rational arithmetic is serialized as strings in the evidence. `verify` and `verify_comparison` rebind the typed request and compare the full observation or calculation. Create a fresh service instance for a fresh source replay because one instance caches its parsed Kerala and PPAC snapshot. Runtime replay shares the deterministic adapters. The evaluation also uses independent SQL, CSV/JSON reads and tokenized PDF extraction.

## Qualification policy

[`qualify`](../../src/axiom/dataset_qualification.py) takes a candidate, target and requested periods, plus an optional final-publication requirement. It returns a machine-readable status and a reason for each checked dimension. Direct applicability requires a compatible native statistic and scope. Explicit contextual relationships cover transport components, national crude WPI and bounded Chennai pump-price context for Tamil Nadu transport, and scoped onion/brinjal CPI and complementary series. These relationships grant contextual use only and confer no substitution authority.

Unmapped candidates are incompatible. Coverage failures, including a missing day or unavailable required edition, produce insufficient coverage. An unestablished required final status produces unknown qualification. Dimension results are retained even when another dimension determines the overall status. Precedence is incompatible, insufficient coverage, unknown, contextual, then directly applicable. Values and directions play no role in eligibility.

## Executed investigations

- **A · Tamil Nadu transport and fuel.** Tamil Nadu Combined Transport CPI rose from 105.30 to 105.45 between September and October 2026 and its published YoY rose from 4.59% to 5.31%. The prior-year index fell from 100.68 to 100.13, so both the higher current numerator and the lower year-earlier comparator raised the ratio. Personal transport fuel CPI stayed at 106.60 and 6.88% YoY. Passenger services increased from 104.92 to 105.26. National crude WPI rose from 142.5 to 151.3 (+6.18%); Chennai petrol and diesel stayed at INR 107.77 and INR 99.55 per litre for every day in both months. Both Chennai fuels were also flat between September and October 2025, at their lower 2025 values. The results do not establish pass-through, contribution weights, or causation.
- **B · Kerala onion.** Kerala Combined onion CPI fell from 142.39 to 138.01 while published annual inflation rose from 117.96% to 120.01%. The year-earlier index fell faster, from 65.33 to 62.73. Kerala DES onion big fell from INR 61.46 to INR 59.80/kg, while onion small rose from INR 102.90 to INR 119.62/kg. All India onion WPI fell 6.47% month on month. Each grade and market stage remains separately qualified and recorded.
- **C · Divergence.** Kerala CPI brinjal YoY rose from 1.42% to 2.47% while Kerala DES brinjal price growth moved from +1.65% to −3.37% based on the directly captured annual comparators. National brinjal WPI fell 7.05% month on month. All India onion CPI rose 0.76% month on month while onion WPI fell 6.47%. Published All India onion CPI YoY rose 8.09 percentage points, while the corresponding WPI index-derived YoY fell 10.94 points. Index-derived rates and published rates can differ slightly due to precision or source calculation, so both are preserved. The qualification rules preserve all these directions.

## Verification and reproduction

The investigation run verified 72 observations and 66 comparisons against independent reads of the frozen source captures or read-only CPI tables, and against a separate runtime replay instance. It recorded 12 unavailable 2025 published CPI YoY values. The 2025 index observations remain available as comparators. [JSONL evidence](investigations.jsonl) contains typed requests, exact expected values, locators and replay results. [Numerical checks and qualification details](independent-checks.json) contain the display summaries and reasons.

The [offline suite](offline-tests.log) passed 69/69, including seven dataset tests and three bounded factual regression tests. [Preservation checks](preservation.log) verified the CPI database, confirmation freeze and scoring history, earlier protected data and results, all 119 Phase 6A sidecars and 115 local sample hashes, plus the PPAC PDF and sidecar. The pre-existing unstaged formatting change in the Phase 6B.2 handover was left in place and excluded from Phase 6C commits.

Run from the repository root with the original ignored data and samples restored, Python 3.13, and Poppler `pdftotext` in PATH. Source locations and hashes are recorded in the Phase 6A manifest, PPAC source manifest and CPI snapshot manifests. No source downloads are needed when the archive is present.

```sh
PYTHONPATH=. .venv313/bin/python artifacts/phase6c/check_preservation.py
.venv313/bin/python -m unittest discover -s tests -v
PYTHONPATH=. .venv313/bin/python artifacts/phase6c/investigate.py artifacts/phase6c/replay.jsonl
```

The investigation runner requires a new output path. See the [factual replay instructions](factual/README.md) for the local Qwen run. The dataset service is standalone and frozen. Refresh/revision reconciliation, causal interpretation, expanded coverage, graph traversal and natural-language access to complementary data are outside the implemented scope.

## Publication and commits

- Preserved unpublished confirmation `c3bf92efd68239d6f3974c19931c9e583ac2e373`.
- Factual hardening and replay `33358e0`.
- Dataset infrastructure and tests `7a8fd4d4038c70e660cba73a3cff306152e5bd2d`.
- Investigation evidence and this handover are in the subsequent local evaluation commit.

GitHub reported PUBLIC and its `main` remained at `4ca899575600deac62ddfb7abb5451e841a4989b`. Phase 6C did not push or change repository visibility. Raw captures and local datasets remain excluded from the commits.
