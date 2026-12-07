# 03 Experimental methodology

## Audit and frozen inputs

Read-only SQLite contains 1,513,688 Current and 432 Back observations, 23,208 workbook weights and 132 captured publication records. All eight Phase 1 tests passed before implementation. The input database SHA-256 is checked before both model and deterministic experiments. The freeze predates hypothesis search.

| Dataset | Discovery | Held out | Design |
|---|---:|---:|---|
| A · official temporal | 1,008 | 918 | Stable hash sampling within month × sector × hierarchy level. |
| B · official hierarchy | 840 | 756 | Same strata for published parents and their matching child partitions. |
| Blinded synthetic temporal | 240 | 240 | Scale 50 times a lag-4 difference divided by the sum. The generator alone assigns targets. |
| Blinded synthetic hierarchy | 240 | 240 | Normalised average with squared positive weights. The generator alone assigns targets. |

Official discovery targets are January–July 2026 in geography IDs 1–25. Held-out targets are August–October in IDs 26–37. Lag and child operands originate in the target geography block. The split tests different months and places under the same publisher's compilation regime. Synthetic inputs use separate seeds, file names, IDs and namespaces. Each official case traces to the target and operands by SQLite observation ID. The scripts compare selected published relationships within the frozen sample; A also checks availability and matching lags across the full Current panel.

## Baselines and evaluation

- **Schema-only** abstains without a definition. **Metadata plus methodology** uses a curated mapping from the official definitions. It has no access to synthetic truth.
- **Blinded model-only** chooses one expression per call. Both installed models receive anonymous fields and grammar definitions, first without observations and then in separate calls with six fixed discovery examples. The payloads omit CPI names, reports, benchmark keys, expected formulas and held-out outcomes. Models cannot execute tools. In the optional seeded search, their once-proposed choice enters the starting tier. The prompt costs an additional six label exposures before any overlap with race labels.
- **Deterministic exhaustive** tests every grammar expression over the discovery pool. **Flat budgeted random** starts with all candidates. **Staged random and targeted** share ten seeds, a first common query, a cap of eight labels and the stopping rule. **No refinement** keeps the intentionally restricted starting tier. The flat comparator tests how much refinement depends on that restriction. **No confirmation** leaves empirical status intact and withholds methodological promotion.
- Score expression identity against the declared oracle, then require all eligible held-out cases to pass. Record wrong selections, wrong acceptances, published-value interval pass rate, point MAE, maximum absolute error, rejected candidates, label evaluations, input-only prediction probes and time. Search times exclude extraction, PDF review, independently scored validation and model calls.

C is a scoped extension with real Back discovery through 2021 and validation across 2022–2024, plus deliberately incompatible queries assembled from official records. The separate rare-counterexample run is exploratory. Six cases out of 240 discriminate between the two candidate lags in each independently seeded synthetic split. Repeated selector seeds share the same fixtures and show trajectory variability.
