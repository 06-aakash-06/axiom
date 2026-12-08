# Phase 6E evaluation

The full offline suite passed **88/88**, including 11 Phase 6E tests. The focused tests cover catalogue scope, missing and incompatible evidence, strict publication policy, typed validation, iterative recovery after a rejected model action, verified dependencies and overlapping reads, divergence, duplicate actions, budgets, evidence binding, confirmation, session isolation and reset. The preservation run checked historical evaluation and ledger manifests, 234 Phase 6A files, two Phase 6C source hashes and SQLite integrity. All six Phase 6D JSON exports reproduced byte for byte. [Offline run](offline-tests.log) · [Preservation](preservation.log) · [Entry point checks](entrypoints.log)

## Installed Qwen development runs

These were exposed development cases using the installed local Qwen 2.5 7B Instruct Q4 model. The nine-case suite includes four exposed Phase 6D questions and five coverage-generalisation cases. The manifests were hashed before their respective runs. The three-case follow-up was selected after the nine-case run exposed gaps in coverage of the requested evidence. These results do not estimate independent generalisation or natural-language acceptance.

| Run | Exact typed target | Verified native headline | Bound findings | Model calls | Tool calls | Termination |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| Initial protocol | 9/9 | 0/9 | 0 | 19 | 10 | 9 no-progress stops |
| Required first action | 9/9 | 0/9 | 0 | 61 | 262 | 7 round budgets, 2 abstentions |
| Reserved reporting round | 9/9 | 9/9 | 61 | 63 | 213 | 9 model finishes |
| Objective-priority follow-up | 3/3 | 3/3 | 30 | 21 | 95 | 3 model finishes |

In the initial protocol Qwen repeatedly returned an empty action list. The required-first-action protocol resolved that failure and executed source-bound calculations, but Qwen kept exploring until the round cap or abstained without selecting findings. The reserved reporting round yielded a verified headline in each case and met 20/22 manifest criteria. Qwen selected one primary result per run. The engine retained other verified results under deterministic ordering. Passenger-service movement was absent from that run's transport report, and the brinjal report had opposing annual movements without a verified relationship record. The targeted follow-up met 10/10 criteria, including both omissions. [V1 trace](live-v1.jsonl) · [V2 trace](live-v2.jsonl) · [V3 trace](live-v3.jsonl) · [Follow-up trace](live-followup.jsonl)

All 12 reporting runs used additional model-selected tools after seeing a verified calculation. In the brinjal follow-up Qwen chose annual growth from the DES levels and subsequently selected the relationship between the published CPI and derived DES movements. Scripted tests separately establish recovery after an invalid cross-geographical evidence selection and rejection of a fabricated result ID. The reporting runs had zero rejected tool invocations and zero unsupported numerical findings under the basic output binding audit. That audit checked all 91 reports against their verified source or calculation record and its observation IDs. Hypothesis assessments preserve their own evidence gaps. [Trace checks](trace-checks.log) · [Audit script](check_traces.py)

## Verified investigations

All cases compare September and October 2026. Figures rounded here are exact fractions in the traces.

| Target | Verified findings and boundaries | Reporting run |
| --- | --- | --- |
| Tamil Nadu Combined transport | Published YoY increased **0.72 pp**. The comparator diagnostic attributes **+0.1490 pp** to the current index movement and **+0.5753 pp** to the year-earlier index, under the numerator-first convention. National crude WPI rose **6.1754%**. Both Chennai pump series were flat, personal transport fuel CPI was flat, and passenger-service CPI rose **0.3241%**. The data challenge a simple contemporaneous local pump-price increase. Statewide exposure, landed crude costs and fare-setting remain unresolved. | Follow-up |
| Kerala Combined onion | Published YoY increased **2.05 pp** while CPI fell **3.0761%**. Current numerator and prior-year comparator effects were **−6.7044 pp** and **+8.7558 pp**. Big onion DES fell **2.7009%**, small onion DES rose **16.2488%**, and national onion WPI fell **6.4706%**. Grade and stage differences are retained. Supply and storage evidence are missing. | V3 |
| Kerala Combined brinjal | Published CPI annual inflation rose **1.05 pp** while DES annual price growth fell **5.0214 pp**. The verified relationship is directional divergence. National WPI's monthly level movement was **−7.0550%**. | Follow-up |
| All India Combined onion | Monthly CPI rose **0.7557%** while WPI fell **6.4706%**. The observed relationship preserves the consumer and wholesale constructs. Both Kerala DES grades were rejected for national use. | Follow-up |
| Maharashtra Urban clothing and footwear | Published YoY rose **0.77 pp**. Current index and prior-year comparator effects were **+0.4980 pp** and **+0.2729 pp**. No complementary evidence was used. | V3 |
| Rajasthan Rural furnishings, household equipment and routine household maintenance | Published YoY rose **1.12 pp**. The model found native component evidence and the comparator diagnostic was available. Import input costs lacked a qualified complementary series. | V3 |
| West Bengal Combined tomato | Published YoY rose **12.55 pp**. The comparator diagnostic replayed. Kerala DES was excluded because a state retail price cannot measure another state's scope. The local supply mechanism remains unresolved. | V3 |
| Kerala Rural tomato | CPI rose **18.7908%** and Kerala DES tomato rose **21.2900%** over the monthly window. This is descriptive alignment of separate constructs. The DES sample does not identify rural household prices. | V3 |
| Maharashtra Urban petrol | CPI index and Mumbai city pump petrol were both flat over the monthly window. Other PPAC geographies and daily frequencies were excluded. | V3 |

## Parallel execution

In the transport follow-up, September Chennai petrol retrieval `t19` ran from **18.646352417 s** to **19.644358667 s** after tool instrumentation started. Independent September Tamil Nadu CPI petrol retrieval `t25` ran from **18.786141958 s** to **18.869912625 s**. The overlap was **83.771 ms**. Both were verified and both depended on `t1` discovery rather than on one another. The nine-case reporting run logged 15 overlapping cross-dataset retrieval pairs. The focused follow-up logged 29. These are pair counts, which can count one call in multiple overlapping pairs. The recorded interval shows concurrent work. No serial benchmark was run and no latency improvement was measured. [Follow-up timings](live-followup-metrics.log) · [V3 timings](live-v3-metrics.log)

The nine reporting runs each used seven model calls, with 13–32 tool calls and end-to-end latency of 14.459–49.680 s. The three focus runs each used seven model calls, with 27–37 tools and latency of 18.067–27.125 s. The traces retain the exact call records, token counts, action decisions and termination reasons. The separately confirmed CLI run used seven model calls and 25 tool calls, and finished with verified Kerala Rural tomato evidence. [CLI checks](entrypoints.log)
