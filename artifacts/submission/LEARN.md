# Learning guide: understand and defend Axiom

Use this guide on December 13 before rehearsing the pitch. Budget about 90 minutes. Each section ends with a question to answer without reading the screen.

## 1. Keep the economic quantities distinct · 10 minutes

An index is a level on a base-year scale. A year-over-year rate compares an index with its value one year earlier. An index point is not a percentage point. “All India,” “Combined,” category, measure and release status are independent scope fields. October 2026 is provisional in the captured release; September is final.

The compact reviewer route verifies four scope/value pairs: All India General September 109.49 / 5.54%; All India General October 110.05 / 6.09%; All India Food and Beverages October 112.78 / 8.51%; and Tamil Nadu General October 111.01 / 7.29%. Each pair contains an index and published YoY rate.

**Practice:** explain why subtracting 6.09 from 110.05 is meaningless and why the Tamil Nadu value cannot be returned for an All India question.

## 2. Trace a result to the publisher · 15 minutes

Read `src/axiom/factual.py`, `src/axiom/data.py`, `src/axiom/registry.py` and `src/axiom/verifier.py`. Follow a typed query through scope, series binding, source capture, observation, verification and rendering. Inspect the source hash, row/PDF locator, release identity and operands. Then read `scripts/compact_reviewer.py`.

**Practice:** describe what happens if one public endpoint changes but the pinned as-issued PDF still matches. Name which check passes and which availability warning remains.

## 3. Learn Axiom’s evidence and governance model · 15 minutes

A term represents a publisher concept. A binding identifies a series and capture. An observation has a period and value. Evidence identifies the authority, locator and bytes. A claim proposes a relationship with limited authority. A graph version records which claims were approved. Deterministic checks can verify scope and evidence presence; only human review can authorize a semantic publication.

The historical fuel approval supports publisher-level source navigation. It does not establish the exact CPI input table, city quotation or aggregation lineage. The paddy successor remains pending. A shared commodity name is not a join key.

**Practice:** contrast MoSPI CPI Petrol (monthly index) with Chennai PPAC petrol (daily INR/litre). Explain why one does not identify the other’s source rows.

## 4. Interpret the economic study · 20 minutes

Read [economic results](../economic-mechanisms/RESULTS.md) and the methods section of [TECHNICAL.md](TECHNICAL.md). National WPI petrol and national CPI petrol have different transaction scopes. Their 21 aligned changes yield descriptive Pearson r = +0.0454; omitting the selected influential June 2026 observation yields r = −0.0325. The sign changes close to zero, so this capture offers little stable same-month signal.

For All India Combined Transport CPI, the September-to-October YoY rate rises 0.8374 percentage points. The numerator-first arithmetic attributes 0.1880 pp to the current index term and 0.6494 pp to the prior-year base term. This is the division’s own arithmetic, not petrol’s contribution or a causal estimate. The abnormal screen flags 0/36 months under its primary rule and 3/36 under calendar-month sensitivity. These retrospective flags are diagnostic-dependent, not predictions.

**Practice:** state one alternative explanation and the event-level evidence needed to distinguish it from a freight channel.

## 5. Explain persistent follow-ups and concurrency · 15 minutes

Read `src/axiom/investigation_memory.py`, `src/axiom/verified_aggregation.py` and `src/axiom/investigation_orchestration.py`. Verified facts persist separately from user statements. “Previous month” reuses the supported scope; “What about Kerala?” asks for a period or explicit same-period instruction. Independent read-only CPI tasks carry separate source receipts. Verified facts can be aggregated only after exact dependency checks. An unavailable task does not erase successful results.

The acceptance replay found overlapping tasks and matching verified serial and parallel results, with one unavailable task reported as a partial failure. It does not establish a speedup. The graph remains read-only. No product model calls are made by these commands.

**Practice:** explain what the 1.20 percentage-point October All India/Tamil Nadu difference means and why it does not resolve frozen N07, which concerns a different, still-gated same-geography comparison.

## 6. Understand the evaluation boundary · 10 minutes

The original 40-case benchmark remains frozen at 28 pass, 8 blocked, 1 not executed and 1 not applicable. The two retrospective model failures remain separate. N07 is blocked because its reviewed comparison rule is inactive. I01 needs fresh model evidence; G03 needs new human-approved relation and paired fresh reader evidence; H03 needs qualified independent human review. Zero inference was authorized, so those cases remain unresolved.

Read [TECHNICAL-QA.md](TECHNICAL-QA.md) and [independent acceptance](../independent_acceptance/REPORT.md). The supplemental adapter adds production-route observations without changing the frozen score.

**Practice:** distinguish deterministic replay, recorded model behavior, human-approved knowledge, statistical association, documented mechanism and unverified causal hypothesis.

## 7. Reproduce and rehearse · 15 minutes

Run `scripts/compact_reviewer.sh`. Show the eight CPI values, recorded approval reference, six path evidence references and Chennai PPAC reading. The compact setup is the live presentation route. The integrated economic study and concurrent batch require the authorized full-data captures and should be shown from their recorded receipts, not improvised from a compact checkout.

Use [PITCH.md](PITCH.md) and [DEMO.md](DEMO.md). Personalize the contribution statement and disclose AI implementation/evaluation assistance. State that the historic fuel relationship was approved by a human. Keep the captions visible and have the terminal receipt ready if a live page is unavailable.
