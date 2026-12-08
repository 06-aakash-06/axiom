# Phase 7 final verification

**Date:** 2026-12-08

## Checks

- Offline suite: `PYTHONPATH=. .venv313/bin/python -m unittest discover -s tests -v` — **95 tests passed** in 31.526 seconds. Full output: [final-offline-tests.log](final-offline-tests.log).
- Protected artifacts: `PYTHONPATH=. .venv313/bin/python artifacts/phase6f/check_preservation.py` — **passed**. This is the current Phase 6F preservation entry point; it verifies the inherited Phase 6A–6E evidence, protected application paths against the Phase 6F baseline, Phase 6A capture hashes, the read-only SQLite quick check, and byte-for-byte Phase 6D exports. Full output: [final-phase6f-preservation-verified.log](final-phase6f-preservation-verified.log).
- Phase 4 preserved hashes: `shasum -a 256 -c artifacts/phase4/preserved.sha256` — **7/7 passed**. Output: [final-phase4-preservation.log](final-phase4-preservation.log).
- Phase 7 Python harnesses: `PYTHONPYCACHEPREFIX=/tmp/axiom-phase7-pycache .venv313/bin/python -m py_compile artifacts/phase7/*.py` — **passed**.
- Frozen Phase A, B and D manifest, ground-truth and runtime-lock sidecars are retained alongside their inputs. Every sidecar and JSONL trace checksum was verified; see [final-artifact-sidecars.log](final-artifact-sidecars.log) and [run-traces.sha256](run-traces.sha256).
- Outgoing-artifact credential-pattern scan: **no matches** for common Google, Groq, GitHub, OpenAI, Hugging Face or bearer-token formats. No credential values were read or printed.

## Preserved initial check attempts

The `baseline-phase6f-preservation.log` and `final-phase6b*` through `final-phase6f-preservation.log` files record initial direct invocations of historical checkers. Those were not the canonical preservation gate: the direct calls either lacked `PYTHONPATH=.` for package imports or compared later Phase 6 application files to an earlier phase's pinned bytes. The Phase 6F wrapper deliberately handles those historical baselines and passed when run with the repository import path. These failed invocations are retained as diagnostic records; they do not indicate a failure of the current protected-artifact gate.

The original and corrected baseline logs are also retained. The failed fresh factual acceptance remains an experimental result, not a validation failure to be discarded.
