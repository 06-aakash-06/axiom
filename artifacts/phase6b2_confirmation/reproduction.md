# Reproduction and artifact map

Run commands from the repository root: `/Users/aakash/Documents/Intern-2`.

## Verify the frozen evidence

```sh
(cd artifacts/phase6b2_confirmation && sha256sum -c freeze.sha256)
sha256sum -c artifacts/phase6b2_confirmation/scoring-history.sha256
(cd artifacts/phase6b2_confirmation && sha256sum -c manifest.sha256)
python3 artifacts/phase6b2_confirmation/check_preservation.py
```

The first command checks the pre-execution freeze inputs and run-preparation scripts. The second checks the inherited protected files and frozen confirmation inputs without modifying application code.

## Reproduce the offline suite

```sh
.venv313/bin/python -m unittest discover -s tests -v
```

The executed output is preserved in `offline-tests.log` (59/59 passed).

## Rebuild the frozen ground truth

`prepare.py` requires `HEAD` to equal `4ca899575600deac62ddfb7abb5451e841a4989b`. At that pinned baseline, it opens `data/processed/cpi.sqlite` read-only (`mode=ro`, `query_only=ON`), issues independent SQL queries, computes results with Decimal and Fraction arithmetic, and writes the ground truth and freeze hashes:

```sh
python3 artifacts/phase6b2_confirmation/prepare.py
```

The committed manifest and ground truth are the frozen originals. Do not rerun preparation in the evaluation commit checkout because the script intentionally enforces the pinned pre-run baseline and writes the freeze artifacts.

## Replay one live confirmation run

This requires the already installed local model and matching Ollama runtime described in `configuration.json`; it makes no model download. Use a new output directory because the runner opens `traces.jsonl` exclusively and the frozen capture must remain untouched:

```sh
OUT="artifacts/phase6b2_confirmation/replay-$(date +%Y%m%d-%H%M%S)"
.venv313/bin/python artifacts/phase6b2_confirmation/run.py "$OUT"
.venv313/bin/python artifacts/phase6b2_confirmation/score-final.py "$OUT"
```

The replay is a new stochastic/runtime event, not a reproduction of the original trace. The scorer reads the frozen manifest and ground truth in the artifact directory and writes `scores.json` beside the replay traces.

## Re-score the preserved run

The frozen scorer scripts require a capture directory containing `traces.jsonl` and write `scores.json` exclusively. To reproduce the final score without touching the frozen files, copy the preserved trace into a new directory and score that copy:

```sh
OUT="artifacts/phase6b2_confirmation/score-replay-$(date +%Y%m%d-%H%M%S)"
mkdir -p "$OUT"
cp artifacts/phase6b2_confirmation/traces.jsonl "$OUT/traces.jsonl"
.venv313/bin/python artifacts/phase6b2_confirmation/score-final.py "$OUT"
```

Compare the generated `scores.json` with the frozen `artifacts/phase6b2_confirmation/scores.json`. `score.py`/`score-initial.py` preserve the initial category-label mismatch; `score-corrected.py` contains the corrected mapping; `score-final.py` adds explicit measure, unit, direction and edition-binding metrics. Their hashes and the three scoring outputs/logs are listed in `scoring-history.sha256`.

## Evidence files

- `manifest.json`, `ground_truth.json`, `protocol.json`: frozen cases and independent expected values/dispositions.
- `configuration.json`, `application.sha256`, `documentation.sha256`, `snapshot.sha256`, `raw-evidence.sha256`, `ledger.sha256`, `dependencies.txt`, `dependencies.sha256`: runtime and source/evidence identity.
- `traces.jsonl`, `live-run.log`: single-run live traces and turn statuses.
- `scores-initial.json`, `scores-corrected.json`, `scores.json` and matching logs: initial, corrected and final scoring.
- `offline-tests.log`, `preservation-before.log`, `inherited-preservation.log`, `preservation-after.log`, `freeze-check.log`: validation output.
- `evaluation.md`, `failure_analysis.md`, `handover.md`: findings, limits and handover.
