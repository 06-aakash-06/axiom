# Earlier Axiom model experiments

This is a scope and comparability summary, not a pooled ranking. The prior phases used different tasks, prompts, model adapters, evidence access and architecture versions.

| Phase | Model(s) and actual result | Why it is not a current-architecture comparison |
|---|---|---|
| 2 | Llama 3.2 3B and Qwen 2.5 7B on prior-only versus examples-once anonymous numeric relationship discovery, using hierarchy and temporal tasks. | Tested relationship discovery, not user-facing CPI interpretation or the typed investigation agent. |
| 4 | Ten-case legacy planner holdout: Llama 3.2 3B had 6/6 numeric-correct emitted results and 9/10 semantic matches (9 calls, 4.518 s); Qwen 2.5 7B had 5/6 numeric-correct emitted results and 9/10 semantic matches (9 calls, 7.015 s). Typed-tool planning was 7/7 for Llama and 6/7 for Qwen; explicit context was 6/6 for both. | Small holdout and earlier planner, before current factual reconciliation and investigation architecture. |
| 5 | Six objectives, Llama 3.1 8B: scope-matched 0/6, reports parse 4/6, 42 model calls, 36 tool calls, 7 failures, 14 redundant calls, 313.37 s, no unsupported decimals. Qwen 2.5 7B: scope-matched 1/6, reports parse 6/6, 41 model calls, 34 tool calls, 3 failures, 4 redundant calls, 294.94 s, no unsupported decimals. | Earlier investigation-agent version, only six objectives, no Phase 6 qualification/completeness workflow. |
| 6B.1 | Fresh 48-turn Qwen factual run: 33 supported; 28/33 end-to-end correct, 28/29 accuracy among answers, 29/33 coverage; one wrong-scope numerical answer with reversed direction; one ambiguous-unit answer; four unnecessary rejections; 14/15 invalid requests safely disposed. Median 2.312 s. | Current-era factual workflow, but only Qwen and before later regression corrections. This result fell below the 85% supported correctness criterion. |
| 6B later independent factual check | Qwen: 13/17 supported answers correct. One critical measure-selection error was subsequently covered by exposed regression corrections, per the user-provided baseline. | The exposed correction does not erase the original failure; a fresh acceptance set is needed. |
| 6F | Qwen on four typed cases: 20/20 audited findings, 10/10 evidence-coverage criteria, 3/4 expected completion statuses. | Current investigation architecture, but development cases, four requests and one model only; not independent acceptance. |

Phase 7 therefore screens current factual and investigation workflows directly and keeps raw proposal quality separate from deterministic semantic reconciliation and final application correctness. The old Qwen results remain visible as historical outcomes, not retuned into this benchmark.
