# 01 — Official source inventory and access results

Research cutoff: 2026-12-07 Asia/Kolkata. All retrievals were bounded and used default TLS certificate validation. Public sample captures are in samples/ with sidecar retrieval details in metadata/. The acquisition log preserves failed and successful requests. No authentication, CAPTCHA, rate-limit, or certificate controls were bypassed.

## Strongest practical result

### Kerala Department of Economics and Statistics — monthly essential commodity prices

- Publisher: Department of Economics and Statistics, Government of Kerala.
- Dataset: Monthly Essential Commodities, dataset 86.
- Official detail: https://ecostat.kerala.gov.in/dataset/86
- Public export: https://ecostat.kerala.gov.in/dataset-download/86
- Method notes: https://www.ecostat.kerala.gov.in/page/Prices
- Access: direct GET, HTTP 200, CSV, no login/key observed. One 166,416-byte export; 2,215 rows and 72 item labels. SHA-256 7ebd9f1c214ed304a2e7981bb3b2afb5851c5db856ebea0239f59aa2017e4104.
- Retrieved: 2026-12-07T14:53:11.432777Z. File: samples/verify2_kerala_monthly_essential_dataset_download.csv.
- Fields: Month Begin Date; Interval; Item; Current Interval Average Price; Current Interval Average Price Unit; Prev Interval Average Price; Prev Interval Average Price Unit; Prev Yr Interval Average Price; Prev Yr Interval Average Price Unit. Target commodity labels state Kg.; price unit is Rs.; frequency is MONTHLY.
- Target coverage: Onion big, Onion small and Brinjal each have 31 monthly observations from May 2024 through November 2026, with no missing month in that span. September and October 2026 and corresponding 2025 months are present.
- Public dataset HTML search pages returned HTTP 200 for onion and brinjal. They expose internal dimension identifiers and an October row updated at 2026-11-02T21:49:04Z with approved_flag=1: Onion big 4500, Onion small 4487, Brinjal 4501. The CSV itself exports labels and not those identifiers.
- Collection context: Kerala DES says daily retail prices for essential commodities are collected from district headquarters and consolidated into state/district reports. This supports a state-average retail-price interpretation, but the monthly export does not expose contributing market counts, district weights or CPI rural/urban composition.
- Licensing: no dataset-specific reuse licence was found in the checked detail/export pages. Confirm redistribution conditions before publishing samples outside this research.
- Result stages: dataset discovered; metadata accessible; sample retrieved; target commodity and state confirmed; target period confirmed; sufficient monthly history for descriptive comparison confirmed. This qualifies as one contextual complementary series, not a causal explanation.

### Kerala DES — current daily onion subset

- Official record: https://ecostat.kerala.gov.in/data-subset/571; public CSV export: https://ecostat.kerala.gov.in/subset-download/571.
- HTTP 200, 477-byte CSV, SHA-256 a6c40a76971a54ed93165d37dde1b52c512391ac5f94862087923ba276854486; retrieved 2026-12-07T14:53:11.830434Z (see sidecar metadata).
- The capture is a one-day state snapshot dated 2026-12-07, not a history. It reports onion big at Rs. 4,966.67/quintal and small-onion grades around Rs. 14,500–15,000/quintal.
- Useful for confirming that the state portal has daily price observations and distinct grades; not compatible with monthly CPI comparison without grade, unit and sampling reconciliation.

## MoSPI / eSankhyiki and official national indicators

The following public eSankhyiki endpoints returned JSON without credentials. Endpoint schemas are visible in the returned records, but no source-specific redistribution licence or rate limit was established in this bounded check. Captured files and hashes are listed in manifest.json.

| Series | Publisher and access classification | Retrieved sample and observed coverage | Practical qualification |
|---|---|---|---|
| WPI item records | Published by Office of the Economic Adviser, DPIIT; surfaced through MoSPI/eSankhyiki API. https://api.mospi.gov.in/api/wpi/getWpiRecords | Onion 22 monthly records, Jan 2025–Oct 2026, base 2022–23, item code 1101020103. Brinjal code 1101020104; crude petroleum code 1204010001. Indices and hierarchy labels returned. | Real item-level national upstream index. No state, market, physical price or variety. Strong context only for state CPI. October record has no revision/vintage field in this response. |
| IIP General | MoSPI IIP API: https://api.mospi.gov.in/api/iip/getIIPData | October 2025 index 111.6, growth -0.9%; October 2026 index 126.3, growth 13.2%; base 2022–23. | National industrial volume index; no food commodity, state or consumer price linkage. Not a suitable onion/brinjal explanation. |
| Index of Services Production (ISP) | MoSPI API: https://api.mospi.gov.in/api/isp/getISPRecords | 23 national sub-sector records for September 2026, base 2024–25; All India ISP index 127.7, growth 8.6%; Road Transport index 131.9, growth 1.1%. The queried result had no October record. | Output/volume activity, not prices; national and broad service sectors. Publication lag and no food-item linkage limit use. |
| Service Producer Price Index (SPPI), railway freight | MoSPI API: https://api.mospi.gov.in/api/sppi/get-records | National quarterly railway freight series. Q2 2026–27 index 102.3; Q2 2025–26 101.3; Q1 2026–27 103.3. Response unit field is “-”. | Possible transport context only. A query combining financial_year and quarter_code returned that quarter for four financial years, so the financial-year filter must be validated before use. No Kerala or commodity allocation. |
| National Accounts Statistics indicator list | MoSPI API: https://api.mospi.gov.in/api/nas/getNasIndicatorList | Request returned HTTP 500 and a 52-byte error body; no observations retrieved. | Blocked at endpoint response. Annual/quarterly macro aggregates would not resolve monthly commodity price movement in any case. |

## Other official commodity-price, agriculture and energy sources

| Source | Access result | Observed sample and qualification |
|---|---|---|
| AGMARKNET / Open Government Data | OGD catalogue: https://data.gov.in/catalog/current-daily-price-various-commodities-various-markets-mandi. Variety resource: https://data.gov.in/resource/variety-wise-daily-market-prices-data-commodity. API detail: https://data.gov.in/apis/9ef84268-d588-465a-a308-a864a43d0070 | Catalogue metadata confirms DMI/AGMARKNET daily mandi min/max/modal wholesale prices and variety dimensions. The API detail indicated no ready API; a small unauthenticated query returned HTTP 400 “missing Authorization.” No key was available or requested; no observation sample obtained. The portal's general GODL page is https://data.gov.in/Godl; confirm resource-specific terms at integration. |
| National Horticulture Board price/arrival | https://www.nhb.gov.in/events/statistics/price-arrival-statistics.html | Public HTML form and crop/variety choices loaded. Ordinary form queries tested Chennai and Trivandrum for onion variety id 59 and brinjal ids 11/13 in Sep/Oct 2025 and Sep/Oct 2026. All 24 target result submissions returned HTTP 200 with “Search Not Found!” and no price/arrival rows. No auth or CAPTCHA bypass attempted. Not a usable target-period sample in this run. |
| Department of Consumer Affairs wholesale prices | https://fcainfoweb.nic.in/Reports/DB/DBprices_W.aspx | Public current all-India daily table loaded (HTTP 200, 14,957 bytes). On 2026-12-07, onion average wholesale was Rs. 4,282.67/100 kg; 1-month-back comparison Rs. 4,669.79 (-8.29%); 1-year-back Rs. 1,856.92 (+130.63%). It is national, daily/current, not Kerala/Tamil Nadu or Sep/Oct-specific. |
| Department of Consumer Affairs retail prices/history | https://fcainfoweb.nic.in/Reports/DB/DBprices.aspx and https://fcainfoweb.nic.in/reports/report_menu_web.aspx | Current retail page timed out twice with zero bytes. Historical report menu returned an interactive CAPTCHA. No bypass attempted and no observation obtained. |
| Kerala annual agricultural statistics | https://ecostat.kerala.gov.in/publication-detail/agricultural-statistics-2024-25 | Publication metadata accessible, published 2026-10-19. It is annual/district agriculture, not monthly 2026 market arrivals. The full publication was not retrieved as a sample for this audit. |
| Kerala EARAS crop series | https://ecostat.kerala.gov.in/dataset/28 | Metadata identifies annual district area/production/yield observations from 1952–53 through 2023–24. No actual row sample was captured; last stated period predates the target 2026 movement. |
| Tamil Nadu DES Season and Crop Report | https://www.des.tn.gov.in/en/node/18 | Official index describes district crop estimates, rainfall and price trends for 2024–25; report link led to a Google Drive sign-in in the attempted access path. No credentials used and no report sample retrieved. The period is annual and ends before target 2026 months. |
| PPAC oil/fuel | Snapshot: https://ppac.gov.in/download.php?file=rep_studies/1795591196_1795087072_Final_Snapshot_of_Indias_Oil_Gas_data_Oct_2026_V2_A5%20%281%29.pdf. Metro RSP page: https://ppac.gov.in/retail-selling-price-rsp-of-petrol-diesel-and-domestic-lpg/rsp-of-petrol-and-diesel-in-metro-cities-since-16-6-2017. Captured RSP PDF: https://ppac.gov.in/uploads/page-images/1793944518_PP_9_a_DailyPriceMSHSD_Metro_06.11.2026.pdf | Existing RSP PDF at data/raw/publications/retail_sample.pdf is 3,313,350 bytes, SHA-256 9803a1123bf1a78b29d0a07b4e87201e649f1359e4793af7db08d994de0bce47, retrieved 2026-12-04T15:01:14Z and posted 2026-11-06. It contains 3,431 daily Chennai/Delhi/Mumbai/Kolkata petrol and diesel rows from 2017-06-16 through 2026-11-06. All 30 September and 31 October 2026 Chennai daily rows are present: petrol Rs.107.77/litre and diesel Rs.99.55/litre each day; these rates were also unchanged between Sep and Oct 2026. The October 2026 snapshot already existed at data/raw/publications/ppac_october.pdf (9,875,340 bytes; SHA-256 030d09c6aed0c0ff97edca430feb453b8796f65f58f0e8ceea800618a39fd945); it was read locally, not newly downloaded or modified. Its Indian Basket crude table reports $119.91/bbl for Oct 2026. Chennai pump prices are city observations, not a Tamil Nadu population-weighted series. |

## Retrieval and research commands

Commands used from repository root included:

    python3 research/phase6a/probe_sources.py --only <named bounded source subset>
    python3 research/phase6a/probe_mospi_services.py
    python3 research/phase6a/probe_nhb_varieties.py
    python3 research/phase6a/analyze_kerala_prices.py

The exact URLs, query parameters, timestamps, response codes, byte sizes, source SHA-256 values and sample paths are in metadata/*.json and logs/requests.jsonl. The inventory manifest records the normalized form. For failed requests, the response error and absence of a sample are preserved rather than replaced with a success claim.
