# Phase 6B.1 evaluation

The 36 original Phase 6B questions were exposed during diagnosis. This is a regression check against the preserved read-only SQL ground truth and the previously published H36 adjudication. H36 counts as supported because bare CPI specifies the index under the documented default scope. The preregistered files, adjudication, original scores, raw traces, and failure analysis remain unchanged. The phase made one live pass over the 36-case regression after an initial 15-turn development pass and one confirmation pass on those same development turns.

| Metric | Phase 6B original, adjudicated | Phase 6B.1 exposed regression |
| --- | ---: | ---: |
| Supported end-to-end correctness | 12/26 (46.2%) | 26/26 (100%) |
| Supported answer accuracy | 12/13 (92.3%) | 26/26 (100%) |
| Supported answer coverage | 13/26 (50.0%) | 26/26 (100%) |
| Unnecessary rejections | 13 | 0 |
| Wrong-scope numerical answers | 1 | 0 |
| Wrong-operation or wrong-measure answers | 0 | 0 |
| Observed unreproducible numerical claims | 0 | 0 |
| Appropriate abstention on invalid/unsupported cases | 10/10 | 10/10 |
| Declines that targeted the relevant issue under the current rubric | 6/10 | 9/10 |
| Conversation turns correct, including the invalid turn | 5/10 | 10/10 |
| Mean end-to-end latency | 2.960 s | 2.269 s |
| Median end-to-end latency | 2.740 s | 2.262 s |
| Model calls for 36 turns | 36 | 36 |
| Offline tests | 42/42 | 53/53 |
| Protected historical artefacts | 7/7 | 7/7 |

Accuracy uses supported answers as its denominator, coverage uses supported questions, and end-to-end correctness needs the right scope, operation, value, evidence rows, and vintage. Numerical grounding on the revised run independently reconstructed each of the 26 answers from frozen SQLite observation IDs and the stated calculation. Wrong scope and numerical reproducibility were evaluated separately. Decline quality uses relevant-field or capability keywords. H34 and H35 pass this rubric with a general unsupported-operation message, so the 9/10 should be interpreted as issue targeting under that rubric.

The reconciliation trace recorded at least one correction in 28/36 turns, all of which had the correct evaluation disposition. Corrections include discarding invented spans that would have blocked the old workflow, and can coexist with a correct abstention. All 13 previous unnecessary rejections became correct verified answers. H19 changed from a source-correct but semantically wrong Combined result to the expected Rural result. Deterministic reconciliation averaged 0.000826 seconds on turns with recorded corrections. No second model calls were made. The legacy run included first-call model loading and the revised run followed a live development pass, so the latency difference is descriptive. The engineering targets of at least 85% supported correctness, zero wrong-scope or fabricated numbers, and explicit conversational memory safety were met on the exposed regression and scripted checks.

## Remaining failure analysis

- H33, “What was CPI?”, was safely declined. The model suggested clarification and the final response asked for a statistic and scope generically. A targeted response should identify the missing reference month and year.
- In the initial live development pass, Qwen sometimes returned a generic clarification despite an explicit and uniquely valid conversational correction. The confirmation pass exercised a general rule for conclusive short overrides, recovered both live conversations, and preserved both captures. The proposed change remained auditable as an override of the model's disposition.
- D08 in both live development runs remained unresolved. Qwen chose MoM for “How much higher was the potato CPI in Gujarat in June 2026 than May 2026?” The wording omits units, so the accepted plan did not guess percent or points. The message asks whether a difference was intended and could name both units more plainly. The scripted model test demonstrates that a grounded model proposal can supply the bounded difference interpretation. The live result does not establish how often Qwen will get more complex intent right.
- D12 safely exposed a genuine catalogue collision. “Clothing materials” identifies a class, subclass, and item with identical labels. The message asked for one category without listing the colliding levels. Other development declines covered invalid months, an unknown commodity, and unsupported cross-geography comparisons.
- The regression revisits known failures, uses one pinned publication snapshot and one model setup, and is too small and exposed for a generalization claim. Complex references and language outside the constraint recognizers remain risks. Fresh evaluation should examine missed constraints, comparison direction and units, archive ambiguity, and context switches around failed turns.

## Live development transcripts

Values below are index points or published YoY percentages as indicated. Full typed proposals, constraint origins, accepted scopes, source replay verdicts, and pending state appear in `development-confirmation/traces.jsonl`.

| Turn | User | Observed result |
| --- | --- | --- |
| D01 | Give the combined rice CPI index in Assam in June 2026. | 107.04 index points, Assam Combined, June 2026 |
| D02 | Urban instead, please. | 104.70 index points, Assam Urban, June 2026 |
| D03 | And in September 2026? | 110.28 index points, Assam Urban, September 2026 |
| D04 | What was potato inflation in Gujarat Combined in August 2026? | 5.09% YoY, Gujarat Combined, August 2026 |
| D05 | What about suburban? | “Choose a supported sector: Rural, Urban or Combined.” No numerical claim. |
| D06 | And in September 2026? | The previous sector request is still unresolved. No numerical claim. |
| D07 | Rural instead. | −4.10% YoY, Gujarat Rural, September 2026 |

The CLI smoke repeated the first conversation and verified that `/reset` cleared context. The real HTTP smoke verified the six existing local routes. A separate HTTP chat test covered scope, invalid override, dependent refusal, correction, cookie isolation, and reset using the local model.
