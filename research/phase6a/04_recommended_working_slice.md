# 04 — Recommended working slice

## Ranked candidate investigations

The ranking weighs actual samples, dimensional fit, reviewer value and whether the evidence can answer a bounded question. Feasible means a grounded descriptive demonstration, not a causal study.

### 1. Primary — Did crude-to-pump-price movement appear in Tamil Nadu transport CPI?

- Natural-language question: “Tamil Nadu transport inflation rose in October 2026. Did crude prices pass through to Chennai petrol/diesel prices, and what changed in the related CPI categories?”
- Verified CPI anchor: Tamil Nadu Combined Transport index 105.30 in September final to 105.45 in October provisional (+0.14%); its published YoY rate increased from 4.59% to 5.31% (+0.72 pp). The personal-transport fuels CPI index stayed at 106.60 and its YoY rate at 6.88%. Passenger transport services increased 0.32% month to month.
- Complementary datasets: MoSPI/eSankhyiki WPI Crude Petroleum (national monthly item index; code 1204010001) and PPAC daily Chennai petrol/diesel retail prices (city observations). Both were actually retrieved; both overlap all four Sep/Oct 2025/2026 periods.
- Actual observations: crude WPI index 142.5→151.3 Sep–Oct 2026 (+6.18%). Chennai petrol was Rs.107.77/litre and diesel Rs.99.55 throughout both 2026 months (30/30 and 31/31 daily rows); Oct 2025 values were Rs.100.80 and Rs.92.39.
- Mechanism and graph semantics: crude-to-retail fuel price is a plausible economic mechanism, not a proven causal edge here. PPAC daily RSP and CPI fuel subindex show a descriptive association across a city/state boundary. CPI code 07.2.2 is a category relationship within Transport (07); that hierarchy must not be labelled causal.
- Compatibility: exact month overlap; WPI geography India, retail-price geography Chennai, CPI geography Tamil Nadu Combined. Price/index units differ. The question can test whether a direct local pump-price change is visible, but cannot estimate a statewide pass-through effect.
- Evidence-bounded answer: the YoY Transport rate rose partly because its Sep-to-Oct 2025 comparator fell 0.55% while the 2026 index rose 0.14%. No Sep-to-Oct Chennai pump-price increase or CPI personal-fuel subindex increase is observed. The small Transport group increase and its causes are not fully decomposed by the available records.
- Limitations: no state-wide retail fuel price series, taxes/margins, fares, freight charges, household spending or contribution decomposition. The PPAC PDF was posted 6 Nov 2026 and retrieved 4 Dec; treat it as a retrospective source snapshot, not a live daily integration.
- Effort: approximately 2–3 engineer-days for a static evidence-backed slice reusing the captured WPI JSON and the already-present PPAC PDF, deterministic CPI checks and provenance. A durable PDF refresh/parser path needs separate review.
- By Dec 14: realistic if the reviewer accepts Chennai as contextual evidence for Tamil Nadu and the answer is explicitly a pass-through diagnostic, not a causal explanation.

### 2. Fallback — Kerala onion at reviewer-requested item granularity

- Natural-language question: “Kerala onion inflation rose from September to October. Did observed state-average onion prices rise?”
- Verified CPI anchor: Kerala Combined Onion index 142.39 / YoY 117.96% in September final and 138.01 / 120.01% in October provisional. Index m/m fell 3.08% while the YoY rate rose 2.05 pp.
- Complementary dataset: Kerala DES Monthly Essential Commodities dataset 86. Monthly Onion big and Onion small averages, each with 31 complete observations May 2024–Nov 2026.
- Actual observations: Onion big Rs.61.46/kg to Rs.59.80 from Sep to Oct 2026; Onion small Rs.102.90 to Rs.119.62. Both have higher same-month YoY prices in October, but their m/m directions differ.
- Compatibility: best match to an item-level CPI question by state and month, but CPI Onion is not mapped to either grade or a documented combination.
- Limitations: no source-grade mapping, arrivals, wholesale prices, district dispersion or CPI quotations. Answers what the state average price series did; not why the year-over-year price level was elevated.
- Effort: approximately 1–2 engineer-days for a static read-only proof and deterministic comparisons. Less integration complexity than the PPAC PDF path.
- By Dec 14: realistic as the fallback if Chennai-to-state context is rejected. Keep big and small separate and do not label it causal.

### 3. Constrained cross-series guardrail — national onion CPI and WPI divergence

- Natural-language question: “Did national wholesale and consumer onion indices move together from September to October 2026?”
- Verified evidence: All India Combined CPI onion index rose 0.76% m/m and published YoY rose 8.09 pp; national WPI onion index fell 6.47% and WPI YoY index growth eased 10.94 pp.
- Compatibility: both monthly national series are actual and period-aligned, but they represent different baskets, populations and index bases.
- Limitations: no state, market, variety or lag controls. Descriptive divergence is not evidence of a causal relation.
- By Dec 14: possible as an additional verifier case, not a primary explanatory demo.

## Additional guardrail test

Kerala brinjal makes a useful contradiction test: CPI YoY rises from 1.42% to 2.47%, while the Kerala DES same-month price comparison changes from +1.65% to -3.37%. The system must disclose the mismatch; matching labels do not establish statistical equivalence.

## Rejected candidate

“Use national WPI onion to explain Tamil Nadu or Kerala onion CPI.” Reject as a local explanation: geography and wholesale/consumer measurement differ, and the targeted state-market data was not retrieved. DCA's 7 December all-India price snapshot likewise cannot substitute for Sep/Oct state observations.

## Primary recommendation and decision point

Use the Tamil Nadu fuel/transport path as the primary multi-source demonstration only if the reviewer accepts Chennai pump prices as contextual evidence for state CPI. It gives the strongest actual cross-dataset chain: WPI crude, observed city retail rates, and state CPI fuel/transport subindices. Present the direct pass-through as not observed for Sep–Oct, and explain the YoY rate change mechanically.

Use Kerala onion as the fallback if the reviewer prioritizes the item-level commodity example and a state-matched average price series. It is the cleaner state/item comparison but has only one complementary dataset and cannot explain the cause of the price level.
