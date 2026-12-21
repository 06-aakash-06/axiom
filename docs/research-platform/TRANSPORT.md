# Transport investigation

## Original protected case

The submitted research evaluated assignment-layer CPI questions and a separate targeted Transport investigation. The submitted checkpoint remains `1d398e0`. The historical Transport receipt and completion protocol still reside in the repository, and the replayed controller rejected both recorded premature finish attempts. The original F03 finding and submission files are unchanged. [Submitted report](../../artifacts/submission/Axiom-Evaluation-Report.pdf) · [Original Transport results](../../artifacts/complete-agentic-slice/RESULTS.md)

## Fresh packaged run

> Did higher wholesale petrol prices explain the September-to-October 2026 rise in All India Combined Transport CPI inflation? Investigate what the official observations support, which publisher a CPI petrol auditor should consult, and whether a Chennai petrol quote from 5 November 2026 can establish what went into October's CPI.

The app ran inside a Debian Linux ARM64 container on the development Mac. Host-native Ollama 0.33.0 performed five model submissions using `ministral-3:8b-instruct-2512-q4_K_M`. The controlled run accepted all ten evidence obligations, had no outstanding obligations at finish, and retained graph version `graph:b2ceaa2aa958445392ef0d4cf2f10aed9d88c54d709a4bc48caa35f80213fa3a` throughout.

| Verified observation or computation | Fresh result |
|---|---|
| Index-implied Transport YoY change, September to October 2026 | 5.0069% to 5.8443%, a change of +0.8374 percentage points |
| Numerator-first accounting | +0.1880 points current-index term and +0.6494 points prior-year term |
| National WPI Petrol vs CPI Petrol monthly growth | Pearson r = +0.04544 across 21 aligned changes |
| Exclude June 2026, the highest absolute paired standardized product | Pearson r = −0.03246 across 20 changes |
| PPAC Chennai retail petrol, 5 November 2026 | ₹107.77/litre, page 1, layout line 16, column 4 |

The graph provided an approved publisher-level navigation relationship for PPAC. The exact city-to-national CPI input lineage stayed unresolved. The close-to-zero association and its sign change under the sensitivity check provide descriptive evidence. The negative control withheld the proposed exact input join and causal attribution.

| Measured model role | Decision | Wall time |
|---|---|---:|
| Planner | Start with national WPI–CPI association | 22.705 s |
| Reviewed graph reader | Use the reviewed publisher path and city observation as context | 8.295 s |
| Follow-up | Execute Transport CPI accounting | 2.941 s |
| Evidence-bound explanation | Emphasize accounting and retain the input lineage gap | 4.287 s |
| Negative control | Withhold city-to-national input join and attribution | 7.251 s |

Reproduce with the v1 data bundle and pinned model. Open **Live Demo**, run the Transport case, and expand **Model and tool trace**, **Controller**, and **Findings**. The **Demo** tab replays the original recorded run. Fresh browser screenshots and the full live receipt are available with the evaluator evidence handoff. Its receipt SHA-256 is `807d2a74443c37a4743b9c4492a93405eecf9ca87094927dbbb26fba6573c02d`.

- CPI base-2024 first release and methodology. [MoSPI first release](https://www.mospi.gov.in/uploads/latestreleasesfiles/1770893247472-Press%20Relase%20of%20CPI%20for%20Jan26.pdf)
- Daily metro fuel price table. [PPAC source](https://ppac.gov.in/uploads/page-images/1793944518_PP_9_a_DailyPriceMSHSD_Metro_06.11.2026.pdf)
