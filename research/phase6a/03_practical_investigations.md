# 03 — Practical investigations using retrieved evidence

## Method and scope

The calculations below are descriptive, not causal. They use the frozen CPI SQLite snapshot read-only; the public Kerala DES monthly CSV and eSankhyiki WPI JSON captured on 7 December 2026; and a PPAC daily metro RSP PDF already present in the repository from prior work. Derived results are derived/kerala_prices_vs_cpi.json and derived/tn_fuel_crude_transport.json. The scripts validate source hashes, check SQLite integrity, use Decimal arithmetic and query the CPI database with mode=ro. The PPAC PDF was read in place; it was not downloaded or modified in Phase 6A. No model-generated numbers or post-retrieval source corrections were used.

The Kerala CPI series is Current, base year 2024, Combined sector. September 2026 is final and October 2026 provisional in the snapshot. The Ecostat target price labels are monthly state average prices in Rs./kg. The Ecostat October row has an HTML-record updated_at of 2026-11-02T21:49:04Z and approved_flag=1; the CSV carries no vintage column. Keep this as a retrieved December export containing October observations, not as evidence available in October.

## Investigation 1 — Tamil Nadu transport CPI and the crude-to-pump-price path

Question: “Tamil Nadu transport inflation rose in October. Did crude prices pass through to Chennai petrol/diesel prices, and what happened to the CPI fuel and transport indices?”

### Actual sources and period match

- MoSPI/eSankhyiki WPI Crude Petroleum, item code 1204010001, base 2022–23; 22 monthly national index rows Jan 2025–Oct 2026.
- PPAC Metro RSP daily historical PDF, posted 6 Nov 2026 and retrieved on 4 Dec 2026; 3,431 daily rows from 16 Jun 2017 through 6 Nov 2026. It reports prices for Chennai among four metro cities.
- Frozen MoSPI CPI, Tamil Nadu, Combined, Current, base 2024, with October 2026 provisional and September final.

### Verified and calculated observations

| Series | Sep 2025 | Oct 2025 | Sep 2026 | Oct 2026 | Sep–Oct 2026 |
|---|---:|---:|---:|---:|---:|
| WPI Crude Petroleum index | 79.7 | 75.8 | 142.5 | 151.3 | +6.18% |
| Chennai petrol RSP, Rs./litre | 100.80 | 100.80 | 107.77 | 107.77 | 0.00% |
| Chennai diesel RSP, Rs./litre | 92.39 | 92.39 | 99.55 | 99.55 | 0.00% |

The PPAC file has all calendar days for each target month: 30/30 September days and 31/31 October days in 2025 and 2026. Every Chennai petrol and diesel row was constant within each month. Year over year, October 2026 Chennai petrol was 6.91% higher and diesel 7.75% higher than October 2025.

| Tamil Nadu Combined CPI category | Code | Sep 2025 | Oct 2025 | Sep 2026 | Oct 2026 | Sep–Oct 2026 index change | Published YoY Sep→Oct |
|---|---|---:|---:|---:|---:|---:|---:|
| Transport | 07 | 100.68 | 100.13 | 105.30 | 105.45 | +0.14% | 4.59%→5.31% (+0.72 pp) |
| Fuels and lubricants for personal transport equipment | 07.2.2 | 99.74 | 99.74 | 106.60 | 106.60 | 0.00% | 6.88%→6.88% |
| Passenger transport services | 07.3 | 101.88 | 102.08 | 104.92 | 105.26 | +0.32% | 2.99%→3.11% (+0.12 pp) |

For the broad Transport index, the Sep-to-Oct 2025 comparator fell 0.55% while the 2026 index rose 0.14%; the published annual rate therefore rose 0.72 percentage points. This ratio/base comparison is a mechanical account of the YoY-rate change. It does not identify the source of the transport index increase.

### What the evidence supports

- Published facts: national WPI crude rose 6.18% month to month; Chennai pump prices were unchanged throughout September and October; Tamil Nadu's personal-transport-fuel CPI subindex was also unchanged; the broad Transport index increased slightly, and the passenger-services subindex increased 0.32%.
- Documented/potential mechanism: crude input cost can affect fuel prices, and fuel/transport prices can affect consumer inflation. This pathway is a hypothesis to test; it is not established by temporal ordering alone.
- Empirical association: there is no observed same-month crude-to-Chennai-pump-price increase in these data. The city RSP and state CPI fuel subindex agree on a flat Sep–Oct pump/fuel measure, while the aggregate Transport CPI rises slightly.
- Limits: WPI geography is India, RSP geography is Chennai, and CPI geography is Tamil Nadu Combined. WPI index, Rs./litre RSP and CPI index are different measures. The CPI transport group includes additional items and its records do not provide an item contribution decomposition here. No fares, freight charges, taxes, dealer margins, supply or household spending series were retrieved.
- Conclusion: a broad “crude rose, therefore Tamil Nadu transport inflation rose” answer is unsupported. The YoY rate rise is mechanically consistent with the comparator/base movement. Direct monthly pump-price pass-through is not observed in Chennai for these months. The available data cannot explain the remaining change or estimate a causal effect.
- Evaluation value: this is the strongest multi-source, mechanism-oriented diagnostic in the research bundle, with a meaningful negative result and explicit geographic qualification. It is suitable only if the reviewer accepts a Chennai city series as contextual evidence for Tamil Nadu CPI.

## Investigation 2 — Kerala onion inflation rose year over year

Question: Why did Kerala Combined onion year-over-year CPI inflation rise from September to October 2026?

### Verified CPI facts

| Reference month | CPI onion index | Published YoY inflation | Release status |
|---|---:|---:|---|
| Sep 2025 | 65.33 | Not published as a YoY field for this base observation | Historical comparison |
| Oct 2025 | 62.73 | Not published as a YoY field for this base observation | Historical comparison |
| Sep 2026 | 142.39 | 117.96% | Final |
| Oct 2026 | 138.01 | 120.01% | Provisional |

Calculated from reported indices, current CPI index fell 3.08% from Sep to Oct 2026. The prior-year comparison index fell 3.98% from Sep to Oct 2025. The reported YoY rate nevertheless rose 2.05 percentage points because the ratio for October (138.01 / 62.73 - 1) is higher than the September ratio (142.39 / 65.33 - 1). This is a verified ratio/base-comparison explanation for why the annual rate rose while the current index fell. It does not explain why the CPI index level is high year over year.

### Retrieved complementary observations

| Ecostat item | Sep 2025 Rs./kg | Oct 2025 | Sep 2026 | Oct 2026 | Sep–Oct 2026 price change | Sep YoY price change | Oct YoY price change |
|---|---:|---:|---:|---:|---:|---:|---:|
| Onion big | 26.39 | 25.40 | 61.46 | 59.80 | -2.70% | +132.89% | +135.43% |
| Onion small | 57.81 | 65.76 | 102.90 | 119.62 | +16.25% | +78.00% | +81.90% |

Both Ecostat onion varieties have higher year-over-year average prices in October than in September. Onion big's month-to-month fall and rising year-over-year price percentage are directionally consistent with the CPI ratio mechanics. Onion small instead rises sharply month to month. CPI Onion is not demonstrated to be an aggregation of these two Ecostat series, so this is a mapping warning rather than a contradiction that can be resolved by selecting one variety.

### Mechanisms, support and limits

- Supported factual observation: the CPI item index is lower in October than September, while the published YoY inflation rate is higher. The prior-year CPI denominator fell faster than the current-year numerator over those adjacent months.
- Supported contextual observation: Kerala DES average onion big price fell month to month but remained more than double the same month a year earlier; onion small price rose month to month and year over year.
- Plausible mechanisms needing evidence: harvest/arrival seasonality, supply disruptions, grade mix, district-market dispersion, storage, wholesale-to-retail pass-through and CPI sample/weight composition.
- Missing evidence: market-specific arrivals, wholesale prices aligned to Kerala districts, item/grade mapping and outlet-level CPI quotations. AGMARKNET did not return observations, NHB tested results were empty, and no current Kerala district price/arrival sample was retrieved.
- Association: only four month/year points per Ecostat item are used here to calculate specific YoY changes; no correlation or significance test is appropriate. The series are not independently sampled for a causal estimate.
- Conclusion: the rise from 117.96% to 120.01% can be explained mechanically by the change in numerator/denominator ratios. The retrieved complementary data show severe year-over-year price pressure in state onion averages, especially onion big, but do not establish why prices were elevated or which onion grade drove CPI.

## Investigation 3 — Kerala brinjal as a semantic-verification challenge

Question: Does the Kerala DES brinjal average price corroborate the item-level CPI movement?

| Source series | Sep 2025 | Oct 2025 | Sep 2026 | Oct 2026 | Sep–Oct 2026 | YoY change Sep to Oct |
|---|---:|---:|---:|---:|---:|---:|
| CPI Brinjal index | 103.89 | 99.52 | 105.36 | 101.98 | -3.21% index | Published YoY +1.42% to +2.47%, +1.05 pp |
| Kerala DES Brinjal Rs./kg | 46.11 | 47.73 | 46.87 | 46.12 | -1.60% price | +1.65% to -3.37%, -5.02 pp |

The current-month directions agree: both CPI index and Ecostat price fall Sep-to-Oct 2026. The year-over-year messages do not: the CPI published YoY rate rises by 1.05 percentage points, while the Ecostat same-month price comparison changes from +1.65% to -3.37%. The CPI base values also show a 4.21% Sep-to-Oct decline in 2025 versus a 3.21% decline in 2026, consistent with an upward YoY ratio movement even though October 2026's index is lower than September's.

This is an important verifier case. A semantically loose system could claim that the price series confirms the CPI inflation rate because the label is Brinjal and the current-month price decreased. It does not. Differences may reflect source populations, state consolidation, CPI weights, observations, publication revisions or measurement. The data captured here cannot choose among them.

No causal conclusion is supported. The mismatch makes brinjal a better fallback for testing source-scope and contradiction handling than for presenting a simple explanatory success.

## Investigation 4 — national WPI and CPI onion diverged in October

Question: “Why did national consumer onion YoY inflation rise while national wholesale onion inflation eased in October 2026?”

The MoSPI/eSankhyiki WPI response returned 22 national monthly item-index rows from January 2025 through October 2026, base 2022–23. The exact item code is 1101020103. Frozen All India Combined CPI onion values and WPI values were read for the same four reference months:

| Period | National CPI onion index | Published CPI YoY | WPI onion index |
|---|---:|---:|---:|
| Sep 2025 | 68.66 | — | 99.2 |
| Oct 2025 | 66.60 | — | 96.4 |
| Sep 2026 | 142.91 | 108.13% | 289.0 |
| Oct 2026 | 143.99 | 116.22% | 270.3 |

National CPI onion index rose 0.76% Sep-to-Oct, and reported YoY inflation rose 8.09 pp. Its Sep-to-Oct 2025 comparison index had fallen 3.00%. WPI onion index fell 6.47% Sep-to-Oct; its YoY index growth fell from 191.33% to 180.39% (-10.94 pp). The two official national indicators therefore moved in different directions for the adjacent-month comparison. They are both national and monthly, but represent different wholesale/consumer baskets, bases and measurement processes.

This is useful as an explicit “context, not explanation” and semantic-qualification test. It does not show that WPI caused CPI inflation, establish price transmission or estimate a lag.

## Other observations that do not qualify as investigations

- DCA all-India wholesale current page on 2026-12-07 reported onion Rs. 4,282.67/100 kg, with fixed 1-month and 1-year comparisons. It has no matching state and month observations.
- PPAC's already-present October 2026 snapshot reports Indian Basket crude at $119.91/bbl in October, versus $116.09 in September and $65.08 in October 2025. This supports a national fuel-cost context only; it does not measure the cause of onion inflation.
- IIP, ISP and SPPI samples are broad industrial/service indices, not state commodity prices. The captured ISP result ended in September, SPPI is quarterly, and the SPPI year filter behaved unexpectedly.
- AGMARKNET returned no actual observation because the API request required Authorization. NHB returned empty target results. DCA retail historical access was not completed because the page timed out and the history page presented CAPTCHA.

## Evidence labels for any demonstration

1. Published facts: CPI index and published YoY fields; Ecostat monthly average price fields; WPI item-index values; source period, units and release metadata.
2. Calculations: within-series percentage changes and percentage-point differences shown above.
3. Mechanism: a YoY rate compares the current index with the same month a year earlier; a changing denominator can raise YoY inflation while the current index falls.
4. Empirical association: descriptive co-movement of distinct CPI and average-price series; no inferential statistic is warranted here.
5. Hypothesis: harvest, arrivals, weather, wholesale pass-through, grade mix or transport may matter but were not tested with compatible observations.
6. Causal effect: none established.
