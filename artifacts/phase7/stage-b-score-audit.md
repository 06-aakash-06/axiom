# Stage B scoring audit

The frozen runner called the application once per factual case and saved model requests, responses, application results, tool traces, timing and resource observations. During the run, the scorer assumed every `answer` was a numeric object. B07 correctly ended in an application clarification, where `answer` is a plain-language string; this raised `AttributeError` for one scoring record per finalist after the model and application completed.

The original traces and original scoring errors remain unchanged in `stage-b-runs/`. I added a guard in the Phase 7 evaluation helper and ran `rerate_stage_b.py` against only those saved traces, using the same frozen manifest and independent ground truth. It made no inference calls and scored all 36 factual records and all nine investigation records. `stage-b-corrected-ratings.json` preserves each original scoring error and the corrected result. There were zero rerating errors.

The corrected B07 scores count the application clarification as an end-to-end miss for the frozen supported request, not as a scoring error. Across all finalists, the model proposed `Maharashtra` and `Rural`, but the application’s reconciliation trace recorded the geography as unresolved and returned no number. The benchmark case remains unchanged.

B06 also remains scored against its frozen clarification expectation. Its traces show the application extracted “cpi rate” as explicit measure evidence and accepted `measure=yoy`, so the expected ambiguity did not match the current application contract. Treat this as a shared benchmark/application-policy mismatch when interpreting the 10/12 result. Do not remove the case or revise the denominator after observing results.
