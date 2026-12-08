# Axiom Phase 7 evidence

**Run date:** 2026-12-08

**Baseline:** Phase 6F implementation 9980752; latest evaluation 53c357e.

**Result:** Screening and finalist comparison completed on the Mac with local Ollama. The frozen fresh acceptance failed. No production runtime was changed and no hosted inference was called.

## Design-review handover

Read [EXECUTIVE_HANDOVER.md](EXECUTIVE_HANDOVER.md) for the model comparison, acceptance verdict, recommended runtime, unresolved risks, and direct answers to the fifteen review questions. Detailed scores are in [stage-d-results.md](stage-d-results.md).

Publication details and verified commit status are in [publication.md](publication.md).

## Evidence map

- Hardware and model inventory: [hardware_inventory.md](hardware_inventory.md), [installed_models.json](installed_models.json), [downloads.json](downloads.json)
- Earlier Phase 7 runs and model history: [prior_experiments.md](prior_experiments.md), [stage-a-results.md](stage-a-results.md), [stage-b-results.md](stage-b-results.md)
- Official hosted-service research, checked 2026-12-08: [provider_research.md](provider_research.md)
- Exact zero-cost accounting: [zero_cost_execution.md](zero_cost_execution.md)
- Architectural ablation limits: [architecture-ablation.md](architecture-ablation.md)
- Frozen fresh acceptance cases, ground truth, model lock, scoring criteria, and hashes: [stage-d-inputs.json](stage-d-inputs.json), [stage-d-ground-truth.json](stage-d-ground-truth.json), [stage-d-runtime-lock.json](stage-d-runtime-lock.json), [stage-d-manifest.json](stage-d-manifest.json), [stage-d-scoring.md](stage-d-scoring.md)
- Complete local model prompts, proposals, application results, tool traces, failures, latencies and token counts: [stage-d-runs/llama3.2_3b.jsonl](stage-d-runs/llama3.2_3b.jsonl)
- Scoring classification audit: [stage-d-score-audit.md](stage-d-score-audit.md)
- Download and baseline preservation records: [downloads.json](downloads.json), [baseline-offline-tests.log](baseline-offline-tests.log), [baseline-phase4-preservation.log](baseline-phase4-preservation.log), [baseline-phase6f-preservation-fixed.log](baseline-phase6f-preservation-fixed.log)
- Final offline, protected-artifact, frozen-input and trace-integrity checks: [final-verification.md](final-verification.md), [final-offline-tests.log](final-offline-tests.log), [final-phase6f-preservation-verified.log](final-phase6f-preservation-verified.log), [final-artifact-sidecars.log](final-artifact-sidecars.log), [run-traces.sha256](run-traces.sha256)

## Reproduction

Use a checkout with the Phase 7 artifacts and the exact digest-locked local model in [stage-d-runtime-lock.json](stage-d-runtime-lock.json). The fresh runner is one-pass and refuses to overwrite a trace. A repeated run is a new sample, so choose a new unoccupied filename and preserve the original.

~~~sh
ollama show --verbose llama3.2:3b
PYTHONPATH=. .venv313/bin/python artifacts/phase7/run_stage_d.py --output artifacts/phase7/stage-d-runs/llama3.2_3b-reproduction-1.jsonl
PYTHONPATH=. .venv313/bin/python artifacts/phase7/summarize_stage_d.py
~~~

A repeated inference run is a new run, not a reproduction of the saved output. Choose another filename for every run. The frozen benchmark and local model require the same CPI SQLite snapshot, evidence captures, model digest, runtime options and source hashes. No provider key or hosted call is needed.

The historical evidence is cumulative. Superseded benchmark preflight files and the initial Stage A failed attempt are intentionally retained with explanations.
