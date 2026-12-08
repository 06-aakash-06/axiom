# Reproduction

The frozen manifest was written before execution and contains SQL-derived expectations. The recorder passes only each question and live session state to the factual workflow. Each trace file is opened exclusively.

From the repository root with the existing data, ledger, dependencies and local Qwen service:

```sh
shasum -a 256 -c artifacts/phase6b1_holdout/freeze.sha256
shasum -a 256 -c artifacts/phase6b1_holdout/frozen-inputs.sha256
shasum -a 256 -c artifacts/phase6b1_holdout/raw-evidence.sha256
.venv313/bin/python artifacts/phase6b1_holdout/score.py
.venv313/bin/python artifacts/phase6b1/check_preservation.py
```

The original live run used `PYTHONPATH=. .venv313/bin/python -u artifacts/phase6b1_holdout/run.py`. It refuses to overwrite the existing trace. A fresh run requires copying the frozen benchmark and runner to a new location and adjusting the output directory. Repeated executions are new observations, and must not replace the one-pass capture.
