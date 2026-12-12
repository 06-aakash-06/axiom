# National petrol and Transport CPI investigation

National wholesale and consumer petrol showed little contemporaneous co-movement from January 2025 through October 2026. In the October snapshot, wholesale petrol rose **5.016%** from September while consumer Petrol CPI was flat. Transport CPI's derived year-over-year rate nevertheless rose **0.8374 percentage points**, mainly through the prior-year comparison base.

The [protocol](protocol.json) was committed at `8f80340b7383546c55f1a59a343069c732b8a392` before calculating these results. The principal endpoints and historical diagnostic were selected on measurement scope and economic relevance. The [machine-readable receipt](receipt.json) records exact fractions, binding and plan identities, selected source locators, replay results, and both refusal controls.

## Pathway and authority

| Step | Authority and applicability |
| --- | --- |
| Crude prices → Indian pump prices | RBI research documents potential pass-through conditioned by pricing and tax policy. Its study window ends in 2023–24. The 2025–26 exercise neither measures a crude shock nor imports the paper's estimates. [RBI Bulletin, sections III and V](https://www.rbi.org.in/Scripts/BS_ViewBulletin.aspx?Id=23516) |
| PPAC retail prices → Petrol CPI source input | MoSPI identifies PPAC as its source for retail fuel prices. The exact tables, city quotations and aggregation lineage for the scoped national observation remain unverified. [MoSPI first release, FAQ 32](https://www.mospi.gov.in/uploads/latestreleasesfiles/1770893247472-Press%20Relase%20of%20CPI%20for%20Jan26.pdf#page=19) |
| Petrol CPI → Transport CPI → headline CPI | The captured CPI hierarchy places Petrol in Transport. MoSPI specifies expenditure-weighted aggregation for higher-level indices. This describes inclusion. The study calculates the Transport division's own rate change. [MoSPI CPI 2024 methodology, PDF p. 60](https://mospi.gov.in/uploads/documents/documents/1769772756099-1769670534541-Export_report_CPI_%281%29.pdf#page=60) |
| Pump prices → road freight and input costs → downstream consumer prices | Carrier fuel exposure provides a general transmission channel. Its contribution to the selected period is an unverified hypothesis. Commercial carriers' diesel exposure differs from households' Petrol CPI. [RBI Bulletin, sections III and V](https://www.rbi.org.in/Scripts/BS_ViewBulletin.aspx?Id=23516) |

The directed [pathway packet](fuel-pathway.json) records the three source pins, authority per edge and gaps. The runner checks the pinned bytes and native CPI hierarchy and traverses both routes. Source checking confirms which document was used. The packet is an analyst-curated review checkpoint, pending human review, with digest `85d64b8b7dbef2b13b26be90548b63e55a5d90c66f310166f93f1b96b2d8bc60`. The study added zero authoritative claims and recorded identical before/after graph IDs.

The national WPI Petrol item (`1202010002`, base 2022–23) and national Combined CPI Petrol item (`07.2.2.2.1.01`, base 2024) represent different transaction stages. Axiom qualifies same-month percentage changes for a descriptive contrast. From 22 aligned levels it replayed **21 changes, r = +0.045443**, and after excluding June 2026, **20 changes, r = −0.032456**. In that influential month, wholesale and consumer changes were **+3.827%** and **+4.295%** respectively. The sign changes near zero. The association supplies little evidence of a stable same-month signal in this capture. Independent execution replay checked the arithmetic and hashes of 44 source artifacts. The captured-snapshot policy permits unspecified historical publication status. September 2026 CPI is final in the captured release and October is provisional. [Exact WPI and CPI source locators](receipt.json)

| All India Combined Transport CPI | September | October |
| --- | ---: | ---: |
| 2025 index | 101.06 | 100.44 |
| 2026 index | 106.12 | 106.31 |
| Index-derived annual rate | 5.0069% | 5.8443% |

Under the existing numerator-first convention, the current-index term is **+0.1880 pp** and the lower prior-year index contributes **+0.6494 pp** to the **+0.8374 pp** change. Four operands and the decomposition independently replayed. These terms describe the division's annual-rate arithmetic. An allocation to Petrol or Transport's share of headline inflation would require the aligned component weights and operands. [Exact decomposition and source receipts](receipt.json)

The data leave open exchange-rate movements and shared global shocks, excise/VAT and administered pricing, and changes in fares, vehicle prices or other Transport components. The next evidence acquisition step is to match regional diesel and tax revision dates to route-level freight rates, then test whether freight movements line up with diesel exposure after accounting for demand and seasonality. An event estimate would require downstream product exposure, dated observations, and a defensible counterfactual.

## Retrospective abnormal-movement check

The official national Combined headline CPI **Back** series is a separate historical analysis. January 2014–December 2019 supplied **71/71** pre-pandemic baseline changes. January 2020–December 2022 supplied **36/36** scan changes. The existing scaled-MAD rule uses `|score| ≥ 3.5`. The unadjusted screen flagged **0/36** months. Its largest absolute score was **−2.3474** in December 2020. The predeclared calendar-month residual sensitivity flagged **3/36** months and replay verified both calculations.

| Month | Observed month-on-month change | Primary score | Calendar-month residual score |
| --- | ---: | ---: | ---: |
| April 2020 | +1.7880% | +2.1073 | **+4.5065** |
| September 2020 | +1.1043% | +1.0436 | **+4.6156** |
| May 2021 | +1.6847% | +1.9466 | **+4.0625** |

The flags are diagnostic-dependent leads. April 2020 especially warrants a collection and imputation check because MoSPI reported disruptions during lockdown. The historical screen supplies no attribution to fuel and no calibrated prediction. [MoSPI Back series](https://api.mospi.gov.in/api/cpi/getCPIData?base_year=2024&series=Back&viz_req=true&page=1) · [MoSPI June 2020 release and technical note](https://mospi.gov.in/sites/default/files/press_release/CPI%20Press%20Release%20June%202020.pdf) · [Exact anomaly operands and scores](receipt.json)

## Controls and deterministic comparison

Both policies withheld a national WPI–Kerala CPI comparison on exact geography, despite 22 common months. Both refused the request to declare wholesale petrol the cause of October's Transport inflation. The comparator used the same source-bound petrol association and sensitivity and recommended checking the influential June observations. The mechanism workflow added the documented pathways, replayed the division accounting, and tied the follow-up to missing carrier exposure. Both used the same numerical engine and no model requests.

| Frozen criterion | Qualified pair | Mechanism workflow |
| --- | ---: | ---: |
| Economic relevance | 1/2 | 2/2 |
| Scope correctness | 2/2 | 2/2 |
| Evidence applicability | 1/2 | 2/2 |
| Numerical correctness | 2/2 | 2/2 |
| Follow-up usefulness | 1/2 | 2/2 |
| Causal overclaim avoidance | 1/2 | 2/2 |
| **Total** | **8/12** | **12/12** |

The four incremental points correspond to the frozen criteria for channel distinction, applicable literature and methodology, a discriminating data-acquisition step, and explicit alternatives and identification requirements. This is implementer scoring of one retrospective, authored capability comparison. It establishes what the extra actions cover on this problem. It provides no independent evidence of generalization, economic effect sizes, or model benefit. The short screen also leaves lagged, nonlinear, regime-dependent and common-shock relationships unresolved.

## Reproduce and verify

Use Python 3.13 with `requirements.lock` and the matching authorized CPI/economic databases and source captures. The command checks both database hashes pinned in the protocol, resolves exact binding descriptors and verifies the cited captures. Use a fresh store path for each execution.

```sh
mkdir -p .axiom/economic-mechanisms
python -m scripts.economic_mechanisms \
  --store .axiom/economic-mechanisms/replay.sqlite \
  > .axiom/economic-mechanisms/replay.json
```

The public receipt is an excerpt from an actual isolated run. The complete output and statistical operands are retained in its private run workspace. The compact reviewer path exercises the existing submission workflow and requires no authorized bundle. A fresh remote clone of implementation commit `8a3007a67ebed6d70d34839eaaaddfaf795dc96f` completed compact setup in **9 seconds**, matching all five source pins and eight archived and API measurements. It replayed the historical PPAC price of **107.77 INR/litre** and six graph-path references. It generated zero human decisions and made zero model calls. The full-data application smoke independently replayed all eight factual reference measures and the existing scoped decomposition route.

Focused regressions passed **44/44**. The complete archived-data test run passed **264 tests and 175 subtests** in 134.64 seconds with `MOSPI_LIVE_VALIDATION=0`. A preliminary run with an incomplete local restore recorded 245 passing tests, 25 failures, 4 setup errors and 157 passing subtests. The isolated protected checkout with the same missing captures reproduced the failures apart from the optional diagnostic test, which skipped when its store was absent. Restoring the existing Phase 6A captures, snapshot quality artifact, and an isolated projected store cleared those failures. The two completed study runs agreed on the association, sensitivity, accounting values and all historical scores.

Resource accounting for this phase is **0/3 local submissions**, zero hosted submissions and **₹0** inference spend. The mechanism and follow-up were chosen deterministically from the frozen question and evidence gaps.

Include this as recorded supplemental evidence in the final submission. The study adds a concrete example of mechanism reasoning, a preserved null-like result, and a historical screening example. Keep the compact route as the live reviewer entry point. Any authoritative publication of pathway claims goes through the existing human review process.
