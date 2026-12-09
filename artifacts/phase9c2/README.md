# Axiom Phase 9C.2 handover

**Result: implementation handoff is ready; live semantic quality is blocked by malformed model proposals.** The deterministic structure projection, shared graph, governance, capture-aware revalidation, qualification profiles, typed Phase 9D candidate contract and CLI are implemented. Both local models failed to emit a usable semantic claim on the bounded live run. No relationship was published or passed downstream as a model-generated candidate.

## Documents and execution evidence

- [ARCHITECTURE.md](ARCHITECTURE.md) — implemented modules, data flow, governance and limits.
- [EVALUATION.md](EVALUATION.md) — frozen denominators, actual model results, failures and preserved Phase 10 thresholds/protocol.
- [PHASE9D_CONTRACT.md](PHASE9D_CONTRACT.md) — exact graph, claim, evidence, native-binding and candidate APIs.
- [INITIAL_TRANCHE.json](INITIAL_TRANCHE.json) — projection/model digests, frozen screen and live cases, budgets and source-side checks.
- [model_screen.jsonl](model_screen.jsonl) — the one-time two-model development screen, raw outputs and typed-tool events.
- [live_evaluation.jsonl](live_evaluation.jsonl) — the selected-model coconut/brinjal live run.

The structural projection covered all six available captures: **2,161 source terms**, **1,801 publisher hierarchy edges**, and **139,996 native series present in the existing catalogues**. Series identities are bound lazily. These are inventory counts; the number of model-evaluated or accepted relations is **zero**.

The initial screen used 9 of its 30-call maximum. The selected Qwen live tranche used 8 of 18 possible calls. It returned eight parse-valid outputs and four successful term inspections, then four malformed proposals. There were zero Adjudicator calls, zero usable claims and zero model-generated Phase 9D candidates. The raw failure traces are preserved.

## Reproduction

From the repository root, the supported Python version is 3.13. A separate ignored environment was used because the pre-existing `.venv` is Python 3.15 and lacks the pinned dependencies.

```sh
python3.13 -m venv .venv-phase9c2
.venv-phase9c2/bin/python -m pip install -r requirements.lock
.venv-phase9c2/bin/python -m unittest tests.test_semantic_induction -v
.venv-phase9c2/bin/python -m unittest discover -s tests -v
.venv-phase9c2/bin/python -m src.axiom.semantic_cli --help
.venv-phase9c2/bin/python -m src.axiom.semantic_cli project
```

Final validation on Python 3.13: all **115 tests passed** with
`.venv-phase9c2/bin/python -m unittest discover -s tests -v` in **56.974 seconds**.
The six focused Phase 9C.2 tests also passed. The live model outcome remains the
separate failed quality gate described in [EVALUATION.md](EVALUATION.md).

Live scripts refuse to overwrite their existing evidence files. Do not rerun them to reproduce a historical result; use `live_evaluation.jsonl` and `model_screen.jsonl`. The explicit prompt-contract correction made after the live run has not yet had a fresh live verification.

## Repository handoff

Implementation branch: `codex/phase9c2-semantic`, based on the approved research revision `de0eb932bf00736e2d7757441dabd6a5a8f25160`. Implementation commit `4ad9a0b4f04fd4f0f3126cb42abe6924375bda4b` is pushed. Main remains unchanged. The handover commit SHA and push status are recorded in the final chat handoff.
