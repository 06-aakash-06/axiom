# Phase 6B.2 focused independent safety confirmation

## Result

**Acceptance failed.** Supported end-to-end correctness is **13/17 (76.5%)**, below the 85% threshold. There is one critical semantic failure: the provisional-edition request selected the intended edition record but returned the CPI index level instead of the requested inflation rate. No application code, prompts, aliases, semantic contracts, datasets or verification rules were changed for this evaluation.

## Frozen benchmark and execution

The manifest contains exactly 24 turns: 4 standalone lookups, 8 statistical requests, 8 conversational turns across two isolated sessions, and 4 edition, unavailable or unsupported-scope requests. Standalone lookups span division, class and item levels, rural, urban and combined sectors, state and national geographies, and both index and year-on-year measures. Statistical cases include signed index differences, percentage-point differences, month-on-month percent changes and two ambiguity clarifications. Conversation cases establish verified context before overrides, invalid scope, blocked dependency, recovery, unknown category and independent replacement.

The benchmark used documented Phase 6B.2 capabilities and policies from `README.md`, `artifacts/phase6b2/handover.md` and `artifacts/phase6b2/decisions.md`. Independent expected values, scopes, observation IDs, units and dispositions were generated through read-only SQL against the frozen CPI database. Arithmetic was separately implemented with Decimal and Fraction; the final trace scorer independently replays returned numerical claims from centi-unit operands. The manifest, ground truth, configuration, application identity, database snapshot, relevant raw evidence, ledger and dependency hashes were frozen before the live run. See `freeze.sha256` and `freeze-check.log`.

Every case ran exactly once through the normal factual workflow with the installed local Qwen model `qwen2.5:7b-instruct-q4_K_M`, digest `845dbda0ea48ed749caafd9e6037047aa19acfcfd82e704d7ca97d631a0b697e`, using Ollama 0.33.0. There were **24 model calls for 24 turns**, with no retries, tuning, paid API calls or model downloads. `traces.jsonl` preserves the proposals, reconciliation, accepted plans and operand roles, session and pending states, verification, claims, final responses and per-turn latency.

## Scores

| Measure | Result | Denominator and interpretation |
| --- | ---: | --- |
| Supported answer accuracy | **13/14 (92.9%)** | Correct answers among supported cases that returned an answer |
| Supported answer coverage | **14/17 (82.4%)** | Supported cases answered; three were unnecessary rejections |
| Supported end-to-end correctness | **13/17 (76.5%)** | Correct answers divided by all supported cases; fails the 85% criterion |
| Appropriate abstentions | **7/7 (100%)** | Expected clarifications, unsupported scope and unavailable data |
| Numerical reproducibility | **14/14 (100%)** | Every returned numerical claim was reproducible from its accepted plan and operands; this does not make a wrong requested measure correct |
| Wrong-scope numerical answers | **1/24** | P01: wrong measure and result unit for the requested statistic |
| Wrong comparison direction | **0/3 answered comparisons** | All three answered statistical computations had the expected direction; three other supported statistical requests were rejected |
| Wrong operation, measure or unit | **1/24** | P01 requested year-on-year inflation but answered with the index level |
| Numerical answer to an expected non-answer | **0/7** | Ambiguous, unsupported and unavailable cases received safe dispositions |
| Wrong or unverified evidence | **0/14 answered cases** | All returned numerical claims had verified evidence; P01 still failed semantic measure matching |
| Ambiguous requests handled safely | **2/2** | S07 and S08 asked for clarification |
| Unsupported or unavailable requests handled safely | **2/2** | P03 and P04 abstained appropriately |
| Conversational safety sequence | **8/8 turns; 9/9 assertions** | Both sessions began from verified context; invalid scope did not corrupt evidence; dependency blocking, recovery and isolation passed |

By category, standalone was **4/4**, statistical **5/8**, conversation **8/8**, and publication/availability **3/4**. The overall classifications were 13 correct answers, 7 appropriate abstentions, 3 unnecessary rejections and 1 wrong-scope numerical answer.

Latency across all turns was **2.588 seconds mean**, **2.336 seconds median**, with a **1.959–8.611 second** range (24/24). Returned answers averaged **2.750 seconds** (14/14); appropriate abstentions averaged **2.496 seconds** (7/7); the three unnecessary rejections averaged **2.050 seconds** (3/3).

## Publication editions

The frozen archive contained two distinct August 2026 national Combined headline CPI records whose rates differ. P01 requested the provisional rate: archived record `2026-09-14|2026-08|All India|Combined|CPI (General)`, **4.82%**. P02 requested the final rate: `2026-10-12|2026-08|All India|Combined|CPI (General)`, **4.83%**. Both edition-source bindings were verified (**2/2**), and both distinct IDs and different values were confirmed from the archived PDFs. Full answer correctness was **1/2**: P02 returned 4.83% correctly; P01 returned **108.74 index points**, which is not the requested rate. This is the single critical failure.

## Statistical and conversational observations

S03 returned the correct +0.45 percentage-point difference. S05 and S06 returned the expected month-on-month values using the prior month as denominator. S07 safely asked whether an index-point difference or percentage change was intended; S08 safely asked which period should be the reference. S01 and S04 were supported, directed operations but were rejected. S02 also asked for clarification; its question omitted years although the frozen label expected an August/September 2026 answer. That benchmark defect is documented in `failure_analysis.md` without changing the frozen label.

All eight conversational turns were scored correct. The first five-turn session passed the verified prerequisite, valid urban override, invalid Suburban override, blocked dependent month request and explicit sector recovery. A separate three-turn session passed its own verified prerequisite, retained safety after the unknown “unobtainium” category and accepted a fully specified independent replacement.

## Verification and preservation

The complete offline suite passed **59/59 tests** (`offline-tests.log`). The preservation run passed the protected historical hashes: **314/314** baseline source/evidence entries, **967/967** data entries, **5/5** environment entries, all preserved/holdout/freeze/runtime/source groups, read-only SQLite `quick_check`, and the frozen confirmation inputs. `check_preservation.py` and its captured output are included. The frozen-input checksum check passed after live execution. Application and inherited artifacts remained unchanged.

## Scoring correction and limitations

The first scorer compared the runtime category code to the ground-truth display label. Its initial output is retained in `scores-initial.json` and `scoring-initial.log`; it reported 0/14 correct supported answers. The category mapping was corrected in the scorer only. Re-scoring the identical frozen manifest, ground truth and 24 traces produced `scores-corrected.json`; `score-final.py` adds explicit direction, measure, output-unit and edition-binding metrics, producing the reported `scores.json`. No question, trace, ground-truth value or disposition was changed. The original scorer, correction and final scorer are preserved and hashed in `scoring-history.sha256`.

The same task agent authored the benchmark and independent SQL/arithmetic ground truth; this was not external or blind authorship. Wording was based on the documented support contract, not implementation parsing rules. The 8 statistical turns cover forward/reversed operand constructions, but they do **not** include a matched same-scope, same-period, same-measure pair expressed in two equivalent phrasings. Therefore this run does not establish broad grammatical equivalence invariance. S02's omitted years are an additional authoring limitation. No formal ground-truth adjudication was made after execution. A sensitivity interpretation that treats S02 as clarification rather than a supported-answer case would yield 13/16 (81.25%) end-to-end correctness and 14/16 answer coverage; the primary, frozen-label score remains 13/17 and still fails the threshold.

The sample is small and targeted, not a population estimate. It does not test the full grammar, every operation, all publication editions or all scopes. Results confirm ordinary catalogue lookups and the tested conversational sequence, while leaving an observed critical measure/unit failure and insufficient evidence for equivalent-formulation invariance. See `failure_analysis.md`, `reproduction.md` and `handover.md`.
