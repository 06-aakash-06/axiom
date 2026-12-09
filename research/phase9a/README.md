# Phase 9A research package

**Purpose:** evidence-only data feasibility and demonstration-scope analysis for the 9 December 2026 Axiom review. No production source, UI, database, or architecture was changed.

## Start here

- [Final analysis and recommendation](FINAL_ANALYSIS.md)
- [Machine-readable candidate source register](dataset_inventory.csv)
- [Weighted decision scores](decision_matrix.csv)
- [Weight sensitivity results](sensitivity_analysis.csv)
- [Deterministic analysis script](analyze_feasibility.py)
- [Quarterly freight compatibility extraction](analyze_sppi.py)
- [Derived coverage and compatibility](derived/series_coverage.csv) and [compatibility matrix](derived/compatibility_matrix.csv)
- [Exploratory relationship screen](derived/exploratory_relationship_screen.csv), [movement flags](derived/robust_movement_flags.csv), and [analysis summary](derived/analysis_summary.json)
- [Quarterly railway freight coverage summary](derived/railway_freight_sppi_summary.json); extracted 14-value series and CPI quarter comparison are local derived files
- [Kerala Market Intelligence #85 item coverage](derived/kerala_market_intelligence_coverage.csv) and [relationship screen](derived/kerala_market_intelligence_screen.json)
- [Market Intelligence #85 analysis script](analyze_kerala_market_intelligence.py)

## Reproduction and scope

Run **python3 research/phase9a/analyze_feasibility.py**, **python3 research/phase9a/analyze_sppi.py**, and **python3 research/phase9a/analyze_kerala_market_intelligence.py** from the repository root. They read the frozen CPI SQLite database plus captured public-source samples and write only under **research/phase9a/derived/**. They check the CPI database integrity and the PPAC capture hash before calculation. They do not call an LLM, access the network, alter the database, or run application tests.

Public-source samples and per-request capture sidecars (including DES datasets 85 and 86, the Price Manual, and release calendar) are retained locally in **samples/** and **metadata/**. The selected Table 15 transcription, 14-value railway freight extraction, and dataset-85 centre-price input values are also local. They are excluded from Git because several source pages do not state clear redistribution terms and the raw data is not needed to review the analysis. The report names the official source URLs, extraction paths, record counts, observed coverage, and known limits. Re-downloading a live source may return a later vintage.

The correlation outputs are exploratory screens, not tests of a causal model. The existing CPI/state-price screens use at most 21 changes; the seven same-centre dataset-85 price pairs use up to 46. Dataset 85 has no P/S/T price-class, market weights, arrivals or volumes in its export. The scheduled 2025 stock/arrivals release is 31-Dec-2026, after the demo deadline. The screens include multiple comparisons and selection effects, do not adjust for seasonality or confounding, and do not claim statistical significance. The 2026-10 CPI observation is provisional. WPI October is also provisional.
