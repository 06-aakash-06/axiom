# Reproduce Phase 6B.2

Run from the repository root with the existing Python 3.13 environment, frozen CPI archive/database, private local review ledger and loopback Ollama. The replay uses the existing `qwen2.5:7b-instruct-q4_K_M` model, temperature 0, seed 719, 180 output tokens and a 4,096-token context window. The runtime does not use a paid API.

```sh
export PYTHONPATH=.
env -u MOSPI_LIVE_VALIDATION .venv313/bin/python -m unittest discover -s tests -v
env -u MOSPI_LIVE_VALIDATION .venv313/bin/python -m unittest discover -s tests -p test_references.py -v
MOSPI_LIVE_VALIDATION=1 .venv313/bin/python -m unittest discover -s tests -p test_references.py -v
.venv313/bin/python -m scripts.phase4.smoke
.venv313/bin/python artifacts/phase6b2/check_preservation.py
shasum -a 256 -c artifacts/phase6b2/runtime.sha256

.venv313/bin/python -u artifacts/phase6b2/run.py phase6b1_holdout artifacts/phase6b2/replay48
.venv313/bin/python artifacts/phase6b2/score48.py artifacts/phase6b2/replay48
.venv313/bin/python -u artifacts/phase6b2/run.py phase6b_holdout artifacts/phase6b2/replay36
.venv313/bin/python artifacts/phase6b1/score.py artifacts/phase6b2/replay36
.venv313/bin/python -u artifacts/phase6b2/run.py editions artifacts/phase6b2/replay-editions
.venv313/bin/python -u artifacts/phase6b2/run.py direction artifacts/phase6b2/replay-direction
.venv313/bin/python artifacts/phase6b2/check_focused.py artifacts/phase6b2/replay-direction artifacts/phase6b2/replay-editions
```

Choose a new directory for every capture. The 48-turn scorer runs the unchanged archived rubric in an isolated temporary directory under the new output directory. The 36-turn scorer retains the published H36 adjudication and the legacy H13 point-difference expectation. Both scorers refuse to replace their saved score file. The edition traces contain the archive selection, as-issued observation and replay verdict. The reference tests compare the frozen MoSPI API rows against the archived release PDF. Live validation fetches the same queries into a new ignored timestamped directory and leaves the frozen captures intact.
