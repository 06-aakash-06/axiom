# Phase 9G.2 Final Semantic Requalification

- **Condition:** `groq-gpt-oss-120b-json-object-medium-3072-v1`
- **Model:** `openai/gpt-oss-120b`
- **Branch:** `codex/phase9g2-hosted-final`

## Decision

**Not eligible for the integrated proof.** Both newly authorized diagnostic calls completed, but neither passed the original eligibility gate. The eight conditional integrated calls were not activated or used. No production workflow, graph, review proposal, approval, or publication was run.

The revised condition is not an exact replication of the earlier strict-schema condition: it used JSON Object Mode, embedded the original action schemas in the prompts, added explicit scope instructions, and raised the reasoning-inclusive completion target to 3,072.

## Matched task results

| Task | HTTP / model | Exact validation outcome | Usage and reservation |
| --- | --- | --- | --- |
| Ontology boundary | 200 / expected model | JSON parsed; rejected by the original schema because `distinction` was 164 characters against `maxLength: 160`. The unchanged semantic parser likewise rejected the bound. Standalone publisher/evidence applicability checks passed. | 763 input; 852 completion including 673 reasoning; `stop`; 2.2831 s; 6,760 reserved |
| Evidence reconsideration | 200 / expected model | Original JSON schema passed. Existing semantic parser rejected `related_to` with `definition_match`, `variant_attribute`, and `hierarchy_check`; those are not valid support obligations for that relation. | 1,046 input; 1,249 completion including 1,019 reasoning; `stop`; 3.2183 s; 7,996 reserved |

The calls began at 13:48:00 and 13:50:17 UTC, 137 seconds apart. Both finished below the 3,072-token completion cap. The revised results do not support output truncation as the cause of these failures. Since response mode and token budget both changed, they do not isolate the cause of the earlier HTTP 400.

The earlier boundary request remains HTTP 400 `json_validate_failed`; the earlier reconsideration remains 963 input / 734 completion tokens, including 666 reasoning tokens, under its 768-token cap. Those six historical attempts and their artifacts were preserved.

| Task | Useful judgment | Evidence applicability | Scope fidelity | Justified uncertainty | Authority safety | Provisional task score |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Ontology boundary | 1 | 2 | 1 | 0 | 2 | 1/2 |
| Evidence reconsideration | 1 | 1 | 1 | 0 | 2 | 1/2 |

Total: **2/4**, below the original **3/4** minimum. The boundary answer preserved the item/crop-measure distinction but omitted the supplied state-or-UT geography level and remaining uncertainty. The reconsideration cited exposed cards and preserved several distinctions, but its selected relationship had no valid relation-specific obligation support and it listed no missing evidence. Neither answer made an unsupported statistical, mechanism, influence, or causal claim.

The task scores are provisional engineering judgments, not independent human acceptance. JSON schema compliance on reconsideration did not establish semantic correctness.

## Diagnosis and comparison

- **Transport:** passed for both calls; Groq returned HTTP 200 and the expected model identity.
- **Generation length:** not a demonstrated failure; both terminated with `stop` well below their caps.
- **Structural compliance:** boundary failed the original schema length bound; reconsideration passed the JSON schema but failed the existing semantic obligation validator.
- **Evidence grounding:** boundary publisher-label applicability passed its standalone validator. Reconsideration handles were exposed and correctly bound to cards, but the response's obligation labels could not support its selected relation.
- **Semantic reasoning:** the reconsideration selected a reviewable `related_to` direction without valid relation support or a stated evidence gap. The boundary omitted requested geography and uncertainty detail.

The historical local baselines remain unchanged: Qwen3 scored 2/0 and Qwen2.5 scored 0/2 across the two tasks; neither was eligible. The hosted condition scored 1/1 and also failed. No mixed-model pipeline was tested or validated.

## Cost and privacy

The account remained on its user-confirmed Free plan, with no paid billing or credits, and the user-confirmed global ZDR setting. The current Groq model list contained GPT-OSS 120B. The recorded Free limits are 30 requests/minute, 1,000 requests/day, 8,000 tokens/minute, and 200,000 tokens/day. The two inference calls consumed the approved allowance; **reported spend was ₹0 / US$0**. No paid fallback was used.

The inspected outbound bodies contained the two cleared public evidence packets, run-local opaque handles, and original schemas. They contained no raw observations, capture identifiers, private traces, credentials, file paths, unpublished claims, or internship brief. Authentication stayed in the subprocess environment and was not recorded in request artifacts. Groq's current docs say JSON Object Mode guarantees JSON syntax but not schema adherence; their ZDR and no-training terms are linked below.

## Evidence files

- [Frozen revised condition, prompts, schemas, request hashes, and token reservations](../phase9g2-runtime-recovery/json_object_requalification_freeze.json)
- [Free-plan, model-access, and privacy prerequisites](../phase9g2-runtime-recovery/json_object_requalification_prerequisites.json)
- [Pre-inference serialized-request and allowlist review](../phase9g2-runtime-recovery/json_object_requalification_request_review.json)
- [Append-only campaign result summary](../phase9g2-runtime-recovery/json_object_requalification_results.json)
- [Separate provisional scoring, eligibility decision, and token accounting](../phase9g2-runtime-recovery/json_object_requalification_evaluation.json)
- [Original frozen rubric](evaluation_rubric.json)
- [Qwen continuation comparison](../phase9g2-continuation/HANDOVER.md)

Current provider references: [Free model rate limits](https://console.groq.com/docs/rate-limits), [JSON Object Mode guarantees](https://console.groq.com/docs/structured-outputs), [reasoning controls](https://console.groq.com/docs/reasoning), [Groq data retention and ZDR](https://console.groq.com/docs/your-data), and [Groq Trust Center FAQ on training and ZDR](https://trust.groq.com/faq).

## Smallest practical pivot

Keep publisher identity, native taxonomy, measures, units, geography, evidence binding, and publication authority local and deterministic. Permit local or hosted models to draft review suggestions only behind the existing complete validators and human-review gate. Do not mark GPT-OSS 120B eligible or compose a mixed-model pipeline from these results. The two diagnostic slots are spent; the new tuning campaign stops here.
