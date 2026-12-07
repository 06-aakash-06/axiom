# End-to-end question evaluation

The evaluator sends only questions to the runtime. The original 51-item benchmark uses its December 2026 context for questions with an omitted year. The ten-question secondary set was written and hashed before implementation and is evaluated without that year anchor. It includes paraphrases, an unseen state–national contrast, an unavailable edition, a linked precision case and a contribution change. It is a small internal set. The original benchmark informed design and was also used for integration debugging.

| Original benchmark disposition | Phase 3 deterministic baseline | Phase 4 deterministic |
|---|---:|---:|
| Correctly answered | 8/51 | 25/51 |
| Partially answered | 1/51 | 0/51 |
| Correctly clarified | 3/51 | 4/51 |
| Correctly abstained | 9/51 | 12/51 |
| Incorrectly answered | 2/51 | 0/51 |
| Incorrectly refused | 16/51 | 0/51 |
| Unsupported | 12/51 | 10/51 |
| Numeric match among scored numerical outputs | 8/11 | 23/23 |
| Semantic rubric satisfied | 21/51 | 41/51 |
| Numerical responses passing source replay | 11/11 | 23/23 |

The unsupported cases include requests for cross-agency data, release calendar reasoning, rural/urban aggregation, and calculations the adapter does not currently support. Benchmark grading uses frozen expected values and case-specific context or safety rules. An emitted number may replay from its sources yet answer the wrong question. Checks vary by case and are not a comprehensive audit of real-world intent or of every possible citation.

| Held-out route | Answered | Clarified | Abstained | Unsupported | Incorrect | Numeric target met | Semantic rubric met | Verified numerical responses | Recovered after failure | Model calls | Total time |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Phase 3 deterministic | 2 | 1 | 1 | 0 | 6 | 2/6 | 4/10 | 2/2 | 0 | 0 | 0.89 s |
| Phase 4 deterministic | 7 | 1 | 1 | 1 | 0 | 6/6 | 10/10 | 6/6 | 1 | 0 | 1.54 s |
| Phase 4 one-action budget | 7 | 1 | 1 | 1 | 0 | 6/6 | 10/10 | 6/6 | 0 | 0 | 1.54 s |
| Conventional Qwen 2.5 7B | 6 | 1 | 0 | 1 | 2 | 5/6 | 8/10 | 5/5 | 0 | 8 | 5.33 s |
| Axiom Qwen 2.5 7B | 6 | 1 | 1 | 1 | 1 | 5/6 | 9/10 | 6/6 | 1 | 9 | 7.02 s |
| Axiom Llama 3.2 3B | 7 | 1 | 0 | 1 | 1 | 6/6 | 9/10 | 6/6 | 0 | 9 | 4.52 s |

The held-out dispositions are counts out of ten. Numeric targets use six designated numerical questions, including cases where a route produced no number. The semantic rubric includes correct recognition of the out-of-scope WPI request. Tool menus and validators were equivalent for both Qwen modes. Conventional mode omitted the active capability preview. These single runs measured local Ollama with zero billed API cost and include wall time for the application, retrieval and validation. Axiom Qwen chose an accurate published value while missing the requested reconciliation. Conventional Qwen missed the archived revision and missing-edition recovery. Llama requested clarification for that missing edition. The current lexical resolver supplies available interpretations to all models. This evaluation does not measure unconstrained semantic parsing.

Across the seven held-out questions with an expected operation, tool selection scored 7/7 for deterministic Axiom and Llama, 6/7 for each Qwen route, and 2/7 for the Phase 3 router. Six questions specify independently checked dimensions. Deterministic Axiom and both Axiom model routes met 6/6, conventional Qwen met 5/6, and Phase 3 met 2/6. No live action violated the typed tool protocol. [Planning metrics](../../artifacts/phase4/holdout-planning-metrics.json)

The one-action ablation preserves the final classifications and loses the useful availability follow-up on missing October final data. The scope ablation shows arithmetic could consume a deliberately swapped national/state operand without the metadata gate. The verification ablation detects tampered result, operands and missing document while a payload-only reader could display them. The versioning ablation shows current-only verification loses reproducibility for a historically valid claim after restore. These are single targeted controls, separate from the question accuracy denominators.

Outputs and full traces are under [artifacts/phase4](../../artifacts/phase4). The four required references passed against live eSankhyiki and the archived release as well as the offline source tests.
