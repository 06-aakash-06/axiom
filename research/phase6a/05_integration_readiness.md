# 05 — Integration readiness observations

This section records observed source formats and unresolved mappings for architecture discussion. It is not a production adapter design.

## Kerala DES monthly price export

- Endpoint: https://ecostat.kerala.gov.in/dataset-download/86
- Response: CSV, UTF-8 with BOM, 166,416 bytes in this capture. Downloading the full export is small and practical; filtered HTML search pages are available, but a stable API contract was not found.
- Export row structure:
  - Month Begin Date: ISO-like date such as 2026-10-01; monthly period key.
  - Interval: MONTHLY.
  - Item: display label, e.g. Onion big (Kg.), Onion small (Kg.), Brinjal (Kg.).
  - Current Interval Average Price and Current Interval Average Price Unit.
  - Prev Interval Average Price and corresponding unit.
  - Prev Yr Interval Average Price and corresponding unit.
- Target row units: Item labels say Kg.; unit field says Rs. Treat the interpretation as Rs./kg for these labels only. Do not infer all 72 rows share the same physical unit.
- Stable identifier: exported CSV has no item code. Public page state exposes dimension IDs 4500, 4487 and 4501 for the three target labels, respectively. They are source-internal identifiers and need verification on refresh; do not treat them as public API contract.
- Row metadata: the public page state for October records updated_at 2026-11-02T21:49:04Z and approved_flag=1. This metadata is not in the CSV. Response retrieval timestamp is 2026-12-07T14:53:11.432777Z. No vintage/revision history was observed.
- Geography: dataset is identified as Kerala state average. The data file has no geographic column because the dataset itself is state summary. The method page describes prices collected at district headquarters; source aggregation and outlet weights are not encoded in rows.
- CPI match: frozen CPI has category code 01.1.7.4.1.01 for Onion and 01.1.7.2.1.03 for Brinjal, series Current, base year 2024, sector Combined, geography Kerala. CPI row fields include period, index_centi, yoy_centi, weight_text and imputation. The snapshots do not expose a direct key from these CPI items to Ecostat onion grades.
- Required unresolved semantic decisions: whether the DES dataset is accepted as a state retail context for Combined CPI; whether CPI Onion maps to either grade or weighted combination; whether any unit or price transformations are permitted; how to display the CPI provisional/final release status alongside Ecostat's unversioned export.

## Frozen CPI evidence

The current snapshot is SQLite and was successfully opened with read-only URI mode. PRAGMA integrity_check returned ok. The protected SHA-256 is recorded in artifacts/phase4/preserved.sha256 and verified again after the audit. CPI retrieval can provide state, sector, category and period facts without relying on a model. For this working slice, preserve the source's reported YoY measure and calculate comparisons from the stored index using deterministic arithmetic.

## MoSPI/eSankhyiki observations

- WPI response keys observed: base_year, year, month, major_group, group, sub_group, sub_sub_group, item and index_value; pagination metadata includes page, totalRecords, totalPages and recordPerPage.
- Item codes used in queries: onion 1101020103; brinjal 1101020104; crude petroleum 1204010001. Item codes are returned/queried within the selected WPI base and hierarchy; pin the base and retain returned labels.
- WPI endpoint returned actual 22-row samples without an API key. No explicit rate limit or revision status was found in the sampled response metadata. October 2026 is a retrieved row, but its provisional/final status is unknown here.
- IIP fields: base_year, year, month, type, category, sub_category, index and growth_rate.
- ISP fields: base_year, year, frequency, month, broad_sub_sector, index and growth_rate. Query returned Sep 2026 but no Oct 2026.
- SPPI fields: financial_year, service_producer_price_index, quarter, index and unit. Unit was “-”; financial_year filter returned multiple years for the requested quarter. Validate actual filter semantics before relying on it.
- NAS endpoint returned HTTP 500; no schema/sample to integrate.

## PPAC daily metro retail selling price PDF

- Official source: https://ppac.gov.in/uploads/page-images/1793944518_PP_9_a_DailyPriceMSHSD_Metro_06.11.2026.pdf
- The PDF was already present at data/raw/publications/retail_sample.pdf from prior project work. Existing HTTP metadata records retrieval at 2026-12-04T15:01:14Z, HTTP 200, 3,313,350 bytes and SHA-256 9803a1123bf1a78b29d0a07b4e87201e649f1359e4793af7db08d994de0bce47. The report is labelled Table Posted 6-Nov-26.
- Visible table structure: date of revision; petrol RSP columns Delhi, Mumbai, Chennai, Kolkata; date of revision; diesel RSP columns for the same cities. The unit is Rs./litre.
- A bounded pdftotext parse extracted 3,431 unique daily rows from 2017-06-16 through 2026-11-06. September 2025, October 2025, September 2026 and October 2026 each have every calendar day. Chennai petrol/diesel values are respectively 100.80/92.39 for Sep and Oct 2025, and 107.77/99.55 for every day in Sep and Oct 2026.
- The file is a dated PDF, not a query API. Refresh cadence and revision behavior for this exact report URL were not tested in Phase 6A. Reusing the archived PDF supports a reproducible static comparison; live acquisition and parsing remain separate feasibility work.
- Mapping: Chennai city pump prices can contextualize Tamil Nadu Combined CPI. They are not a state-weighted price series. Petrol/diesel Rs./litre cannot be compared as levels with CPI or WPI index values; compare within-series changes only.

## Read-only CPI comparison for the transport chain

- CPI category code 07 is Transport; 07.2.2 is Fuels and lubricants for personal transport equipment; 07.3 is Passenger transport services. The frozen CPI records expose category code, label, period, geography, sector, base year, index, published YoY and weight.
- Tamil Nadu/Combined/Current rows for Sep/Oct 2026 are all present. Transport: 105.30→105.45, published YoY 4.59%→5.31%; 07.2.2: 106.60→106.60, YoY 6.88%→6.88%; 07.3: 104.92→105.26, YoY 2.99%→3.11%.
- This supports descriptive comparison across the observed chain. It does not provide a full contribution decomposition or establish that WPI crude causes a CPI transport category change.

## Access and source blockers

- AGMARKNET OGD catalogue and schema metadata exist, but a direct small API request returned HTTP 400 “missing Authorization” and the API detail page said no ready API for the resource. No key was available; none was requested. A future phase must use an official public export or obtain an authorized key through the normal process.
- NHB reports require stateful ASP.NET form submissions. Public controls loaded, but all tested target queries were empty. State values in stored HTML have been redacted; raw-response hashes remain in sidecars. Do not store or reuse ephemeral form-state tokens.
- DCA current retail requests timed out twice. Its historical form exposed CAPTCHA; no automated bypass was attempted.
- Tamil Nadu DES annual crop report index was discoverable, but the actual report link reached Google Drive sign-in. No report or 2026 monthly observation was obtained.
- Kerala agriculture annual records may add medium-run supply context, but the target publication was not sampled and historical EARAS coverage ends in 2023–24. No target-period crop volume or arrival series is established here.
- Kerala Ecostat dataset licence/reuse terms were not visible in the pages checked; confirm before public redistribution.

## Minimal feasibility boundary

The captured material is enough to prototype a read-only research demonstration after design approval: retrieve CPI facts from the frozen database, read the bounded Kerala CSV or the pre-existing PPAC PDF plus captured WPI JSON, display source dates/units/release state, calculate same-series changes, and disclose geographic or semantic mismatches. It is not enough for production refresh/version reconciliation, operational multi-dataset querying, full transport contribution decomposition or causal explanation. No adapter, schema migration, graph edge, API integration or application change was made in Phase 6A.
