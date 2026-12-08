# Phase 6B.2 executed evaluation

The existing local Qwen model was used for one pass of each frozen exposed benchmark and the small direction and edition checks. The model digest matches the Phase 6B.1 holdout. The benchmarks are regression evidence because the implementation was informed by their known failures.

| Metric | 48-turn Phase 6B.1 | 48-turn Phase 6B.2 | 36-turn Phase 6B.1 replay | 36-turn Phase 6B.2 replay |
| --- | ---: | ---: | ---: | ---: |
| Supported end-to-end correctness | 28/33 | **33/33** | 26/26 | **25/26** |
| Accuracy among supported answers | 28/29 | **33/33** | 26/26 | **25/25** |
| Supported answer coverage | 29/33 | 33/33 | 26/26 | 25/26 |
| Appropriate abstentions | 14/15 | **15/15** | 10/10 | **10/10** |
| Numerical reproducibility | 30/30 | **33/33** | 26/26 | **25/25** |
| Wrong-scope numerical answers | 1 | **0** | 0 | **0** |
| Unsafe answers to invalid or ambiguous requests | 1 | **0** | 0 | **0** |
| Rejections labelled unnecessary by frozen scorer | 4 | **0** | 0 | **1** |

The original Phase 6B 36-turn run scored 12/26 supported end-to-end and 12/13 among supported answers after its published H36 adjudication. The 36-turn baseline column uses the later Phase 6B.1 replay for a direct before-versus-after comparison. The 36-turn loss is H13, which expects index points for an unspecified change. Both frozen scorers and the adjudication were retained. Phase 6B.2 deliberately asks the user to choose the mathematical unit.

The 48-turn replay retained 12/12 standalone factual correctness. I14 used May 107.68 as the reference and April 95.21 as the baseline and returned **+12.47 index points**. I21 asked for index points or percentage change with zero claims. I24 kept the Punjab May rice index and changed the sector to Urban. I25 changed the state to Haryana, I26 switched to published inflation, and I27 then changed the category to potato. I36 correctly applied Rural after I35 had replaced the rejected context. I28–I31 established the prerequisite verified scope, declined Suburban, blocked the dependent month and applied Rural to the pending July period. The 36-turn replay retained **10/10** conversation continuity under the frozen rubric.

The focused live direction check passed **4/4**. Haryana Urban carrot CPI gave +12.47 and −12.47 index points under equivalent and reversed formulations. Punjab Rural rice CPI gave +1.69 and −1.69 using forward and reversed date roles. Each operand verified. The initial manual check used the Punjab Combined difference for the Rural case. The final checker queried exact scopes and operands directly from SQLite without rerunning the model.

The two named-edition checks both answered **5.54%** for September 2026 national headline inflation. The final answer used the November 12 publication and the provisional answer used the October 12 publication. Each selected a distinct archived observation ID with an `as_issued` vintage and passed source verification. Equal displayed values did not collapse the edition evidence.

## Automated and preservation checks

- **59/59** complete offline tests, including **24/24** factual tests and six new targeted test methods. The metamorphic test runs 20 scope-and-grammar subcases across two commodities, geographies and date pairs.
- **4/4** cached-source CPI reference checks and **4/4** live-source CPI reference checks. The separate live run stored its responses in an ignored timestamped directory.
- **5/5** Phase 4 loopback route checks. All historical digest groups, the Phase 6B.2 runtime hash check and read-only SQLite integrity passed. Protected tracked artifacts and data match the pinned predecessor.
- The logs retain the initial predecessor-assertion failures and the first focused test assertion failure. Those records predate the successful final test execution.

## Limits

The grammar covers the documented links and can safely reject other phrasings, ambiguous cross-year date shorthand and unsupported scopes. It shares parsing rules across reconciliation and semantic replay, so passing replay is evidence against plan corruption and assignment drift, with coverage limited by the parser's ability to understand the wording. Percentage change remains the adjacent-month index operation. The four reference checks and two archived editions cover the tested publications and scopes. These exposed cases do not estimate fresh generalization.
