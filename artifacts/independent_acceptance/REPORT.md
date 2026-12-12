# Independent acceptance and integration report

**Result:** baseline no-regression gate passed; overall frozen benchmark remains **PARTIAL** because its original blocked and unexecuted cases are preserved. The supplemental full-data production-route checks passed in a separate score scope. This is a bounded acceptance result, not universal correctness.

## Frozen benchmark

The 40-case inventory, expected outcomes, source fingerprints, baseline, excluded first diagnostic attempt and harness corrections are unchanged from acceptance freeze `995f971ebd7a16137a8554ea55bbec3d0ed99643`. Protected submission base: `4c72ba51b7d30f7170703e2fd87c2bf9c41f3271`. The original baseline counts are 28 pass, 8 blocked, 1 not executed and 1 not applicable; two retrospective model failures are outside that denominator.

The economic, orchestration, semantic and integrated product revisions were evaluated with the frozen runner in isolated checkouts. Each candidate recorded the same 28/8/1/1 counts and **zero regressions among the 28 prior passes**. The relevant exact heads are:

| Revision | Commit | Use in integration |
| --- | --- | --- |
| Economic mechanism investigation | `bbe9d28f2a54929c13da1bf64e267413f79abe27` | Integrated; source-bound association, sensitivity, abnormal screen, decomposition, evidence pathway and refusal controls |
| Persistent investigation and orchestration | `c83d8bef1dd5689c61f2792e1861fdd252ff8449` | Integrated; persistent verified findings, deterministic follow-up, concurrent read-only tasks and verified aggregation |
| Semantic completion experiment | `72b788b5042b7e7777c44c9e9ed6d821b4d5e94c` | Application changes excluded; negative experiment records preserved |
| Independent benchmark | `995f971ebd7a16137a8554ea55bbec3d0ed99643` | Frozen inventory, runner, expected outcomes, baseline and diagnostic correction retained |
| Integrated product code evaluated | `090802c2ab2431e07e3850a69cd298fa1c5d1c24` | Fresh-checkout frozen run; later changes are acceptance/material documentation and do not alter product code |

The integrated frozen run completed the compact setup in **8.042 seconds**; the first clean-checkout setup took **14.478 seconds**, both below the 900-second limit. All five pinned public inputs matched. Eight CPI index/rate values matched archive and API. The recorded fuel replay verified six evidence references and Chennai PPAC at ₹107.77/litre on 5 November 2026. The route made zero product-model calls and zero new human decisions. No frozen pass regressed.

## Frozen cases that remain open

| Case | Frozen status | Current evidence and reason |
| --- | --- | --- |
| N07 | Blocked | The expected same-geography 6.09 − 5.54 = 0.55 percentage-point calculation remains gated by an inactive reviewed comparison rule. No rule or approval was created. The separate 1.20 pp same-month geographic demonstration is not N07. |
| S06 | Blocked | Production association and scope replay ran on the exact full captures. The frozen semantic criterion also requires independent adjudication, which was not supplied. |
| S07 | Blocked | The specified leave-one-month sensitivity and abnormal calendar sensitivity replayed. The frozen robustness judgment remains open under its independent adjudication criterion. |
| S08 | Blocked | The declared primary and calendar-month screens replayed. The frozen interpretation criterion requires independent review of the diagnostic and its limits. |
| A02 | Blocked | The production session route verified an October CPI fact, a deterministic previous-month follow-up and clarification on geography change. It did not exercise every frozen adaptive-tool rejection criterion, so the original status is retained. |
| A04 | Blocked | The new production batch separately passed read-only scope/source checks, observed overlapping reads, verified aggregation and retained a partial failure. The frozen case status remains unchanged because its runner has no adapter for the new production contract. |
| I01 | Not executed | Fresh model evidence was prohibited by the zero-inference instruction. |
| G03 | Blocked | No new human-approved relationship or paired fresh reader evidence was authorized. |
| H03 | Blocked | No qualified independent human adjudication was assigned. |

These distinctions preserve the original scoring. A supplementary technical pass does not rewrite a frozen status or substitute for semantic, model or human evidence.

## Supplementary full-data adapter v1

The separately versioned [`supplemental_v1.py`](../../scripts/independent_acceptance/supplemental_v1.py) invokes actual integrated production entry points after checking prerequisites. The authorized local QA bundle matched CPI database SHA-256 `21d3c57753ad6f5fa68ee6323d5a4f536f3efe4c6616fd09bcdcfebe3e3bdf6a`, economic database SHA-256 `dad3ba4910ba412f872607bbb6bd39471cd563e69f5d9ea98ba93a398e801a2b`, and all 115 manifest-bound Phase 6A samples. Outputs omit local root and store paths.

| Production route | Direct observation |
| --- | --- |
| Economic study | Complete source and calculation replay; 21 aligned changes; r = +0.045443; leave-one-month r = −0.032456 after June 2026 removal; Transport CPI YoY rate change = 342725/409293 pp (about +0.8374 pp); primary abnormal screen 0/36; calendar sensitivity flags 3/36 (2020-04, 2020-09, 2021-05); authoritative graph unchanged. |
| Persistent session | Verified October All India CPI YoY 6.09%; “previous month” returned final September 5.54%; geography change required clarification; two verified findings were retained; graph not consulted. |
| Concurrent task batch | Actual serial and concurrent CLI runs returned the same verified outputs; two independent tasks overlapped; a valid same-month geographic difference of 1.20 pp replayed from two facts; an unavailable 2027 task remained failed and the aggregate reported partial success; zero graph writes. This does not claim speedup or resolve N07. |

The full adapter’s `results.json`, economic receipt, session replay and batch receipts are stored in `supplemental-v1/`. `results.json` records the adapter’s own SHA-256. Private SQLite stores and raw captures are excluded. The reported findings are descriptive and bounded to the named captures.

## Regression and reviewer path

The combined offline regression on the integrated product code passed **257 tests and 169 subtests in 143.62 seconds**. The run restored the authorized Phase 6A samples and isolated semantic projection first. `tests/test_references.py` was excluded because it queries the live official endpoint; `tests/test_phase9g2_context_budget.py` was excluded because its pinned local tokenizer was unavailable and no model downloads were allowed. A prior run without the necessary ignored fixtures failed 36 tests; those missing prerequisites were restored and the final run passed.

The compact reviewer command is separate from the full-data adapter. It requires neither the full capture bundle nor model inference. Fresh-checkout setup and source-pinned replay results are preserved in the integrated JSON report. The exact compact source captures used were copied from the existing authorized matching capture after verifying their hashes; no changed publisher bytes were accepted.

## Interpretation

The integrated revision satisfies the no-regression requirement and the new deterministic routes have direct production receipts. The frozen benchmark remains partial by design. Do not describe its 28 passes as a correctness percentage or as evidence of general model quality. The semantic experiment recorded 0/3 accepted construction cases and zero live graph uptake; its code is not in the product path. Association, anomaly screens and documented mechanisms do not establish causality. No paid services or new model inference were used.
