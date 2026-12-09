# Axiom Phase 9B handover

**Verdict: Phase 9B core acceptance passed.** Both Kerala DES exports are available in full through the typed data layer. The same catalogue serves the existing national and state CPI foundation, PPAC, the full WPI result for the requested base and window, and selected Kerala agricultural tables. The Phase 9C semantic work has its input contracts and remains a separate phase.

The implementation starts from the approved Phase 9A revision `e02b77b3a468eab506200be24f972b4833bc4e5d`. The implementation commit is `66be5a9166ac77d5e007f9ef20c29a25f594208e` on `codex/phase9b-economic-data`. The December 9 design presentation was inspected locally. The original assignment PDF could not be located. The brief and the pinned November 12 MoSPI release supply the four assignment reference pairs.

- [Data and interface design](ARCHITECTURE.md)
- [Reproduction commands and source requirements](REPRODUCE.md)
- [Machine-readable inventory, source verification, and sample observations](data-audit.json)
- [Pinned source manifest](pinned-manifest.json), [bulk WPI capture manifest](wpi-bulk-manifest.json), and [separate DES refresh manifest](des-refresh-manifest.json)
- [Phase 9A source feasibility and decisions](../../research/phase9a/FINAL_ANALYSIS.md) and [Phase 8A application and governance handover](../phase8a/MASTER_TECHNICAL_HANDOVER.md)

## Before and after

| Dataset and grain | Before Phase 9B | After Phase 9B | Coverage |
| --- | ---: | ---: | --- |
| MoSPI CPI, geography, population and category | 1,514,120 SQLite rows | Same 1,514,120 rows, plus continued access to the existing 132 archived release rows | Current 1,513,688 rows, Jan 2025–Oct 2026, 37 geographies and 668 categories. Back 432 rows, national headline, Jan 2013–Dec 2024. Both are base 2024 with separate native editions. |
| Kerala DES 85, monthly market-centre average | Research capture; 0 integrated | 28,126 values, 190 exact labels, 662 series | 44 district/centre paths across 14 districts, Jan 2023–Nov 2026 |
| Kerala DES 86, monthly statewide average | 155 values across 5 adapter series | 2,215 values, 72 exact labels and series | Kerala, May 2024–Nov 2026 |
| WPI, national monthly index | 66 values across 3 adapter series | 25,014 slots across 1,137 official codes and 1,130 distinct labels, with 24,934 available values | Base 2022–23, Jan 2025–Oct 2026, groups and items across the official catalogue |
| Kerala agriculture, crop-year statistics and monthly farm prices | Research extracts; 0 integrated | 1,188 slots, 968 available values, 90 table-scoped native codes, 495 series | 2024–25 annual state and district series, Jul 2024–Jun 2025 statewide farm prices |
| PPAC retail fuel, daily city value | 3,431 source dates, 27,448 published city/fuel values | Same PDF and retrieval plus catalogue discovery | Delhi, Mumbai, Chennai and Kolkata, Jun 2017–Nov 2026. Derived calendar means require every day. |

The complementary SQLite file contains **56,719 stored slots**. Of these, 300 are explicit missing values and 176 are observations from the separately identified Phase 9A WPI capture, all matching the corresponding bulk values. With one primary capture per complementary dataset there are **56,243 available observations**. The two DES captures contain no null current values. Dataset 86's prior-period fields remain attached to their source rows. CPI index and YoY share a physical source row and are exposed as separate measurement series. PPAC's daily values and derived monthly means remain projections of the source, outside the complementary SQLite totals.

### Quality and native scope

- Dataset 85 retains exact product, district and centre labels. It has 1,466 absent monthly positions between individual series endpoints, and 134 records across four native labels whose denominator is unavailable. Market class, transaction stage, quantities, arrivals, dispatches, daily quotations, weighting and sample definition are unknown. Centre averages carry no statewide roll-up.
- Dataset 86 has six absent monthly positions between individual series endpoints. All current price units are interpretable from the currency and native label. The retained lag fields have one previous-month blank and 22 prior-year blanks. Loose, branded and varietal products have separate native identities.
- WPI has 80 explicit missing value cells and no absent positions between the stored series endpoints. The publisher exposes category identifiers and hierarchy. Some parent labels are unavailable in the official filter catalogue and their publisher codes remain available. The WPI API responses contain no release-document binding, so row-level publication status and revision vintage are unknown. Download time is recorded separately.
- Agricultural Table C covers 18 statewide crops. Two Table 3 panels cover all 14 districts for the reported paddy total and seasons, plus groundnut, sesamum, coconut, sunflower and mustard. Table 15 provides all 63 monthly farm-price rows with 220 published blanks. Table C's production footnote identifies rice for the paddy row, and the farm-price paddy varieties keep individual identities. Coconut output and yield preserve the published nut-based units.
- The CPI snapshot has every index field and 825,684 empty YoY fields, including the early months before reported annual changes. It retains the original source, imputation and release-status evidence. Kerala remains one geography in the national snapshot.
- The remaining Table 3 panels and other agricultural tables are deferred. Table layouts and unit footnotes vary, and extraction is bound to the checked 2024–25 report. The Phase 9A feasibility record documents bounded DCA and Tamil Nadu samples, unavailable compatible arrivals and volumes, and unverified AGMARKNET or IMD downloads. These sources have no role in Phase 9B acceptance.

## Verification and execution

| Check | Result |
| --- | --- |
| Original checkout offline suite | 98 passed in 40.928 seconds |
| Final offline suite | 109 passed in 30.032 seconds, including 11 independent fixture tests for Phase 9B. [Test receipt](test-receipt.txt) |
| Source-row reconciliation | All 30,341 DES rows and all 25,190 response rows across the two WPI captures |
| Independent observations | 176/176 targeted WPI values match bulk responses. Six agricultural values match the PDF table layout, including state, district and monthly rows. The Chennai PPAC evidence replays against its pinned table. |
| Acquisition refresh | Dataset 85 and 86 downloads matched the Phase 9A inputs byte for byte. WPI bulk captured 126 pages plus the catalogue in 104.817 seconds. DES refresh captured both files in 3.096 seconds. |
| Offline ingestion | Pinned manifest 5.003 seconds, bulk WPI 0.811 seconds, including byte validation. The second run inserted zero captures and rows. A separate offline rebuild reproduced the SQLite bytes, SHA-256 `dad3ba4910ba412f872607bbb6bd39471cd563e69f5d9ea98ba93a398e801a2b`. |
| Integrity and storage | Both SQLite integrity checks returned `ok`. The complementary foreign-key check reported zero issues. Files occupy 285,876,224 bytes for CPI and 38,240,256 bytes for complementary data. CPI SHA-256 stayed `21d3c57753ad6f5fa68ee632d3a4f536f3efe4c6616fd09bcdcfebe3e3bdf6a`. |
| Preservation | The Phase 8A and 9A tracked artifacts match the starting commit. The original factual, investigation, rule governance and verification regression tests passed. Zero new LLM inference calls were made. |

Elapsed times are measurements from the local checkout. The WPI API rejected oversized page probes with HTTP 400 and specifies a limit of 200. The recorded successful capture used that limit. The records represent a sequential mutable-endpoint capture; matching totals, exact native keys and targeted values give checks on its consistency.

### Assignment references

All four were retrieved through the new typed interface, confirmed against the frozen API snapshot and verified against the November 12, 2026 as-issued release.

| Native scope and period | Index | YoY |
| --- | ---: | ---: |
| All India Combined General, Oct 2026 | 110.05 | 6.09% |
| All India Combined General, Sep 2026 | 109.49 | 5.54% |
| All India Combined Food and beverages, Oct 2026 | 112.78 | 8.51% |
| Tamil Nadu Combined General, Oct 2026 | 111.01 | 7.29% |

### Kerala panel reproduction

The generic series and coverage queries found **19 complete Nadan coconut oil panels**, **13 complete raw coconut without husk panels**, and **7 exact district/centre intersections**, each with all 47 months from Jan 2023 through Nov 2026. The audit discovers and reports the actual paths and qualifies raw coconut and Nadan oil as distinct native products. It checks compatibility separately for market versus statewide price, national index versus state price, and annual output versus monthly price. Appendix JSON includes examples for coconut, oil grades, tomato, brinjal, potato, branded dairy, rice, paddy, rubber, wheat and fuel.

## Independent review and Phase 9C

Give the reviewer this directory, the [economic catalogue](../../src/axiom/economic_catalogue.py), [statistical qualification](../../src/axiom/economic_qualification.py), [adapter and store code](../../src/axiom/), [fixture tests](../../tests/test_economic_phase9b.py), and the [independent source audit](../../scripts/phase9b/audit.py). The public branch has the application and reproducibility instructions. Exact replay needs local source files matching the manifests and the original CPI bundle, subject to their redistribution terms.

Phase 9C can use native descriptors and explicit captures to propose concepts, qualify relationships and attach evidence. See the [ontology integration points](ARCHITECTURE.md#phase-9c-integration-points).
