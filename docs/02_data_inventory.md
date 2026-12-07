# 02 Data inventory

## Official CPI 2024 snapshot

| Series and grain | Scope | Rows | Index / YoY coverage |
|---|---|---:|---|
| Current General | January 2025–October 2026; national plus 36 states/UTs; Rural/Urban/Combined where present | 2,420 | 22 index months; 10 published YoY months |
| Current division | 12 divisions | 29,040 | 22 / 10 months |
| Current group | 43 groups | 101,904 | 22 / 10 months |
| Current class | 92 classes | 211,354 | 22 / 10 months |
| Current subclass | 162 subclasses | 369,402 | 22 / 10 months |
| Current item | 358 category codes nationally across the dissemination grid | 799,568 | 22 / 10 months |
| Linked Back General | January 2013–December 2024; All India only, three sectors | 432 | 144 index months; 132 YoY months |
| **Total** | Current and Back | **1,514,120** | All have indices and a returned weight; 688,436 published YoY observations |

Completeness is against the 4 December response envelope and the relevant filters. Other current partitions have the same 37-area, three-sector domains as General, with category-specific geographic coverage. See the [quality report](04_data_quality_report.md) for missing combinations. The 2024 reference year and the start of detailed current-series observations are separate concepts. [Official CPI APIs](https://esankhyiki.mospi.gov.in/macroindicators?product=cpi&tab=api)

## File register

| Workspace path | Content and coverage |
|---|---|
| `data/raw/cpi/` | 353 byte-preserving gzipped public JSON bodies and matching HTTP sidecars. Current partitions are by month and level, with every reported page captured. |
| `data/raw/metadata/` | Base, Current and Back filters; all matched Sep/Oct CPI catalogue tables. The catalogue annex identifiers and filenames are preserved as metadata. |
| `data/raw/bridge/` | 432 older 2012-base API General rows, matched years and sectors only, to audit the 2024 Back series. |
| `data/raw/publications/` | Ten CPI 2026 release editions: nine PDFs and the official June HTML. Also keeps the methodology, dissemination metadata, release calendar, official Annex 5.3 XLSX and pandemic release. |
| `data/raw/infrastructure/` | Portal discovery manifests and active Swagger, pinned upstream reference source, organisation catalog and live MCP exchange payloads. |
| `data/raw/probes/`, `data/raw/validation/` | Successful and failed direct request probes and two narrow live benchmark queries. Each sidecar records status, request and time. |
| `data/raw/catalogue/` | The eight Sep/Oct direct attachment responses. They are HTML shell bytes, preserved with the path and headers so the failure is reproducible. |
| `data/processed/cpi.sqlite` | Observation, metadata and provenance tables, 23,208 official workbook records, and 132 extracted release observations. |
| `data/processed/quality.json` | Complete data profile, missingness, validation, weight tests, revisions and source-reconciliation diagnostics. |
| `data/processed/division_contributions.csv` | Computed January–October 2026 YoY decomposition for all 12 All India Combined divisions. |
| `docs/benchmark.jsonl`, `docs/ontology.json` | Machine-readable question benchmark and conceptual schema. |

Supplementary series were sampled for the cross-dataset investigation. The raw folder holds source PDFs/HTML and narrow eSankhyiki samples for WPI, IIP and NAS, plus PPAC price publications and RBI mechanism evidence. The roles and access limits appear in [Supporting datasets](07_supporting_datasets.md).
