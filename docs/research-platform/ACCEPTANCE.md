# Browser acceptance and generalization

The [main fixture](../../tests/research_acceptance/questions.json) froze 50 questions before execution. It includes six dataset families, native-scope changes, alternative phrasing, comparable and incompatible operations, follow-up statistical analysis, missing observations, ambiguity and unsupported causal and forecasting questions. The [supplemental fixture](../../tests/research_acceptance/supplemental.json) froze ten additional questions before their first execution.

The Chromium runner enters exact questions through the browser, clicks the live UI, waits for the actual job to finish, and downloads the exported JSON. The scorer checks expected status, operation, ordered native dataset/label/geography/measure, ordered periods, coverage, publisher replay evidence and selected numeric anchors. Raw exports retain exact interpretations, actual arguments, result and verification records, measured latency and termination. Each run has a distinct evidence folder.

| Run | Expected dispositions met | Substantive answers | Clarifications | Unsupported | Partial | Failed / budget |
|---|---:|---:|---:|---:|---:|---:|
| Native first run, 50 | 45 | 32 | 11 | 5 | 1 | 1 |
| Clean Docker first run after wording fixes, 50 | 47 | 33 | 8 | 6 | 1 | 2 |
| Supplemental Docker first run, 10 | 8 | 7 | 3 | 0 | 0 | 0 |
| **Final frozen Docker rerun, 50** | **48** | **34** | **8** | **6** | **1** | **1** |
| **Final supplemental Docker rerun, 10** | **10** | **9** | **1** | **0** | **0** | **0** |

The first run preserved C02 and P02 as missed substantive answers, P06 as an incorrect clarification, and M04 and M05 as unavailable observations. Generic wording fixes changed those first three dispositions in the clean Docker run. Docker exposed an overlapped PDF text layer in A01, which failed source replay before the parsing correction. The supplemental run surfaced two additional wording limitations, S05 and S08. The unchanged fixtures were rerun after the corresponding code fixes.

The final frozen suite delivered 34 substantive answers in 50 submissions (68%). It answered 34 of 36 cases originally specified as answerable. Both misses concerned unavailable Market Intelligence observations. Four unsupported checks matched expectations; the other two were the Market Intelligence coverage misses. The final supplemental run returned nine substantive answers in ten submissions, with one correct clarification. The score denominators include every submitted question. [Per-case results](scores.json)

## Native coverage failures

- M04 asks for three Punalur Arecanut months in April–June 2026. The captured native Punalur series has only May 2024.
- M05 asks for October 2026 Kochi first-quality dry Arecanut. The captured native Kochi series ends in August 2026.
- X07 intentionally spans known and unavailable statewide Tomato months and is separately reported as a partial result.
- X05 exceeds the 60-period budget. The planner stops before building the full calendar range.

The structured fallback and the optional model were tested separately from natural-language scores. The browser recovered a verified Chennai diesel result from an ambiguous query by selecting the exact native structured scope. A Qwen request produced one logged restatement and required confirmation before any value was retrieved. A second packaged run pointed at an unavailable model endpoint and exercised the correct recovery flow. A malformed API request returned HTTP 400. The initial and clean browser sessions each submitted their complete fixture serially in a single sustained session.

## Regression and conservation checks

The final repository regression suite passed 296 tests and 196 subtests, with one skip. The first isolated regression run recorded 11 failed test/subtest outcomes because the optional pinned Phase 9G.2 tokenizer cache was unavailable. The full rerun used the pre-existing checked cache and optional tokenizer dependency. Both regression logs remain in the evidence handoff.

The Transport controller replay rejected both original premature finish attempts. The 28-entry protected-file manifest and both previous evaluator archive checksums matched. The historical Git checkpoints and published research files were preserved.

## Selected generalization results

| Question (fixture ID) | Scope and verified result |
|---|---|
| W01 · What was WPI All Commodities in October 2026? | National 2022–23 index, 113.3 index points. |
| W04 · Calculate WPI inflation for Wheat in October 2026. | October 2025 to October 2026 in one national index series, +7.08042%. |
| P03 · Compare PPAC petrol prices in Delhi and Chennai on 2026-11-05. | Chennai minus Delhi, +₹5.65/litre. |
| M01 · What was the DES #85 price of Arecanut Ripe in Chengannur in October 2026? | Native published centre price, ₹5,985.71 per 1,000 count. |
| D03 · Show the mean DES #86 Tomato prices from January 2026 to June 2026. | Six published monthly statewide prices. Mean ₹42.7667/kg and range ₹30.76–₹53.01/kg. |
| A03 · Compare Kerala Agricultural Statistics 2024-25 Coconut yield in Alappuzha and Kollam. | Kollam minus Alappuzha, +444 nuts/hectare. |
| S09 · Correlate CPI Cabbage with DES #86 Cabbage monthly changes in Kerala Combined Current from January 2025 to October 2026. | 21 monthly changes per series. Pearson r = 0.8923. |

## Reproduce

Install the private v1 data bundle and start Compose. Install Playwright into a test-only environment and supply its module location if it is outside the checkout. Use the same browser path for both fixtures.

```sh
npm install --no-save playwright@1.65.2
npx playwright install chromium
node tests/research_acceptance/run.cjs http://127.0.0.1:8765 ./outputs/acceptance
node tests/research_acceptance/run.cjs http://127.0.0.1:8765 ./outputs/supplemental \
  tests/research_acceptance/supplemental.json
node tests/research_acceptance/operations.cjs http://127.0.0.1:8765 ./outputs/operational
```

The benchmark evidence is self-run on the development Mac. The packaged Linux ARM64 service was tested from a clean clone. A separate evaluator-machine trial remains pending.
