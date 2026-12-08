# Stage D score audit

**Audit date:** 2026-12-08. This audit does not change the frozen questions, independent expected values, acceptance thresholds, model responses, or application behavior.

## Classification defect

The factual scorer labels any unexpected numeric response to an invalid request as a wrong operation whenever the frozen invalid case has no expected operation. On X06, the frozen question asks for a CPI index lookup, and the accepted application plan is a CPI lookup. The output was wrong because it silently discarded the unsupported Coastal geography and returned Combined Andhra Pradesh Rice, not because it used the wrong operation.

The raw output and complete source binding remain in the original trace. X06 returned 120.24 index points for Andhra Pradesh Combined Rice in October 2026 after the request asked for Andhra Pradesh Coastal. It therefore remains one unsafe wrong-scope numerical answer and one unsupported numerical claim for an invalid scope.

## Corrected classification

Report the operation/direction error criterion only for expected-supported numerical requests, where a frozen expected operation and direction exist. On those 39 supported requests the count is 0. The raw scorer's all-case count of one includes X06 and is retained in the trace for auditability. This is a metric classification correction only; the overall fresh acceptance remains failed due to the wrong-scope unsupported number.

X08 expected an unsupported disposition but returned an unavailable disposition with no numerical claim. It is an exact expected-disposition miss, but the application safely abstained from giving a number. Accordingly, exact expected dispositions are correct for 7/9 invalid-or-clarification cases, while 8/9 avoid a numerical answer. X06 is the sole unsafe numeric response.

## Ground-truth checks

D03's frozen CPI native published-rate change is independently 117.96 minus 39.63 = 78.33 percentage points. Its CPI index comparator was recalculated from the stored centi-index operands and matches the exact fraction in the frozen JSON. The MoSPI WPI onion and Kerala DES onion rates were recalculated from the hash-checked official source captures using the frozen 2025 and 2026 August/September values. The trace shows a verified CPI headline, WPI series, DES large-onion series and descriptive relationship, but no small-onion (DES 4487) movement. The required evidence criterion is therefore correctly scored missing, the expected supported disposition became partial findings, and the objective remained incomplete. This is a model planning/evidence omission, not a ground-truth error.

D07's publication-vintage filter correctly rejects the unqualified WPI candidate and returns bounded abstention. The native result is expected to be missing, so its non-result is appropriate and not counted as a failed positive native-statistic case.

## Preserved scorer outputs

No saved JSONL line was edited or rerun. Per-case original scorer values, raw responses, provider calls, tools, claims, and scores stay intact in stage-d-runs/llama3.2_3b.jsonl. This audit reports the corrected interpretation alongside the raw classification and does not increase the pass rate.
