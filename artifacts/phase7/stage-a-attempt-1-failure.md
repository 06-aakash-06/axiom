# Stage A attempt 1: preserved harness failure

This attempt is retained as an incomplete pilot and excluded from all seven-model screening totals. It used the frozen Stage A inputs, ground truth, scoring rules, and the same seven-model order; no benchmark or application change followed from its model outputs.

- Started 2026-12-08 with `qwen3:8b-q4_K_M` as the first candidate.
- Persisted all 12 Qwen3 factual turns and their prompts, proposals, calls, outputs, and scores in [the partial JSONL](stage-a-runs/qwen3_8b-q4_K_M.jsonl). Those factual observations are descriptive only because the candidate's required investigation track did not finish saving.
- The saved factual subset was 12/12 end-to-end correct, 0/12 raw proposals fully correct, with 19 recorded reconciliation corrections. Do not present this as a complete candidate score or use it to select a finalist.
- I01 was executed and returned an application result, but the evaluation process crashed before writing that case. The scorer attempted `row.series` for source rows that are dictionaries (`AttributeError: 'dict' object has no attribute 'series'`). The exact I01 provider payload and call count were in process memory and were not persisted; they cannot be recovered from this attempt.
- No other candidate began. Ollama left Qwen3 resident after the process exited; the corrected full run explicitly stops each candidate before loading it.
- The stdout traceback is preserved in [the attempt log](stage-a-runner.stdout.log). The runner SHA was not recorded in this first attempt.

The error is isolated to the evaluation harness. It did not change production code, benchmark inputs, ground truth, or acceptance criteria. A corrected, separately named full pass preserves this failed attempt and supplies a fresh one-pass denominator for every candidate; results from the two attempts are never pooled.
