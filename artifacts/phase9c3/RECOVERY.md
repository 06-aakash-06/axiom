# Phase 9C.3 — Live Recovery Record

## Frozen inputs and runtime

Both packets targeted `coconut` against `phase9c2-structure-v2`, projection `projection:c8542520113772989ce6e13af0831a0d65dc3a4f67949fc7b33bcfc3c5d53ef1`. That projection contains **2,161 source terms**, **1,801 publisher hierarchy edges**, and six pinned source captures. Existing CPI and economic catalogue databases were read in place.

The installed runtime was Ollama `qwen3:8b-q4_K_M`, digest `500a1f067a9f782620b40bee6f7b0c89e17ae61f686b92c24933e4ca4b2b8b41`, provisionally selected in the Phase 9C.2 bounded screen. Both agents used context 8,192, temperature 0, seed 719, 180-second timeout, and zero retries. Trial 1 allowed 500 output tokens; Trial 2 allowed 1,024. The trial runner froze the packet/model/projection, wrote new append-only JSONL files, and checked aggregate calls against the 12-call phase ceiling.

The preserved Phase 9C.2 model screen used 9 calls total: Qwen 3/15 and Gemma 4 E2B 6/15. Qwen's 3 outputs parsed but none of its actions were executed in that screen; model time was 63.316 seconds. Gemma had 5/6 parse-valid responses, executed 3 term inspections, and produced two malformed proposals plus one truncated response; model time was 76.016 seconds. Qwen was chosen provisionally for lower mean screen wall time (21.455 versus 25.630 seconds per packet), not because semantic proposal quality had passed. The prior Phase 9C.2 live tranche then produced 8 parse-valid responses, executed 4 metadata inspections, and emitted 4 malformed proposals, with zero claims, adjudications, or candidates. See the original [Phase 9C.2 evaluation](../phase9c2/EVALUATION.md) for its frozen denominators and raw traces.

## Trial results

| Trial | Explorer / adjudicator calls | Tool calls | Inference / wall time | Outcome |
| --- | ---: | ---: | ---: | --- |
| Corrected prompt, projection v2, original proposal contract | 2 / 0 | 2 | 55.826 s / 56.176 s | Inspected Coconut, then emitted an incomplete `denotes` proposal; no claim. |
| Compact typed contract and 1,024-token budget | 2 / 0 | 3 | 22.298 s / 22.401 s | Inspected Coconut, then emitted an invalid endpoint; tool rejected it; no claim. |
| **Total** | **4 / 0** | **5** | **78.124 s inference** | **0 claims, 0 adjudications, 0 candidates** |

Trial 1 call latencies were 27.969 s and 27.857 s. The second response supplied `subject_id`, relation, and obligations but omitted the required object and rationale. It also asserted two obligations as satisfied based on one metadata record. The old action-only root schema let the response parse; the tool gateway rejected it before claim creation. This matches a schema-compliance failure under a verbose, long-identity contract. The trial stopped on that first malformed proposal.

Trial 2 call latencies were 9.831 s and 12.467 s. Qwen chose the `Coconut` term in `kerala_agriculture`, inspected it, and received publisher label, code, units, measures, geography, and a short `E0` evidence handle. It returned a complete-shaped proposal with a `T0` subject and a declared `N0` concept, but set the `denotes` object to `E0`. Its interpretation said the source term denotes “the metadata entry E0”; its concept definition (“A tropical tree known for its hard shell and the fruit it produces”) was not grounded in the returned publisher fields. It also requested missing comparison evidence, supplied no obligation support, and made no counterexample request. The compact compiler rejected `E0` as an unknown source-term handle before saving a claim. The output budget was not exhausted.

## Diagnosis and bounded repair

The two failures differ. Trial 1 was chiefly schema completeness and output overhead. Trial 2 complied with the required proposal shape but confused evidence identity with the semantic endpoint and over-interpreted sparse metadata. This points primarily to **semantic endpoint/type confusion**, with schema compliance still contributing to Trial 1; it does not demonstrate a latency bottleneck. Trial 2's safer behavior (rejection before claim creation) is a pipeline integrity result, not semantic success.

The focused follow-up change constrains proposal endpoints to `T#` source terms or `N0`/`N1` concepts in the parser schema and validator. It additionally enforces `denotes` as term-to-concept and `potentially_influences` as concept-to-concept, with the same checks in the proposal compiler. A fixture now checks the exact `T0` to `E0` error at both boundaries. This patch was made after Trial 2 and is **not live-verified**; no further local inference was run after the two first-malformed-proposal stops.

The compact contract removes repeated native IDs/digests from model output, deterministically expands aliases and administrative fields, and represents model obligation support as `model_asserted`. Omitted support remains `missing`; a content digest or a model-provided state is not independent evidence that an obligation is semantically sufficient. The coordinator reserves up to two calls for adjudication and counterexample reconsideration.

## Escalation

The local model did not produce a usable claim after the two bounded trials. Do not use the remaining phase allowance to launch more local retries. The smallest justified next experiment is a **single hosted semantic model, one frozen coconut packet, the repaired typed schemas, and at most six calls including adjudication and any requested counterexample**. Keep the projection, packet, stopping rule, and evidence checks fixed, and record latency and failure category. This proposal is not an authorization to incur cost; no hosted request or model download was made.
