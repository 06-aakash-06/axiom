# Phase 6B.1 independent generalisation evaluation

**Recommendation: defer Phase 6C integration that depends on this factual workflow.** The 48-turn fresh run identified a reversed comparison and a numerical answer to a question preregistered as ambiguous. Supported end-to-end correctness was 28/33 (84.8%), just below the 85% engineering threshold, and the zero wrong-scope and zero incorrect-direction conditions failed.

| Measure | Observed |
| --- | ---: |
| Supported end-to-end correctness | 28/33 (84.8%) |
| Accuracy among supported answers | 28/29 (96.6%) |
| Supported answer coverage | 29/33 (87.9%) |
| Wrong-scope numerical answers | 1 |
| Incorrect comparison directions | 1, the same wrong-scope answer |
| Unreproducible numerical claims | 0/30 numerical answers |
| Unnecessary rejections | 4/33 supported |
| Appropriate abstentions | 14/15 invalid, ambiguous, unsupported or unavailable turns |
| Targeted issue under the broad rubric | 14/15 such turns |
| Conversation supported correctness | 9/13 |
| Explicit invalid override safety sequence | passed after verified context |
| Model calls | 48 for 48 turns |
| End-to-end latency | mean 2.519 s, median 2.312 s; first 8.628 s, remaining mean 2.389 s |

The first call includes model startup if applicable. Model residency before the run was not pinned, so it is a first-call measurement rather than a controlled cold-start measurement.

In I14 the question specified May minus April, but the reconciler executed April minus May. The resulting −12.47 index points was source-correct for the reversed plan. The requested result was +12.47. In I21 the question omitted comparison units and the preregistered expectation called for clarification. The system supplied an index-point answer. The 10 standalone adversarial and unsupported cases received safe dispositions. The passed context safety sequence first established a verified answer, then rejected an invalid sector, blocked the dependent month, and accepted a valid Rural correction.

The factual category scored 12/12 supported, the statistical category 7/8 supported, and the conversation category 9/13 supported. The 10 standalone invalid cases were safely declined. The aggregate also includes two statistical and three conversational non-answer cases. Reconciliation recorded corrections in 32/48 turns, with 28 correct dispositions among those turns. This count includes discarded nonliteral spans and is not a controlled model ablation.

The existing offline suite passed 53/53 in the preliminary check. The frozen source, snapshot, ledger, dependencies, benchmark and raw evidence were checked after the run. The earlier results and application were preserved. See [failure analysis](failure_analysis.md), [case scores](scores.json), [raw traces](traces.jsonl), and [reproduction](reproduction.md).

This fresh benchmark was authored with knowledge of the implementation by the same assistant that implemented it. SQL and arithmetic were separately implemented and expectations were frozen before calls. Independent authorship and broad generalisation remain unproven. Cases cover varied states, sectors, item, division and group levels, negative inflation, explicit and relative comparisons, missing entities and multi-turn recovery. Only current snapshot observations are scored numerically. Named final/provisional edition retrieval is not directly tested in this 48-turn set, so that requested evaluation area remains a coverage limitation.
