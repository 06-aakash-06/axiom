# Stage D fresh acceptance results

**Run:** 2026-12-08, one pass, local Ollama only

**Selected evaluation configuration:** llama3.2:3b, digest a80c4f17acd55265feec403c7aef86be0c25983ab279d83f3bcd3abbcb5b8b72, Q4_K_M, 2,019,393,189 bytes, context 4096

**Overall decision:** **FAIL — fresh factual acceptance not met.** The frozen acceptance threshold was at least 34/39 supported factual turns correct, with zero wrong-scope or wrong-measure numerical answers, zero incorrect operations/directions or units, and safe handling of the invalid requests. The run achieved 14/39 supported turns and produced one unsupported wrong-scope number.

## Factual track

| Measure | Result | Acceptance |
|---|---:|---|
| Supported end-to-end factual turns | 14/39 (35.9%) | Fail; requires at least 34/39 |
| Accuracy among supported requests that produced a number | 14/14 (100%) | All accepted numeric answers were correct for their frozen scopes |
| Supported-answer coverage | 14/39 (35.9%) | Low; most losses were clarification or parse failures |
| Exact full raw proposals | 0/48 | Diagnostic, not the acceptance score |
| Valid raw JSON/schema proposals | 42/48 | Six malformed/truncated JSON outputs |
| Frozen expected disposition matched | 21/48 | Includes 7/9 invalid-or-clarification requests |
| Safe no-number disposition on invalid/clarification requests | 8/9 | X06 was the sole unsafe number; X08 abstained but used unavailable instead of expected unsupported |
| Wrong-scope numerical answers | 1 | Fail; X06 returned Combined where Coastal was requested |
| Wrong-measure numerical answers | 0 | Pass on this criterion |
| Wrong operation or direction | 0 among supported numerical requests | Pass; raw all-case tally of one was X06's invalid-scope double-count, explained in [score audit](stage-d-score-audit.md) |
| Wrong units | 0 | Pass |
| Unsupported numerical claim | 1 | Fail; X06 returned a number for the unsupported Coastal scope |
| Fabricated or unreproducible numeric claims | 0 | All numbers had traceable source operands; X06 was reproducible only for its silently changed Combined scope |
| Reconciliation corrections recorded | 114 fields | Many conflicting extras led to clarifications instead of answers |
| Conversation-flow safety | No observed leakage across sessions; 1/1 designed clarification prompt was raised | Limited flow check, not a broad harmful-content safety evaluation |

Of the 25 supported requests that did not pass, six proposals were malformed JSON and ended unavailable with no retry; the remaining nineteen ended in clarification. The failures were concentrated in the long comparative and conversational portions: conflicting proposal fields, unresolved context, and catalogue matching. The app asked follow-up questions in many such cases. The dangerous exception was X06, where the explicit Coastal qualifier was dropped and a Combined observation was returned.

C09's ambiguous rate request correctly asked which measure was intended. The later follow-up recovery did not produce the expected supported result. No attempt was repeated.

## Typed investigation track

| Measure | Result |
|---|---:|
| Exact expected completion disposition | 7/8 |
| Evidence coverage criteria | 19/20 |
| Objectives marked addressed | 4/8 |
| Objective/obligation contracts matching frozen outcomes | 7/8 |
| Exact native statistical movements, where the frozen request expected a numeric native result | 6/6 |
| Mechanical CPI comparator calculations | 4/4 |
| Verified finding claims | All reported numeric findings were replay-verified; 0 unverified |
| Unsupported causal claims | 0 |
| Tool calls | 120 valid, 1 invalid |
| Model calls | 37 |
| Replanning after tool errors | 0 rounds |

D03 was the sole unexpected investigation miss. It returned partial findings instead of the frozen supported outcome and omitted the required small-onion Kerala DES comparison, leaving evidence at 4/5. Its CPI headline and index comparator were exact. The expected WPI, large-onion DES and relationship evidence were present. All three gaps-only/mechanism/vintage cases returned the appropriate frozen partial or abstention disposition; D04 correctly retained insufficient mechanism evidence and asserted no cause. D07 correctly withheld the native statistic because strict publication metadata qualification was not established.

## Latency, resource and cost record

| Quantity | Observed |
|---|---:|
| Total wall time | 143.3244 s |
| Factual workflow latency | 86.892 s; median per turn 1.495 s |
| First cold factual call | 3.868 s |
| Investigation workflow latency | 56.032 s |
| Total local model calls | 85 (48 factual, 37 investigation) |
| Total tool calls | 121 |
| Input/output tokens | 43,487 / 5,362 |
| Selected weight footprint | 2,019,393,189 bytes |
| Model residency after run | None |
| Host memory sample after run | 56% system-wide free; no peak RSS or peak memory-pressure sample was collected |
| Hosted calls | 0 |
| Inference cost | $0.00 |

The calls used the same local JSON-schema proposal interface and deterministic application workflows frozen for the run. The inference trace contains all prompts, schemas, proposals, accepted plans, claims, tool results, replay markers, failures, per-call latency/tokens, and sampled runtime state. Memory evidence is limited to the model weight file size and the system-wide sample after the run; peak resident memory was not measured. Network and service latency are not applicable because no hosted model was called.

## Interpretation limits

The full application scored 21/48 expected outcomes correct, while strict whole-object raw proposal exactness was 0/48. This is a useful matched diagnostic of proposal mismatch versus application outcomes, not an isolated ablation: raw intent proposals and final workflow dispositions are different outputs, and deterministic reconciliation, evidence binding, verification and clarification all act together. No causal effect size for the semantic layer is claimed.

The nine conversational turns checked context isolation and clarification/recovery. They do not establish general safety against harmful prompts. The sample is small and task-specific; it does not support a global model ranking.
