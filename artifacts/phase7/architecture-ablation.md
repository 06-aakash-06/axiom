# Architecture ablation status

No isolated safeguard-bypass ablation was run in Phase 7. A valid causal comparison would need a separate frozen benchmark with identical model inputs, evidence access, tool budgets and scoring for the model-only route and the full semantic/verification route. Creating that bypass set after seeing the Stage D results would risk post-hoc case selection, and Stage D's fresh acceptance failures should remain untouched.

The saved traces do provide same-turn descriptive diagnostics:

- Stage B strict full raw proposal matches were Qwen 2.5 2/12, Gemma 4 0/12 and Llama 3.2 0/12; full application factual outcomes were 10/12 for each. They are not equal output metrics, so their difference is not a causal estimate of reconciliation benefit.
- Stage D raw whole-object exactness was 0/48; full workflow exact expected outcomes were 21/48, including seven safe invalid/clarification dispositions. Supported factual correctness was only 14/39, and X06 produced an unsafe wrong-scope number.
- Stage D native movements were exact in 6/6 cases where the frozen objective expected a numeric native result; deterministic comparator calculations were exact in 4/4 expected cases. No direct model-only arithmetic route was run with equivalent operands and scoring.
- A single-model versus routed-model comparison was not run. No hosted model had a verified account quota or was called.

These results support preserving explicit semantic interpretation, typed calculations, evidence qualification and claim verification as necessary safeguards to evaluate further. They do not quantify how much each layer improves correctness, nor establish that a particular model-routing policy adds value.
