# Phase 9A — Comprehensive data feasibility and final demonstration scope

**Research cut-off:** 9 December 2026, IST
**Repository:** Axiom, current main checkout at analysis start
**Phase boundary:** analysis and research artifacts only. No application source, architecture, UI, database, or prior evidence was changed. No model experiment or application test was rerun.

## 1. Executive recommendation

**Recommend a Kerala-centred coconut-market and consumer-price demonstration, with tomato as a separate optional comparison.** The newly acquired Kerala DES Market Intelligence export (dataset 85) makes this more cohesive than the first-pass E50-only assessment: it contains monthly centre-level prices for both raw coconut without husk and coconut oil, with seven exact district/centre overlaps. Preserve each centre and item label; never average the markets into a statewide price without official weights.

The actual data foundation is:

- Dataset 85: 28,126 monthly rows across 190 item labels, 14 districts and 44 centres, Jan-2023–Nov-2026. Nadan coconut oil has 893 records across 19 centres (all 47 months); coconut without husk (WOH) has 611 records across 13 centres (all 47 months); seven named centres occur in both series.
- Dataset 86: the existing state-level monthly essential-price export, with a generic loose coconut-oil series and other items. Its coconut oil label is not a verified match to dataset 85's Nadan variety; its export has no market weights or quote sample definition.
- Kerala Combined CPI, national OEA WPI and the state DES price series share 22 monthly levels, Jan-2025–Oct-2026. October CPI/WPI are provisional. National WPI is contextual evidence, never Kerala wholesale data.
- Kerala's 2024–25 official agriculture report adds annual coconut output and a monthly farm-average wholesale coconut row. The output is nuts, not oil; the farm row is a different grade/statistical series. It supplies context, not a measured price-transmission link.
- The Price Manual describes Market Intelligence collection across prices, arrivals, dispatches, stocks and reports, and specifies primary/secondary/terminal wholesale classes for relevant schedules. Dataset 85's CSV has only monthly Avg Price and an item-label unit; it contains no P/S/T code, daily records, market quantity, arrival or dispatch field. Therefore its exact transaction stage and monthly price aggregation/weights cannot be confirmed from the export.
- The official release calendar schedules “Stock and arrivals 2025 data” for **31-Dec-2026**, after the Dec-14 demo. No compatible arrival/volume observations were acquired.

Exploration is promising but strictly non-causal. For seven same-centre WOH/Nadan pairs, contemporaneous monthly percentage changes have median Pearson r=0.754 (46 changes per centre; range 0.523–0.873); the median is 0.802 in Feb-2023–Dec-2024 and 0.750 in Jan-2025–Nov-2026. The median falls to 0.378 when raw-coconut changes lead oil by one month and 0.153 at two months. This is a legitimate candidate for deterministic relationship discovery, not evidence of conversion, pass-through or causation.

For the 19 Nadan-oil centres compared separately with the single state E50 loose-oil series, all 19 contemporaneous correlations are positive (median r=0.934; range 0.834–0.972 across 21 changes each). These are not 19 independent replications: they share one state series, macro movements and seasonal structure, and E50/Nadan item equivalence is unresolved. Nadan versus the same-state CPI item has median r=0.753. Excluding provisional October barely changes the median estimates, but the samples remain short and selected. Tomato remains a cleaner comparison: E50 tomato vs Kerala Combined CPI tomato has r=0.964 on 21 changes, with no matching market-price or arrival series.

The decision matrix gives the coconut market ecosystem **4.325/5** versus **4.300/5** for Kerala fresh produce under the suggested weights. This 0.025 lead is not robust: a statistics-heavy or delivery/reuse-heavy weighting selects fresh produce. The broader semantic ecosystem is the better research choice; the already-ingested Kerala tomato/brinjal/potato route is the safer Dec-14 delivery fallback if dataset 85 cannot be integrated quickly and faithfully.

**Do not present a farm-to-consumer chain as measured.** Show (a) same-centre co-movement between two distinct coconut price labels, (b) a qualified market-centre to state-price/CPI comparison, (c) annual production as context, and (d) missing price-class, quantity, processing, arrivals and transport evidence. Keep national WPI separate. Tomato can be a small stand-alone CPI comparator, not another node in the coconut graph.

The proposed demo still matches the reviewer’s requested end-to-end scope: source-backed candidate ontology proposals, deterministic compatibility/discovery calculations, agent orchestration, a typed graph realised from actual records, a factual query, an investigative query, deterministic verification, and a final LLM semantic critique whose stored output cannot alter facts or graph state. No model experiments were rerun.

**Approval is needed before implementation** for: Kerala as the demo centre; dataset 85 coconut prices as the lead discovery input with stage/weight caveats; tomato as an optional separate comparator; national WPI as contextual All-India evidence; and the fallback trigger if a faithful dataset-85 integration crowds out core semantic/orchestration work.

## 2. Existing implementation assessment

### What exists and should be preserved

The current Phase 8A handover describes an operational research prototype, not a general economics assistant. Natural-language factual answering is CPI-only. Four datasets are already represented in typed source adapters: MoSPI CPI, OEA/DPIIT WPI, PPAC metro petrol/diesel, and Kerala DES monthly commodity prices. CPI remains the value authority.

The frozen CPI SQLite database has 1,513,688 Current rows plus 432 national Back headline rows (1,514,120 total), base 2024, 668 categories and 37 geographies. Its integrity check returned “ok”; its SHA-256 was 21d3c57753ad6f5fa68ee632d3a4f536f3efe4c6616fd09bcdcfebe3e3bdf6a. State Combined item series in the current base are available Jan-2025–Oct-2026; there is no state item Back history. The target item rows have 22 consecutive months except Kerala kerosene, whose current item series has zero records. October 2026 CPI is provisional; January–September 2026 are final in the frozen metadata.

The semantic ontology and graph already distinguish official category hierarchy, native series, contextual evidence, observed comparisons and mechanism hypotheses. Scope qualification can reject geography, population, product/grade, stage and unit mismatches. Deterministic calculations and verification bind claims to evidence. The investigation agent may choose among typed actions offered by orchestration; it does not own scope, sources, calculations or causal authority.

### Gaps relevant to the December demonstration

- Seeded cross-dataset mappings are curated configuration. There is no general LLM-led ontology construction or economic relationship discovery across arbitrary variables.
- Existing symbolic discovery in src/discovery searches a bounded CPI rule/formula grammar; it does not calculate arbitrary cross-source correlations or discover economic networks.
- Existing semantic_evidence observations are verified comparisons of already qualified movements. They do not establish causation or infer farm-to-consumer pass-through.
- semantic_review records human review of mapping proposals. It is not an LLM final semantic review.
- Current investigation tools and objective verification are centered on CPI investigations; a new data domain needs explicit typed actions, coverage obligations and source-vintage handling.
- There is no production/arrivals/freight/weather dataset adapter. PPAC and DES data are context, not official CPI inputs.
- The Phase 8A fresh matched Qwen benchmark was 20/39 correct; Llama was 14/39. Qwen saved-proposal replay was 39/39, targeted regression 17/17, and fresh targeted scope confirmation 3/4. Replay is not fresh inference, and none proves independent full factual acceptance. Do not rerun these model experiments for Phase 9A.

The previous Phase 8A release and evidence are linked in [the master technical handover](../../artifacts/phase8a/MASTER_TECHNICAL_HANDOVER.md), [evaluation summary](../../artifacts/phase8a/EVALUATION_SUMMARY.md), and [evidence index](../../artifacts/phase8a/EVIDENCE_INDEX.md). The December 9 design notes are in [the one-page review](../../docs/design_review_one_page.md) and [demo review](../../docs/design_review_demo.md). Earlier data-access work is in [Phase 6A integration readiness](../phase6a/05_integration_readiness.md) and [executive handover](../phase6a/06_executive_handover.md).

The repository's Phase 5 assignment audit says no separate assignment brief was present locally. The original assignment PDF and latest review-presentation deck were not located in this checkout. The rubric and submission requirements below use the user-provided criteria and the existing [assignment audit](../../docs/phase5/03_assignment_requirement_audit.md), not a newly inspected original deck.

## 3. Official dataset inventory

The machine-readable register at [dataset_inventory.csv](dataset_inventory.csv) records the exact source URL, dataset/series identifier, geography, frequency, observed dates/counts, unit, missingness, vintage, extraction method, integration effort and whether actual records were inspected.

| Source | Exact source and identifier | Actual observed coverage and statistical meaning | Extraction, revision and integration assessment |
|---|---|---|---|
| MoSPI CPI | [eSankhyiki CPI schema](https://esankhyiki.mospi.gov.in/layout/swagger_user_cpi.yaml); CPI item codes listed in the source register | Monthly item index, 2024=100, Rural/Urban/Combined, national/state scope. Selected state Combined item series: 22 observations, Jan-2025–Oct-2026. Tomato, brinjal, potato, onion, rice, milk, coconut oil, electricity, LPG/gas, petrol/diesel and transport scopes were inspected. Kerala kerosene item is absent. | Existing frozen, versioned API capture/SQLite and adapter; queryable offline. October 2026 is provisional; release generally occurs on the 12th or next working day. Item code and population must be retained. [MoSPI CPI release page](https://www.mospi.gov.in/statistics/Consumer-Price-Index-Data) · [release schedule FAQ](https://mospi.gov.in/faq) |
| OEA/DPIIT WPI | [eSankhyiki WPI records API](https://api.mospi.gov.in/api/wpi/getWpiRecords); eight item codes in the register | National monthly item index, base 2022–23. Actual records inspected for potato, tomato, onion, brinjal, milk, rice other than basmati, coconut oil and crude petroleum; 22 each, Jan-2025–Oct-2026. | Public unauthenticated JSON GET. Response does not include release vintage; OEA release says October is provisional and revisions are finalized after about ten weeks. Existing adapter needs item-map extension for selected items. [OEA October 2026 release](https://eaindustry.nic.in/) · [OEA WPI data page](https://eaindustry.nic.in/download_data_2223.asp) |
| Kerala DES E50 prices | [Dataset 86 page](https://ecostat.kerala.gov.in/dataset/86); [direct CSV](https://ecostat.kerala.gov.in/dataset-download/86) | Actual CSV: 2,215 monthly item rows, 72 labels, May-2024–Nov-2026. State-level aggregated average prices. Focus tomato, brinjal, potato, onions big/small, loose and branded coconut oil, milk and rice varieties mostly have 31/31 months. KLF coconut oil has 19; selected Mysore rice has 26. No market weights/sample definition in the export. | Direct GET, no authentication, 166,416 bytes; SHA-256 recorded in source register. CSV unit column says Rs. while the item label carries denominators (Kg/Ltr/dozen); retain the label and do not assume its aggregation is a household CPI. Export has no revision history; page displayed October approved and November current. Existing DES parser can be reused. [DES price methods page](https://ecostat.kerala.gov.in/page/Prices) |
| Kerala DES Market Intelligence dataset 85 | [Dataset 85 page](https://ecostat.kerala.gov.in/dataset/85); [direct CSV](https://ecostat.kerala.gov.in/dataset-download/85) | Actual CSV: 28,126 MONTHLY rows, 190 item labels, Jan-2023–Nov-2026, 14 districts and 44 centres. Site description says daily district/centre Market Intelligence prices aggregated monthly. Nadan coconut oil: 893 rows, 19 centres/11 districts, 47/47 months each. Raw coconut WOH: 611 rows, 13 centres/8 districts, 47/47 months each. Seven exact district/centre overlaps. | Public unauthenticated CSV GET, 2,287,465 bytes, SHA-256 32e6b013ae435ad974be9f603603c24845d4863f5d4ebdcbfc464380e880ed6e. Captured 09-Dec-2026; page version 207fd484b7c2ceeff7800b8c8a11b3b6. `Avg Price Unit` is only “Rs.”; denominator is in labels such as `(Quintal)`. Export omits price class P/S/T, daily values, quantities, arrivals, weights and revision history. Actual item/centre rows inspected. New market-grain adapter/identity mapping required; existing state E50 output is not this dataset. [2025 Price Manual](https://ecostat.kerala.gov.in/publication-detail/price-manual-2025) gives scheme context and collection schedules, not row-level metadata for dataset 85. |
| Kerala Agricultural Statistics 2024–25 | [Publication page](https://ecostat.kerala.gov.in/publication-detail/agricultural-statistics-2024-25); [official PDF](https://ecostat.kerala.gov.in/storage/publications/1949.pdf) | Actual 332-page report inspected. Table C and Table 3 provide annual state/district area, production and yield; Table 15 provides state farm average wholesale prices by month Jul-2024–Jun-2025. Coconut medium ripe without husk and paddy local high-yielding each have 12/12 values. Brinjal local has 2/12; Vazhuthana local has 10/12 and is not formally mapped to brinjal. | Direct unauthenticated PDF GET, 44.38 MB, SHA-256 in register; pages were visually checked and selected Table 15 values extracted. Publication page says 19-Oct-2026 while document metadata/timestamps differ; no revision history. New PDF/table extraction required. Units remain Rs/quintal for farm prices; coconut crop output is nuts, not coconut oil. |
| Kerala DES Price Manual 2025 | [Publication page](https://ecostat.kerala.gov.in/publication-detail/price-manual-2025); [official PDF](https://ecostat.kerala.gov.in/storage/publications/1920.pdf) | Actual manual text inspected. Defines wholesale, retail, farm-gate and modal prices; describes Market Intelligence collection of wholesale/retail prices, arrivals, dispatches and stocks; includes centre/item schedules for coconut oil Nadan and coconut without husk. It describes P/S/T quote classes for relevant weekly wholesale schedules. | Documentation only; it is not an observation dataset and does not show that dataset 85 monthly records retain the same schedule, class or weights. Manual notes changing centre/item lists and distinct centre counts across collection programs (39 daily wholesale, 45/46 weekly-price, 41 arrivals in separate passages). Dataset 85 has 44 centre labels; do not force these universes to match. |
| Kerala DES 2026–27 Advance Release Calendar: stock and arrivals | [Official release calendar PDF](https://ecostat.kerala.gov.in/storage/documents/117.pdf) | No records acquired. The calendar schedules “Stock and arrivals 2025 data” for 31-Dec-2026, after the Dec-14 demonstration. Manual Table 4.5 shows centre/item scope varies and arrivals may be estimated when complete records are not available. | Actual official release-calendar document inspected; target data is not yet available at the analysis cut-off. No arrival, dispatch, stock, route or quantity rows inspected; excluded from the demo core. |
| PPAC metro pump prices | [RSP landing page](https://ppac.gov.in/retail-selling-price-rsp-of-petrol-diesel-and-domestic-lpg/rsp-of-petrol-and-diesel-in-metro-cities-since-16-6-2017); dated [09-Dec-2026 PDF](https://ppac.gov.in/uploads/page-images/1796795288_PP_9_a_DailyPriceMSHSD_Metro_09.12.2026.pdf) | Actual daily dated table from 16-Jun-2017 through 09-Dec-2026: 3,464 dated rows with four metro cities and petrol/diesel; 113 complete calendar months Jul-2017–Nov-2026. 22 complete months overlap the target CPI window. Values are city RSP in Rs/L; Chennai is one city, not Tamil Nadu state. | Public dated PDF, no authentication, parsed deterministically with pdftotext; source hash and row/date checks recorded. No revision history. Existing PPAC adapter is reusable. Monthly mean is unweighted across dates, not sales-weighted. |
| OEA Railway Freight Service PPI | [Official OEA download page](https://eaindustry.nic.in/download_data_2223.asp); direct [quarterly workbook](https://eaindustry.nic.in/indx_download_2223/SPPIs_quarterly_index_202609.xlsx); [25-Nov-2026 PIB release](https://www.pib.gov.in/PressReleseDetailm.aspx?PRID=2341076&lang=1&reg=3) | Actual XLSX row inspected: 14 quarters from Q1 FY2023–24 through Q2 FY2026–27, base 2022–23. OEA method uses train-load freight rates per tonne for 13 listed items and average leads; busy-season charges are included. Seven full quarters (Jan-2025–Sep-2026) overlap months for which CPI Combined data exist. | Direct unauthenticated XLSX GET, 31,255 bytes, SHA-256 b97825404a7fbe9bdb2d09976c57dc2ea4ea6e924d244252d53d176f70d43200. Python standard-library ZIP/XML extraction is reproducible in [analyze_sppi.py](analyze_sppi.py). PIB identifies Q2 FY2026–27 as provisional; workbook header labels the same column “Q2(F)” and its note marks provisional, so source status conflicts. Existing file is a current vintage, not a complete as-issued revision archive. National rail freight is not Kerala road freight or a commodity-specific shipping cost. |
| Tamil Nadu Uzhavar Santhai prices | [Tamil Nadu Agrimark](https://agrimark.tn.gov.in/); sampled frontend route is documented in source register | Actual JSON inspected for 4 crops on 15-Sep and 15-Oct-2026: tomato 120/120 market entries (103 names common); big onion 171/174 (171 common); small onion 172/176 (172 common); brinjal 106/116 (98 common). Additional historical tomato probes varied from empty to 100–178 entries on individual dates. These are daily market prices, not monthly means. | Unauthenticated GET to an observed but undocumented endpoint; date-specific calls reproduce, but no continuous historical series is established. Page gives Rs/kg and crop min/max. Field meanings for qty/modal are not documented and were not inferred. New market/geography adapter and history completeness audit required. |
| DCA all-India retail prices | [Daily Average Retail Prices page](https://fcainfoweb.nic.in/Reports/DB/DBprices.aspx) | Actual current HTML table: 42 commodity rows × six reference dates (09-Dec-2026, 02-Dec-2026, 09-Nov-2026, 09-Jun-2026, 09-Dec-2025, 09-Dec-2024), 246 of 252 cells populated. All-India averages only; one snapshot, not a monthly panel. | Public HTML GET, no login; 21,383 bytes; took 27.8 seconds. The historical query flow is stateful; no versioned export established. Good for a one-date factual check, unusable for relation discovery. The displayed set had six missing price cells. |
| AGMARKNET mandi prices/arrivals | [OGD catalogue](https://data.gov.in/catalog/current-daily-price-various-commodities-various-markets-mandi); resource ID 9ef84268-d588-465a-a308-a864a43d0070 | Official catalogue describes daily commodity/variety/market records. No actual records retrieved, so start/end, gaps, units, and arrivals coverage remain unknown. | Attempted OGD API call returned HTTP 400 “missing Authorization.” Public catalogue is not proof that the data endpoint works unauthenticated. Do not scrape around it. High integration risk until a documented export/API response and series audit succeed. |
| Tamil Nadu DES crop report | [Season and Crop Report landing page](https://des.tn.gov.in/index.php/en/node/18) | Landing page marks 2024–25 complete and lists district production/yield/rainfall and price trends, but actual report file/rows were not retrieved; linked access led to Google Drive sign-in in the prior access phase. | Documentation only in this phase. Exact schemas, source time series, revisions and row counts are unverified. |
| Tamil Nadu state WPI | [DES publication list](https://csaf.des.tn.gov.in/index.php/en/node/346); [June-2025 bulletin](https://www.csaf.des.tn.gov.in/sites/default/files/2025-08/WPI%20Report%20Jun2025.pdf) | One June-2025 report was inspected through the web reader. It reports group indices and six-month change tables, labels recent months provisional, and discusses vegetable price movements. Tamil Nadu WPI methodology reports 83 centres. No full item-centre monthly panel was acquired; June-2025 is the latest archived report found. | Direct shell download failed TLS hostname validation, so no local PDF sample/hash is claimed. Do not treat the report as an API or complete commodity series. Older base 2011–12 differs from national WPI 2022–23. [June 2025 report text](https://www.csaf.des.tn.gov.in/sites/default/files/2025-08/WPI%20Report%20Jun2025.pdf) |
| IMD rainfall | [IMD Data Supply Portal](https://dsp.imdpune.gov.in/); [Kerala supply information](https://mausam.imd.gov.in/thiruvananthapuram/Datasupply.php) | Official historical weather access is station/request based; no station/month records retrieved. Geography and time coverage cannot be reported. | Availability/tariff enquiry is required for some historical records. A state-level rainfall claim needs station selection and defensible aggregation. Not a Dec-14 core dependency. |
| Passenger fares and road freight | CPI Combined Passenger transport services (07.3), Goods transport services (07.4), and Transport (07) are present for Jan-2025–Oct-2026, 22 months per populated target series. | These are household consumer indices, not observed bus/rail fares or road-freight invoices. The OEA rail SPPI above covers rail freight only and nationally. No matching Kerala/Tamil Nadu monthly freight quote, route, mode or tonnage series was retrieved. | Existing [MoSPI services PPI methods](https://www.mospi.gov.in/uploads/announcements/announcements_1777286440613_75065afb-ded9-4c80-ba5d-bdd2fc61f355_Services_sector_approach_paper_final_merged.pdf) explain that railway freight is a quarterly service-price series. No monthly/route-level transport-cost link to the chosen commodities is established. |
| Household electricity tariffs | [Kerala 2024 tariff Gazette](https://www.kinesco.org/uploads/newsevents/docs/KSERC_Tariff_Order___05_12_2024___Gazette.pdf); [Tamil Nadu 2026 TNPDCL order](https://www.tnpdcl.org/static/tnpdcl/assets/files/tariff/2026/TO122026.pdf) | Orders inspected, not tariff time series. Kerala order schedule is effective 05-Dec-2024–31-Mar-2027. TN order is effective 01-Jul-2026 and states domestic customer-facing tariffs remain unchanged after subsidy/deferment. Both are slab/category schedules, not monthly household prices. | Preserve rate slab, effective date, fixed charge, subsidy and consumer category. A tariff schedule cannot be treated as the CPI electricity observation or a representative household bill. No monthly tariff history integrated. |

## 4. Kerala versus Tamil Nadu

| Criterion | Kerala | Tamil Nadu | Decision |
|---|---|---|---|
| Existing CPI | Frozen state Combined CPI items for Jan-2025–Oct-2026; 22 monthly records per populated target series. | Same CPI availability and period. | Tie; keep Combined explicitly, do not mix Rural/Urban or assume all populations. |
| State and market prices | Kerala E50 state-level price CSV has 2,215 rows, May-2024–Nov-2026. New DES Market Intelligence #85 has 28,126 monthly centre/item rows Jan-2023–Nov-2026, 14 districts/44 centres; coconut Nadan and raw WOH focus series are complete 47-month panels. | Uzhavar Santhai crop/market prices are retrievable for queried dates, but no continuous history was established; TN state WPI is a short bulletin, not a market-level price panel. | Kerala now has the stronger reproducible, multi-market historical sample; exact transaction stage and statistical weighting remain unknown in #85. |
| Wholesale prices | Kerala Table 15 farm average wholesale prices, monthly 2024–25 by item; only six months overlap state item CPI. | Tamil Nadu state WPI June 2025 bulletin inspected; 83-centre methodology, but no full item panel or newer monthly bulletin captured. | Kerala coconut/paddy offers annual report context; it is not comparable to retail oil/rice without transformation. TN’s archive limits current overlap. |
| Production and arrivals | Kerala annual crop data is available. The Price Manual documents coconut-related stock/arrival schedules, but no compatible current observations were acquired; official calendar schedules “Stock and arrivals 2025 data” for 31-Dec-2026. | TN DES crop-report link did not yield actual rows; no matched market arrivals series retrieved. | Kerala has better documentary and price coverage, but neither state has acquired monthly production/arrivals rows for the Dec-14 demo. |
| Fuel / transport | CPI categories available. National railway freight SPPI has 14 quarterly rows and seven quarter overlaps with Combined CPI after an explicit quarter-mean rule, but is not Kerala freight exposure. PPAC has no Kerala metro. | Chennai PPAC daily RSP since 2017 aligns to 22 TN CPI months; a national Railway Freight SPPI offers seven common quarters with TN CPI goods-transport category, but rail freight is not a state fare or road freight measure. | TN is a strong bounded fuel demonstration, but is weaker for the reviewer's preference for a single coherent state-wide ecosystem. The rail index provides national context, not geographic validation. |
| Electricity | CPI electricity item available; KSERC tariff order is a discrete slab schedule to Mar-2027, not monthly prices. | CPI electricity item available; a Dec-2026 TNPDCL tariff order is discrete and subsidized, not monthly effective household prices. | Neither is a continuous monthly cost measure without household bill/exposure assumptions. |
| Weather | IMD historical station records are request/access dependent; no sample obtained. | Same central access constraints; no aligned sample obtained. | Unavailable for the time-bounded demo. |
| Reproducibility | Downloadable state DES CSV, MoSPI APIs and dated PPAC PDF were all actually inspected. Kerala crop report was downloaded and table-inspected. | Agrimark endpoint works for date snapshots, but is undocumented; state WPI shell download failed TLS hostname check; crop report file not retrieved. | Kerala has the strongest verified monthly source bundle. |

Kerala is preferred because the official #85 export supplies complete repeated centre-level coconut price panels that were actually downloaded and checked. This is evidence of source coverage, not proof of a particular supply chain. The Tamil Nadu state-WPI report confirms local coverage but did not yield the same item-level monthly history. Do not import Tamil Nadu series into a Kerala graph based on proximity.

## 5. Commodity and economic-domain comparison

| Candidate | Actual complementary evidence | Common window | Statistical assessment | Scope decision |
|---|---|---|---|---|
| **Coconut / coconut oil** | DES MI #85 Nadan oil 19 centres and raw WOH 13 centres, both complete Jan-2023–Nov-2026; seven same-centre pairs. DES E50 loose-oil state price, CPI coconut-oil item, national WPI coconut oil; annual coconut output and farm-price context. | MI raw/oil: 47 levels per focus centre; 46 changes. MI/E50/CPI/WPI: 22 levels Jan-2025–Oct-2026, up to 21 changes. Farm Table 15 overlaps MI raw WOH for 12 months Jul-2024–Jun-2025 but differs in item/grade/aggregation. | Best relationship-discovery opportunity: same-centre distinct product price changes, market-to-state-price comparisons and CPI context. Price class, centre weights, transaction volumes, processing yield and exact label mapping are missing. | Lead economic family. Show centre-level price associations as exploratory; no state average, margin or pass-through. |
| Tomato | Kerala E50 state price 31 months; Kerala CPI 22; national WPI item 22. Agriculture report lists area but no tomato output/yield value in the inspected table. | DES/CPI/WPI Jan-2025–Oct-2026 (22); 21 changes. | Strongest tested state price/CPI co-movement, but no aligned monthly market arrivals/farm series. | Optional stand-alone comparator, outside coconut graph. |
| Brinjal | E50 monthly state price 31; CPI 22; national WPI 22; annual crop estimate. Farm price labels are “Brinjal Local” (2/12) and “Vazhuthana Local” (10/12), no verified alias. | Price/CPI/WPI 22; exact farm Brinjal only Mar and Jun-2025. | Clean monthly price comparison, but farm label identity and supply data are weak. | Best fallback/counterexample if preserving Phase 8A continuity. |
| Potato | E50 state price 31; CPI and national WPI 22; 2024–25 output 410 ha/5,350 tonnes concentrated in Idukki. | Price/CPI/WPI 22. | State price series is available, but crop output should not be generalised statewide. | Include only in fresh-produce fallback. |
| Onion | E50 big/small onion 31 each; CPI and national WPI generic onion 22. | 22 months. | Varieties diverge; no CPI/WPI weights bridge. | Do not aggregate varieties into generic onion. |
| Paddy / rice | Annual paddy output; paddy farm average price 12 months; E50 rice varieties 31; CPI/WPI generic categories 22. | All monthly prices/CPI/WPI 22; farm/CPI Jan–Jun-2025 (6). | Paddy is not milled rice; milling conversion, variety and margins missing. | Reject as lead. |
| Milk / dairy | E50 Milma retail-like price series 31; Kerala CPI milk 22; national WPI milk 22; no procurement/output series inspected. | 22 months. | Branded/processor price is not the broad CPI/WPI definition. | Defer. |
| Petrol/diesel and transport | PPAC city RSP since 2017; Chennai vs TN Combined CPI 22; national crude WPI 22; rail freight SPPI 14 quarterly values. | Chennai daily-to-monthly vs TN CPI: 22 months. | Near-perfect fuel correlations may reuse CPI price quotations. Chennai is not TN statewide; crude and rail are contextual only. | Strong bounded alternative if maximum implementation reuse is required. |
| Electricity / household fuel | CPI items 22 months; state tariff orders are discrete schedules; kerosene CPI Kerala item is absent. | CPI indices 22; no physical monthly tariff series. | Slab, category and subsidy distinctions prevent a bill/energy-cost series without household data. | Exclude from core. |
| Fruits / edible oils other than coconut | DCA provides six national date anchors, not a state-monthly panel. | No compatible state series. | Insufficient temporal support. | Exclude. |

The recommended scope is **one connected coconut product family plus one optional tomato comparison**, not a basket. A single raw-coconut-to-oil association at the same centre can exercise semantic proposal, exact geography/period qualification, contemporaneous/lagged discovery, uncertainty typing and final review. Tomato is a mature CPI comparison that can demonstrate the general platform separately if time allows; it is not part of the coconut causal story.

The 2024–25 Kerala report records coconut area **754,162.11 ha**, production **5,149.25 million nuts**, and yield **6,828 nuts/ha**. Those are annual crop statistics, not monthly local supply and not oil output. It reports brinjal area **1,395.098 ha**, production **59,013.909 tonnes**, and yield **42,301 kg/ha**; potato is **410 ha / 5,350 tonnes**, concentrated in Idukki. Tomato area is **407.621 ha**, with no output/yield value in the inspected table. None can explain a particular monthly movement.

## 6. Temporal coverage and statistical compatibility

### Coverage and exact intersections

| Series/join | Native coverage and overlap | Count | Compatibility and required qualification |
|---|---|---:|---|
| Kerala DES MI #85, all labels | Jan-2023–Nov-2026; 14 districts, 44 centre labels, 190 items | 28,126 monthly rows; all observed intervals are MONTHLY | Page says daily centre prices aggregated monthly. `Avg Price Unit=Rs.`; denominator is only in item label. Export has no sample weights, daily quotes, transaction size or missing-vintage history. |
| MI #85 Coconut Oil (Nadan) (Quintal) | Jan-2023–Nov-2026 | 893 rows; 19 centres in 11 districts; 47/47 months for every centre | Centre-level market price; manual lists Nadan oil in market schedules, but monthly export has no explicit P/S/T transaction class. |
| MI #85 Coconut Without Husk (W O H) (Quintal) | Jan-2023–Nov-2026 | 611 rows; 13 centres in 8 districts; 47/47 months each | Separate raw-coconut item; no grade or quote-stage field. |
| Same-centre MI Nadan oil + raw WOH | Jan-2023–Nov-2026 | 7 exact district/centre pairs, each 47 common monthly levels / 46 changes | Direct geography/date match for distinct products. It is not a price margin, processing ratio or causal upstream/downstream pair. |
| MI Nadan oil at any focus centre + E50 state loose-oil price + Kerala Combined CPI coconut-oil item + All-India WPI coconut oil | Jan-2025–Oct-2026 | 22 common monthly levels; up to 21 paired monthly changes; 20 changes if provisional October is removed | Same calendar only. Market centre vs state aggregate vs Combined CPI index vs All-India WPI index are distinct statistical objects. Nadan vs generic loose oil is an unverified product mapping. Do not compare levels without explicit unit conversion and conceptual match. |
| Farm-average wholesale Coconut Medium Ripe Without Husk (Table 15) + MI WOH | Jul-2024–Jun-2025 | 12 same-month labels | Contextual calendar overlap only. Table 15 is a state farm average, exact grade specified, Rs/quintal; MI is named-centre monthly average with unspecified grade/class. Do not pool or calculate margin. |
| Annual Kerala coconut production + MI/CPI/oil price series | 2024–25 annual crop year vs monthly rows | One crop-year context; no monthly production measure | Nuts are not oil; annual output cannot identify timing, market supply or a monthly price response. |
| Kerala E50 Tomato/Brinjal/Potato, CPI, WPI | Jan-2025–Oct-2026 | 22 monthly levels, up to 21 changes per populated item | State DES price and CPI item are different collections; WPI is national and base 2022–23. October CPI/WPI provisional. |
| Farm paddy + state rice price/CPI/WPI | Jan-2025–Jun-2025 | 6 common months | Paddy/rice transformation and variety mismatch. |
| Farm Brinjal Local + DES/CPI Brinjal | Mar and Jun-2025 | 2 common months | Insufficient for trends; no Vazhuthana alias assumed. |
| TN Chennai PPAC + TN Combined CPI | Jan-2025–Oct-2026 | 22 complete calendar months | City/state comparison and potentially overlapping quote inputs. |
| TN Agrimark snapshots | 15-Sep and 15-Oct-2026 | Two dates per crop; 98–172 common market names | Two snapshots do not constitute a monthly series. |
| DCA all-India prices | 09-Dec-2024, 09-Dec-2025, 09-Jun-2026, 09-Nov-2026, 02-Dec-2026, 09-Dec-2026 | Six anchors; 246/252 cells | Snapshot only. |
| OEA Railway Freight SPPI | Q1 FY2023–24–Q2 FY2026–27 | 14 quarters; 7 quarters include 3 full CPI months (Jan-2025–Sep-2026) | National train-load rail-freight basket, not Kerala route or road freight. Six changes are insufficient for a stable lag model. |
| Kerala MI stock/arrivals 2025 | Official calendar says due 31-Dec-2026 | 0 records acquired by 09-Dec | After deadline; not a demo input. Manual’s centre/item schedules vary and do not substitute for observations. |

### Identity, population, and aggregation rules

- Keep CPI Combined as its own population. Do not average Rural/Urban CPI or infer either from Combined.
- Keep district and centre identity on every #85 series. Seven exact overlaps are centre-level joins; no statewide unweighted or population-weighted average is justified.
- Describe #85 as a monthly average-price export for a market-intelligence series. The Price Manual explains several distinct collection schemes and wholesale classes; because #85 omits the class, do not label each row farmgate/primary/secondary/terminal/retail or calculate margins.
- Keep state E50 separate from market-centre #85. The E50 export has no market weights or sample design. Do not replicate its state average as a market-level series.
- Treat Nadan oil, raw WOH, state loose oil, CPI coconut-oil category, national WPI coconut oil, coconut farm price and annual coconut nuts as distinct entities until a human approves source-backed mappings.
- Keep native units and bases. #85 says unit “Rs.” and puts `(Quintal)` or `(1000 Nos)` in the item label; do not assume denominator silently. CPI is 2024=100; WPI is 2022–23. Only compare percentage changes after retaining the raw unit metadata.
- PPAC monthly means use complete calendar days only; they are not sales-weighted. Do not average market prices to replace DES's own aggregation.
- October 2026 CPI/WPI are provisional. E50/#85 lack an as-issued revision archive; latest captured #85 records were created/updated 03-Dec-2026. Treat numbers as the retrieved export vintage.
- OEA quarter audit uses the arithmetic mean of the three monthly CPI indices per quarter only for explicit calendar coverage; that does not make household transport CPI a rail freight measure.

Machine-readable evidence: [dataset inventory](dataset_inventory.csv), [focus item coverage](derived/kerala_market_intelligence_coverage.csv), [pairwise time compatibility](derived/compatibility_matrix.csv), [general source-series coverage](derived/series_coverage.csv), and [market screen output](derived/kerala_market_intelligence_screen.json).

## 7. Preliminary relationship-discovery findings

### Deterministic screen performed

The original deterministic script read **81 series** from the frozen CPI database and captured public-source records, then produced **345 pair/lag/window screens**. A separate analysis script for the newly acquired dataset 85 adds same-centre raw-coconut/oil comparisons, per-centre comparisons against state E50 and CPI, two split windows, provisional-October exclusion, and zero/one/two-month lead screens. It used monthly percent changes rather than raw index/price levels to reduce a common-trend artifact. The full joint window is 22 levels / up to 21 changes, less than two complete annual cycles. It checked contemporaneous and 1–2 month offsets, selected cross-domain pairs, early and late windows, and omission of provisional October CPI. It also marked 21 retrospective median/MAD movement flags.

This is a bounded exploration, not a confirmatory study. It has no seasonal adjustment, stationarity model, multiple-testing correction, pre-registered hypothesis, out-of-sample holdout or causal design. The variables were selected after inspecting data; p-values would mislead here and are not reported. Do not turn any result into a causal statement.

### Stronger and weaker patterns

| Screen | Result | Interpretation and qualification |
|---|---|---|
| Kerala DES Tomato monthly price change vs Kerala CPI Tomato monthly index change | r=0.964, ρ=0.951, n=21; excluding provisional October r=0.964, n=20; early 2025 nine changes r=0.942; late Jan–Sep 2026 nine changes r=0.958 | Directional co-movement is stable across these tiny windows. State retail price and CPI index are different collections and constructions; this is not independent replication, inflation contribution or causation. |
| Kerala DES Brinjal vs Kerala CPI Brinjal | r=0.916, ρ=0.873, n=21; early r=0.854; late r=0.882; excluding October r=0.918 | A second consistent price/CPI comparator. Still only nine changes per split and no matching farm/arrival series. |
| Kerala DES loose Coconut Oil Rs/kg vs Kerala CPI Coconut-oil item | r=0.880, ρ=0.894, n=21; early r=0.835; late r=0.837; excluding October r=0.881 | Similar co-movement across splits, but the CPI item’s quote/brand/grade mapping is not documented in the DES file. Descriptive comparison only. |
| Kerala DES branded Kera Coconut Oil Rs/L vs CPI coconut oil | full r=0.909; early r=0.915; late r=0.281, n=9 | A clear instability finding. Do not use a branded series as if it were the CPI item or as a stable general relationship. |
| National WPI coconut oil vs All-India CPI coconut oil | r=0.859, ρ=0.835, n=21; early r=0.820; late r=0.809 | National wholesale and national consumer measures co-move in this short window. It is not state wholesale evidence and does not establish transmission. |
| National WPI coconut oil vs Kerala CPI coconut-oil item | r=0.863, ρ=0.838, n=21; early r=0.824; late r=0.815 | Contextual national/state alignment, not a Kerala wholesale-price series. |
| Kerala DES red Matta rice vs generic Kerala CPI Rice | r=0.692, ρ=0.774, n=21; early r=0.357; late r=0.818 | Split-window variation and variety mismatch warn against a broad rice relationship claim. |
| National WPI “Rice other than basmati” vs All-India CPI Rice | r=0.659, ρ=0.733, n=21; early r=0.251; late r=0.877 | Large split-window instability; no item variety equivalence. |
| Chennai PPAC petrol/diesel vs Tamil Nadu CPI petrol/diesel items | r=0.9990 for petrol; r=0.9996 for diesel, n=21 | City vs state scope mismatch. Near-perfect movement may be because comparable daily RSP quotations enter the consumer CPI price collection. Do not call this independent confirmation or a transport-cost effect. |
| National WPI crude vs Chennai petrol changes | contemporaneous r=−0.420; 1-month lead r≈−0.005; 2-month lead r=0.663, n=19 | Lag association changes sharply with offset. Selected lag, small sample, taxes, exchange rate, refining, policy and price-setting confound interpretation. No pass-through claim. |

### New Kerala Market Intelligence screen

| Relationship | Observed result | What the result can and cannot mean |
|---|---|---|
| MI #85 raw Coconut WOH vs Nadan oil, same 7 district/centre pairs | 46 monthly changes per pair, Feb-2023–Nov-2026; all 7 Pearson r positive; median 0.754 (range 0.523–0.873). Early median r=0.802 (23 changes); recent Jan-2025–Nov-2026 median r=0.750 (23 changes). | Repeatable contemporaneous co-movement across the sampled centres is a legitimate relationship candidate. The products differ; price class, grade, extraction yield, quantities and movements are not observed. No causal or processing-margin claim. |
| Same-centre raw WOH changes leading Nadan-oil changes | Median r=0.378 at one-month lead (45 changes/pair); 0.153 at two-month lead (44 changes/pair), vs 0.754 contemporaneous. | The selected lead screen weakens; it does not support a delayed pass-through story. These are selected lags, not a validated distributed-lag model. |
| MI #85 Nadan oil vs E50 state loose-oil price, 19 centres separately | Each centre has 21 changes Feb-2025–Oct-2026; all correlations positive, median r=0.934, range 0.834–0.972. Median is 0.938 in the early nine changes and 0.892 in the later nine. Removing provisional October gives median 0.935 across 20 changes. One-month and two-month lead medians fall to 0.661 and 0.346. | The 19 outputs reuse one E50 state series and are not independent replications. Centre-specific changes vs one state series do not establish a market-to-retail path, because product/price class and market weights are unknown. |
| MI #85 Nadan oil vs Kerala CPI Combined coconut-oil item, 19 centres separately | Median r=0.753 (range 0.618–0.887) on 21 changes; early median 0.657; later median 0.691; excluding October median 0.754. | State CPI is a Combined index, not centre quote data; no exact Nadan variety match. Contextual descriptive alignment only. |
| E50 state loose-oil price vs Kerala CPI item | r=0.880, ρ=0.894 on 21 changes; 20-change October-excluded r=0.881. | Repeats the existing E50/CPI result, not independent validation of MI #85. |

No negative association emerged in the selected same-centre coconut pair. That is a finding, not a requirement to keep searching until a negative correlation appears. No multivariable or threshold model was fitted: seven matched markets and 47 months do not justify a wide model after accounting for month effects, trend and market differences. Seasonal adjustment is not attempted; two years of overlap is too short for stable seasonal controls. The descriptive screen is selected and confounded, with no p-values, multiple-testing correction or held-out period.

The 21 MAD movement flags include sizeable monthly price/index moves, such as Kerala loose coconut oil +20.7% in Jun-2025 and national crude WPI +45.3% in Mar-2026. These are retrospective flags against each series' own small-sample median/MAD, not validated anomaly thresholds, event attribution or evidence that a threshold triggered a price change. A local full flag list is excluded from the committed handoff along with the source-level inputs.

### Tamil Nadu spot-price screen

Across the two single-day Uzhavar Santhai snapshots, the median minimum posted price was unchanged for tomato, small onion and brinjal in common markets; it fell 5.17% for big onion. Individual markets moved in both directions and market coverage differed. Those facts demonstrate potential geographic graph detail and a way to ask “which markets moved?”, but do not create a monthly supply-price trend. The sample is at [tn_agrimark_two_date_spatial_screen.csv](derived/tn_agrimark_two_date_spatial_screen.csv).

## 8. Candidate economic relationship diagrams

Solid lines denote matching records/time windows or an exploratory price association, never a causal mechanism. Dotted lines denote contextual or unmeasured hypotheses. The #85 monthly average series does not reveal its individual daily quotations or transaction class.

~~~mermaid
flowchart LR
  A["Kerala coconut output<br/>2024-25 annual nuts"] -. "annual context only; not oil output" .-> B["DES MI #85: raw coconut WOH<br/>13 centres; 47 monthly averages<br/>Jan-2023–Nov-2026"]
  B -->|"7 exact centre matches; exploratory concurrent price changes"| C["DES MI #85: Coconut Oil Nadan<br/>19 centres; 47 monthly averages<br/>Jan-2023–Nov-2026"]
  C -->|"calendar overlap only; 19 centre series vs one state aggregate"| D["DES E50 #86: loose oil<br/>state price, May-2024–Nov-2026"]
  C -->|"22 common levels; centre-to-state index comparison"| E["Kerala CPI coconut oil<br/>Combined; 2024=100<br/>Jan-2025–Oct-2026"]
  F["All-India WPI coconut oil<br/>2022-23 base"] -. "national contextual series only" .-> E
  G["Missing: P/S/T class, daily quotes, market weights, quantities, arrivals, oil yield, route/freight"] -. "cannot test margin or causal path" .-> C
~~~

~~~mermaid
flowchart LR
  T["Kerala DES Tomato<br/>state monthly price series"] -->|"22 months; r=0.964 on monthly changes"| CT["Kerala CPI Tomato<br/>Combined, 2024=100"]
  WT["National WPI Tomato<br/>2022-23 base"] -. "different geography/stage; context" .-> CT
  G["No monthly production or arrivals series inspected"] -. "supply hypothesis remains unmeasured" .-> T
~~~

The graph should render states such as **direct source observation**, **qualified contextual comparison**, **potentially influences**, **incompatible**, and **missing evidence** as distinct edge types. A model-suggested edge must not appear as an observed relationship until its entity mapping, scope, units, dates and source obligations pass deterministic checks and the graph records provenance/review state.

~~~mermaid
flowchart LR
  RF["OEA Railway Freight SPPI<br/>All India, quarterly<br/>14 values; base 2022-23"] -. "transport context only; rail-specific and national" .-> T["CPI Goods transport services<br/>Combined household index<br/>7 full overlap quarters"]
  T -. "not a road-freight quote or commodity shipment route" .-> M["Kerala coconut oil and tomato<br/>no matched mode, route or tonne data"]
~~~

## 9. Weighted decision matrix and sensitivity

Ratings use 1–5, where 5 is best. The suggested baseline is 20% data access/reproducibility, 25% statistical grain/timeline, 20% interconnectedness, 15% ontology discovery, 10% reuse and 10% Dec-14 feasibility. Scores are comparative judgments supported by inspected records; they are not probabilities.

| Strategy | Access | Statistical fit | Interconnection | Discovery | Reuse | Dec-14 | Baseline |
|---|---:|---:|---:|---:|---:|---:|---:|
| **Kerala coconut market + consumer-price ecosystem (recommended)** | 5.0 | 4.0 | 4.5 | 4.5 | 4.0 | 3.5 | **4.325** |
| Kerala tomato/brinjal/potato | 4.5 | 4.5 | 3.5 | 4.5 | 4.5 | 4.5 | 4.300 |
| Kerala paddy/rice | 4.5 | 3.0 | 4.5 | 3.5 | 4.0 | 3.0 | 3.775 |
| Tamil Nadu fuel/transport: PPAC + CPI + crude WPI | 4.5 | 4.5 | 3.5 | 3.0 | 5.0 | 4.5 | 4.125 |
| Tamil Nadu Uzhavar Santhai crop markets | 3.5 | 2.5 | 4.0 | 4.0 | 3.5 | 2.5 | 3.325 |
| National CPI/WPI + DCA snapshot | 5.0 | 4.5 | 3.0 | 3.5 | 4.5 | 4.5 | 4.150 |

### Evidence behind the scores

- **Access:** #85 and #86 are both actual official DES CSVs retrieved without authentication; CPI/WPI records and Kerala agriculture rows were inspected. #85 has 28,126 records and a reproducible direct URL/hash, but no versioned revision history. TN Agrimark works for dated requests; AGMARKNET did not return rows without Authorization; IMD and TN crop-report data were not acquired.
- **Statistical fit:** #85 Nadan and WOH are complete 47-month centre panels with seven exact centre overlaps. Their market class/weights and the exact mapping to state E50/CPI remain unknown. Fresh produce offers 22 exact state-price/CPI/WPI calendar levels, but only state aggregates and no market arrivals. This is why the coconut package is 4.0 rather than 5.0.
- **Interconnectedness:** coconut brings annual output context, raw coconut market prices, coconut-oil market prices, state price, CPI and national WPI into one economically legible candidate graph. Intermediary volumes, processing, quotation class and freight are absent; no causal edge is established.
- **Ontology discovery:** same-centre raw/oil co-movement, per-centre comparisons, lag screens and a strong/unstable tomato comparator enable obvious and deeper candidate proposals plus rejection/qualification cases. The #85 price-class ambiguity is itself a substantive semantic test.
- **Reuse:** CPI, E50, WPI, evidence qualification, deterministic verification, orchestration contracts and UI shell already exist. #85 needs a new source adapter with district/centre grain, unit-label and retrieved-vintage metadata; it is not the existing E50 adapter.
- **Dec-14 feasibility:** the coconut scope is small in commodity count but adds an adapter, market-grain graph mapping and a source-method caveat. Arrival data is scheduled after the deadline. Fresh produce is the safer delivery fallback because its price/CPI/WPI records and main adapters already exist.

### Sensitivity check

| Weight profile | Access | Statistical | Interconnection | Discovery | Reuse | Deadline | Coconut ecosystem | Fresh produce |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Suggested baseline | 20 | 25 | 20 | 15 | 10 | 10 | **4.325** | 4.300 |
| Statistics-heavy | 15 | 35 | 15 | 15 | 10 | 10 | 4.250 | **4.350** |
| Delivery/reuse-heavy | 15 | 20 | 15 | 15 | 15 | 20 | 4.200 | **4.350** |

The baseline selects the richer coconut market ecosystem by only 0.025. Two reasonable alternate profiles select Kerala fresh produce. Kerala remains the top regional choice across these options, but **the core dataset strategy is preference-sensitive**. If integration time or statistical comparability takes priority, use tomato/brinjal/potato and do not imply an upstream supply chain. If reviewer preference for relationship discovery takes priority, use coconut and make the dataset-85 price-class limitation visible.

## 10. Recommended state, commodities, domains and datasets

### Scope

- **State:** Kerala.
- **Primary commodity family:** coconut only: raw coconut WOH and coconut oil Nadan as separate native items at their own named centres. Include only the seven centre pairs present in both. Never collapse into a state average.
- **Consumer comparison:** existing E50 state loose-oil price and Kerala Combined CPI coconut-oil index, both labelled as their source constructs. Keep All-India WPI coconut oil as contextual evidence only.
- **Annual context:** Kerala 2024–25 coconut production and Table 15 farm-average coconut price may appear as annual/source-card context. Do not assert that they describe the same grade, supply, or processing pathway as #85 Nadan oil.
- **Optional comparator:** tomato E50/CPI/WPI as an independent simple example only if integration time remains. Do not connect tomato to the coconut network.
- **CPI population/base:** Combined only, 2024=100; retain provisional status for October 2026.
- **Time windows:** #85 item/centre panels Jan-2023–Nov-2026 (47 complete monthly levels); state price/CPI/WPI joint window Jan-2025–Oct-2026 (22 levels, up to 21 changes); remove October CPI/WPI for a 20-change check. Farm table/calendar alignment is Jul-2024–Jun-2025, but it is not a like-for-like price link.
- **Exclude from core:** Tamil Nadu, Chennai PPAC, DCA, electricity tariffs, IMD rainfall, AGMARKNET, national rail freight, and arrivals not yet released. These are comparison candidates/context only, not links to Kerala coconut.

### Why one commodity family plus one optional comparator

Coconut offers seven exact market-centre overlaps between two different official product series, 47 monthly levels, and state price/CPI context. That is enough for a real semantic graph and deterministic contemporaneous/lag screens. Adding a full produce basket, rice, milk, fuels and weather would add mappings without fixing the missing quote classes, quantities or flow data. Tomato provides a simple known-quality price/CPI comparison in the existing system, but should remain a separate miniature example rather than a second economic mechanism graph.

## 11. Proposed December 14 demonstration narrative

1. **Frame the request:** “At the seven Kerala centres that report both raw coconut without husk and Nadan coconut oil, how do their monthly price changes align? What can we verify about the price class, and what additional evidence would be needed to connect those market prices to state consumer prices?”
2. **Discover obvious semantic relationships:** the agent proposes raw coconut and coconut-oil as economically related but distinct products; it maps date and named-centre identity, surfaces that the #85 export omits P/S/T class and weights, and labels E50/CPI and national WPI according to their actual grains.
3. **Deepen discovery:** a bounded deterministic process screens the seven matched centre pairs at zero/one/two-month leads, checks the full and split periods, missing values, labels, units and source vintage, then compares each market series with the state E50/CPI series without treating centres as independent. Candidate movement flags are descriptive only.
4. **Build a typed graph:** render measured, contextual, hypothesis, incompatible and missing-evidence edges with source, period, geography, unit, version and review status. The graph is a real instance of the current ontology, not an illustration detached from actual series.
5. **Investigate a factual question:** report a specified month's Kerala Combined CPI item index/release status and the DES published price separately; show their source records and denominators.
6. **Investigate a relationship question:** show the seven same-centre raw-coconut/Nadan-oil associations, early/recent windows and the weaker one/two-month lead screens. If time permits, show the separate tomato/CPI result as a clean comparison, with its provisional-exclusion check.
7. **Run final checks:** deterministic verification checks source identity, record existence, period arithmetic, calculations, scope and units. An LLM semantic review reads the already assembled claims and evidence references to flag unsupported equivalence, missing caveats or causal wording. It can return “hold/review” but cannot edit a number or promote a hypothesis to a fact.
8. **Show deterministic answer plus review trace:** preserve model name/version, prompt/input digest, parameters and exact review output. The authoritative numeric answer is rendered from verified typed results. Temperature-zero settings improve repeatability but do not guarantee identical semantic review; store the review so the demo can be replayed.
9. **End with the honest conclusion:** the data supports candidate same-centre price co-movement and separately qualified state price/CPI comparisons, but not a verified price-stage or causal supply path. Name the evidence needed next: #85 daily/price-class/weight metadata, arrivals/volumes, oil processing/yield and route-specific transport costs.

### Example factual questions

- “What was Kerala Combined CPI Tomato in October 2026, and was that release final?” (return CPI index/base/status; do not substitute a DES price.)
- “What Kerala DES Tomato average price is recorded for October 2026, and what unit denominator appears in its source label?”
- “How many complete Nadan-oil and raw-WOH monthly centre series are available, and at how many exact district/centre names do they overlap?”
- “Does the #85 CSV identify primary, secondary, terminal, farmgate or retail price?” (No; it publishes monthly average price with no class field.)
- “Is the sampled coconut-oil WPI a Kerala wholesale series?” (No; All India, WPI base 2022–23.)

### Example investigative questions

- “Do raw coconut WOH and Nadan-oil price changes move together at the seven matched centres? How do contemporaneous and one/two-month lead screens compare?” (Descriptive association only; no causal inference.)
- “How do Nadan-oil centre price changes compare with E50 state loose-oil prices and the Kerala Combined CPI item?” (Show the one-to-many reuse, item mismatch, and market-vs-state grain.)
- “Do Kerala DES Tomato price changes and Kerala Combined CPI Tomato changes move together from Jan-2025 to Oct-2026?” (Optional comparator; report the short window and provisional release.)
- “Which fields/data are missing to determine the market stage and test a coconut supply shock?” (P/S/T class, daily quote/weights, arrivals/transaction volumes, processing yields and matched freight.)

### Agent responsibilities and ontology-enrichment levels

The data scope can support the reviewer's three-level enrichment idea while keeping roles bounded:

| Role | Input | Permitted output | Authority boundary |
|---|---|---|---|
| **Obvious relationship proposer (LLM)** | Official source descriptions, schema, labels, geography, unit, frequency and candidate identifiers | Typed candidate equivalences or contextual links such as “same named commodity” and “different market stage”; source-backed rationale | Cannot activate an edge or assert same-series equivalence. Deterministic scope/unit/grain checks and review state apply. |
| **Investigation planner (existing bounded agent)** | User objective plus prequalified sources/actions | Select among allowed facts, comparisons, discovery queries, evidence-gap checks, verification and report actions | Orchestrator owns scope, evidence candidate set, action validity, budgets and completion. |
| **Relationship discovery executor (deterministic)** | Approved numeric series and compatibility metadata | Common-window table; contemporaneous/lagged association; seasonal/movement flags; combinations only where sample count and coverage qualify | Python calculates all statistics. Each candidate is an exploratory association; no causal or significance claim. |
| **Deeper semantic reviewer (LLM)** | Deterministic compatibility results and screened candidate relationships | Explain plausible mechanisms, contradictions and additional data needed; suggest positive/negative/lagged/multivariable questions | Cannot compute, introduce unlinked facts, choose arbitrary datasets or elevate an edge. Suggestions require deterministic requalification. |
| **Final semantic reviewer (LLM)** | Draft claim packet containing verified values, provenance and qualifications | Structured pass/hold/reject critique of scope language, concept mapping and causal overstatement | Cannot change numbers, native geography, vintage, unit, verification status or graph relation. Persist exact model/version/input/output. |
| **Deterministic verifier / human mapping reviewer** | Claims, source rows and candidate edges | Independently confirm calculation, source identity, periods, units and graph obligations; retain reviewer decision | Deterministic verifier governs numbers; human decision governs activation of new cross-source mappings. |

For **level 1**, use dataset/schema labels to propose obvious crop-to-price and price-to-index relationships. For **level 2**, invite the model to recommend what to examine (negative and positive movement, lag candidates, combinations, seasonal windows, anomalies and possible thresholds), then run only bounded deterministic calculations. A high MAD flag is not a learned threshold. For **level 3**, provide an expert review surface for approved aliases, processing links and market knowledge; full business-expert workflow is not required for this deliverable. No stage allows unreviewed model output to become trusted graph knowledge.

## 12. Existing implementation impact and estimated effort

### Assignment criteria alignment

The separate original assignment PDF and latest presentation were not located locally. The mapping below uses the user-provided rubric and the repository's [Phase 5 assignment audit](../../docs/phase5/03_assignment_requirement_audit.md); exact additional mandatory/bonus clauses cannot be confirmed without the original document.

| Criterion | Marks | How the recommended scope can demonstrate it | Evidence/guardrail still needed |
|---|---:|---|---|
| Ground-up solutioning | 20 | Start with source/schema inspection, distinguish 190 labels, centre/item/time coverage, define the coconut question from actual joined evidence, and expose missing evidence. | Preserve native geography/product/measure; do not fabricate routes, arrivals or stage mappings. |
| Agentic AI design | 25 | Bounded investigator orchestrates source qualification, obvious relation proposals, deeper positive/negative/lag/combinations suggestions, deterministic calculation, verification and final semantic critique. | Agent selects typed available actions; deterministic orchestrator owns scope, candidate set, arithmetic, budgets and completion. |
| Model selection | 15 | Phase 8A provides comparative evidence: fresh Qwen 20/39 vs Llama 14/39 on the matched task set; saved Qwen replay 39/39 is replay, not fresh performance. Reuse prior evidence; do not rerun costly experiments for this phase. | Neither fresh score alone supports reliability. Record selected model/version/settings and evaluate the final semantic reviewer on a held-out, claim-focused checklist before relying on it. Model cannot calculate or change verified facts. |
| Evaluation and guardrails | 25 | Demonstrate source row and vintage binding, exact period/grain/unit checks, deterministic relationship results, missingness, contradiction/hold behavior, and stored LLM semantic critique. | Independent factual acceptance and final-review consistency are open. Keep provisional October visible; report correlations as exploratory; preserve negative and insufficient evidence. |
| Pitch and platform thinking | 15 | Present the coconut graph as a demonstration choice within a general-purpose CPI semantic-intelligence platform; close with reusable source/ontology discovery behavior and a next-domain path. | Do not redefine the platform as Kerala/coconut. Demo due Dec 14; the user states the original pitch is Dec 15. Rehearse separately with the actual assignment/deck if found. |

**Bonus and mandatory alignment:** no additional bonus clause could be verified because the assignment PDF is absent from the checkout. The planned pipeline/graph/simplified UI and factual/investigative queries directly address the reviewer feedback supplied for Phase 9A; do not claim compliance with unseen bonus requirements.

### Reuse, additions and extension points

- **Reuse unchanged:** frozen national/state CPI database and item identifiers, current CPI factual retrieval, release/vintage checks, WPI and E50 source modules where available, native scope qualification, deterministic verifier, typed investigation orchestration, claim/evidence binding, UI shell, and prior research/evaluation evidence.
- **New data input:** official Kerala DES Market Intelligence #85 CSV. Add a separate adapter/config keyed to dataset 85, preserving district and centre, exact item label, monthly period, source unit field, denominator label, retrieved page version/hash, and unknown class/weights. Do not funnel into the E50 state aggregate table.
- **Existing additions:** extend WPI item mappings for coconut oil and selected comparison commodities if needed; preserve All-India geography/base/vintage. Existing E50 needs no new source.
- **Annual agriculture:** keep the PDF/Table 15 extraction as a separate annual/monthly contextual source if used. It is optional for the first runnable graph; no monthly output inference.
- **Data model/graph:** represent `state`, `district`, `centre`, exact product/variety, source price statistic, unit/denominator, period, source vintage, provisional/final/unknown, and missingness. Candidate semantic links remain proposed or qualified; observed movement associations are separate from mechanisms.
- **Discovery/orchestration:** current symbolic formula search covers a bounded CPI grammar, not arbitrary cross-source economy variables. Reuse deterministic evidence verification; add only a bounded compatible-variable/lags screen. LLM suggests semantic candidates and questions, never computes statistics or activates edges.
- **Final review:** new LLM critique pass is required. Input a deterministic claim packet; store model/version/input/output; pass/hold/reject only. It cannot change numbers, source scope, native unit, status or graph relation.

### Conditional implementation effort

| Work | Estimate | Risk/sequence |
|---|---:|---|
| Approve one commodity family and frozen source versions | 0.25–0.5 day | Required first. |
| Add dataset-85 centre-level adapter and exact coverage/status output | 0.75–1.25 days | Do not silently treat `(Quintal)` as an independently documented unit field; verify actual source item definitions. |
| Add compatibility and bounded discovery output for seven same-centre pairs | 0.75–1.25 days | Percent-change screens only; no causal or p-value claims. |
| Wire orchestration, three-level semantic proposals, final LLM critique and deterministic verification | 1.5–2 days | Main semantic contribution; protect this time. |
| Graph realisation, simplified UI and factual/investigative demo trace | 1–1.5 days | Keep the graph limited to inspected actual rows. |
| Focused independent acceptance, source/vintage replay and rehearsal | 1 day | Mandatory evidence, not covered by Phase 9A analysis. |
| Optional annual crop/farm context + WPI extension + tomato comparator | 1–2 days | Defer if the core path threatens Dec-14. |

Core estimate is **5–7.5 person-days**, excluding optional annual extraction/comparator. This is tight for Dec 9–14 and assumes little interruption or parallel work. A strict one-person schedule should select the fresh-produce fallback if the dataset-85 adapter is not functioning with correct centre, item and unit qualification by the first implementation checkpoint. The 31-Dec arrival release cannot help the Dec-14 demo.

## 13. Risks, uncertainties, rejected alternatives and fallback

### Material risks

1. **Unknown quote class in dataset 85:** the official manual distinguishes farmgate, primary/secondary/terminal wholesale and retail. The monthly CSV has none of these fields. An LLM may propose semantics but must not silently assign a class.
2. **Monthly average construction:** dataset 85's site description says daily price data are aggregated monthly. The export does not disclose daily value counts or weighting, so monthly averages are not transaction-weighted monthly market prices.
3. **No volumes or flow:** dataset 85 exports price only. The manual covers arrivals/stocks/dispatches, but the official release calendar schedules the 2025 observations after demo day. The price pair cannot show supply, source market or transport path.
4. **Coconut identity/transformation:** raw WOH, Nadan oil, state loose-oil, CPI coconut oil, WPI coconut oil and farm “Medium Ripe Without Husk” are different labels and stages; conversion yield, grade/variety, market class and weights are absent.
5. **Market and state aggregation:** 19 centre series are compared with one state E50/CPI series; they are not independent replications. Do not pool them to infer Kerala prices.
6. **Short relationship windows and selection:** the state CPI intersection has 22 levels; the same-centre raw/oil panel has 47. Seasonal adjustment, stationarity, centre/month effects, multiplicity and confounding remain unresolved. A high correlation is exploratory only.
7. **Provisional and changing data:** CPI/WPI October is provisional; DES CSVs lack as-issued history; #85 page/version and retrieved CSV hash should be frozen. The manual records different centre counts across its distinct schemes, so current #85's 44-centre frame must not be equated to every manual schedule.
8. **Deadline:** a new centre-grained adapter and graph mapping compete with core orchestration, UI, final LLM review and acceptance time. The arrivals report is after Dec-14.
9. **Model consistency:** zero temperature does not guarantee semantic review consistency. Persist the review and keep it subordinate to deterministic checks.

### Rejected or deferred alternatives

- **Kerala fresh produce as primary:** best statistical/delivery fallback (22-month retail/CPI/WPI for tomato, brinjal, potato), but has no acquired matching market/arrival series and less economic-stage discovery. It wins under two sensitivity profiles.
- **Tamil Nadu Uzhavar Santhai as primary:** useful market detail on two dates, no reproducible monthly history. Do not use geography alone to imply supply links to Kerala.
- **TN fuel/transport:** strongest reuse path, but Chennai is not Tamil Nadu and the near-perfect fuel/CPI match may reuse quotations; crude WPI and national rail freight do not establish state freight or pass-through.
- **Kerala paddy/rice:** six farm-price/CPI months, paddy-to-rice transformation and variety gaps.
- **All-India CPI/WPI + DCA:** one six-date snapshot has no repeated state market network.
- **AGMARKNET/IMD:** no verified downloadable records in this phase; do not work around authorization or assume station coverage.
- **Rail freight, tariffs, weather and interstate supply:** official context exists in places, but none is a matched Kerala commodity-route cost/arrival series. Keep outside the core.

### Fallback ladder

1. **Preferred evidence ecosystem:** Kerala #85 coconut centre panel + E50 state price + Kerala Combined CPI, with national WPI as contextual. Use 7 exact same-centre raw/oil pairs; do not claim transaction stage or causality. Tomato is optional and separate.
2. **Deadline-safe fallback:** Kerala tomato/brinjal/potato E50 + CPI + national WPI. Reuse existing source paths; explicitly call it price/CPI comparison, not a supply-chain graph.
3. **If the reviewer prioritizes existing energy reuse:** TN CPI + Chennai PPAC + national crude WPI, labelled city/national context and likely non-independent fuel quotations. Keep OEA Railway Freight SPPI as separate national quarterly context only.

## 14. Explicit decisions requiring approval

1. Approve Kerala as the geographic centre for the Dec-14 demonstration.
2. Choose the primary path: dataset-85 coconut market + consumer-price discovery (richer relationships, new adapter, unknown price class), or the fresh-produce fallback (cleaner/safer delivery, less supply-chain depth).
3. If coconut is approved, approve showing the 7 exact district/centre WOH–Nadan oil pair set as exploratory same-centre co-movement, with no state aggregation or causal interpretation.
4. Approve E50/CPI/National-WPI comparisons only as their native constructs; keep All-India WPI visibly contextual.
5. Decide whether annual production/farm-price records and tomato comparison are stretch inputs or excluded from the first complete pipeline.
6. Approve the final LLM semantic reviewer as a critique lane only, with stored output and no authority to override deterministic verification or edge status.

**Phase 9A ends at analysis and handoff. No implementation has started.** The requested 14-Dec end-to-end demo/submission and 15-Dec pitch remain future delivery milestones.

## Research artifact guide

- [Machine-readable source inventory](dataset_inventory.csv)
- [Weighted decision scores](decision_matrix.csv) and [sensitivity rankings](sensitivity_analysis.csv)
- [Coverage by source series](derived/series_coverage.csv)
- [Pairwise temporal compatibility](derived/compatibility_matrix.csv)
- [345 exploratory pair/lag screens](derived/exploratory_relationship_screen.csv)
- [21 retrospective movement flags](derived/robust_movement_flags.csv)
- [Tamil Nadu two-date spatial screen](derived/tn_agrimark_two_date_spatial_screen.csv)
- [Kerala Market Intelligence focus-series coverage](derived/kerala_market_intelligence_coverage.csv)
- [Kerala Market Intelligence same-centre and lag screen](derived/kerala_market_intelligence_screen.json)
- [Reproducible Market Intelligence analysis script](analyze_kerala_market_intelligence.py)
- [Input hashes, window and analytical limitations](derived/analysis_summary.json)
- [Reproduction and raw-data exclusion note](README.md)
