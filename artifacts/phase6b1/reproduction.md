# Reproduce Phase 6B.1

Run from `/Users/aakash/Documents/Intern-2` with the existing Python 3.13 environment, private local review ledger, frozen CPI database and raw evidence, and installed loopback Qwen. The exact model, package versions, and dependency and ledger hashes are in `baseline-metadata.txt`, `dependencies.txt`, and `baseline-environment.sha256`. The provider uses temperature 0, seed 719, 180 output tokens and a 4,096-token context window.

```sh
.venv313/bin/python artifacts/phase6b1/check_preservation.py
.venv313/bin/python -m unittest discover -s tests -v
.venv313/bin/python -m scripts.phase4.smoke
PYTHONPATH=. .venv313/bin/python artifacts/phase6b1/ui_chat_smoke.py
shasum -a 256 -c artifacts/phase6b1/final-runtime.sha256
```

Give each live run a new output directory. The recorder and scorer create their principal files exclusively so existing evidence cannot be overwritten. The exposed regression reuses the frozen manifest and the already published H36 adjudication. It neither queries nor rewrites any Phase 6B evaluation artefact.

```sh
PYTHONPATH=. .venv313/bin/python artifacts/phase6b1/run.py development artifacts/phase6b1/reproduction-dev
PYTHONPATH=. .venv313/bin/python artifacts/phase6b1/run.py regression artifacts/phase6b1/reproduction-regression
.venv313/bin/python artifacts/phase6b1/score.py artifacts/phase6b1/reproduction-regression

printf '%s\n' 'Give the combined rice CPI index in Assam in June 2026.' \
  'Urban instead, please.' 'And in September 2026?' '/reset' 'And in September 2026?' |
  .venv313/bin/python -m src.axiom.cli chat
```

The original Phase 6B source manifest intentionally contains the predecessor hash for `factual.py` and its test. The preservation script resolves those two files from the pinned Git commit and verifies all other historical paths from the working checkout. The Phase 6B.1 runtime manifest identifies the exact implementation used for the confirmation and regression. The initial development capture preserves an intermediate runtime, so apply the final-runtime manifest only to the confirmation and regression.
