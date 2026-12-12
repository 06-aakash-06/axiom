# Supplementary acceptance adapter v1

This is a technical acceptance supplement for capabilities the frozen 40-case runner cannot exercise through its compact setup. It does not modify or rescore `cases.json`, expected outcomes, `baseline.json`, `baseline_attempt_1.json` or the frozen runner.

## Preconditions and run

Use the Python 3.13 environment from the reviewer setup and the owner-authorized matching full-data capture root. The adapter checks exact CPI and economic database SHA-256 identities plus each manifest-bound Phase 6A research sample before invoking product entry points.

```sh
python3.13 scripts/independent_acceptance/supplemental_v1.py \
  --source-root /path/to/authorized/full-data-checkout \
  --output-dir /tmp/axiom-supplemental-v1 \
  --python .venv-reviewer/bin/python
```

The source root is read-only. Choose a new empty output directory. SQLite stores created there are test-only; do not publish them. JSON receipts omit owner-local root/store paths but retain source identities and results. No model or hosted-service call is made.

## Checks

1. Run `scripts.economic_mechanisms` with a new isolated store; require complete source/arithmetic replay, stable graph identity and zero authoritative graph publications. Record association and sensitivity values, decomposition and both abnormal-movement specifications.
2. Run `scripts.investigation start/ask/show`; require verified October and previous-month September facts, clarification on a geography change, two retained verified findings and no graph consultation.
3. Run `scripts.investigation batch --workers 4 --compare`; require equality of verified serial/concurrent outputs, at least one observed overlap, verified aggregation, partial status for an unavailable task and zero authoritative graph writes.

## Scoring boundary

These outcomes are supplementary technical observations over named pinned captures. They do not change the frozen status of N07, S06, S07, S08, A02 or A04. S06–S08 additionally require the frozen independent interpretation criteria; A02’s original contract includes rejection of unsupported evidence; N07 remains gated by an inactive reviewed rule. I01, G03 and H03 retain their actual unresolved status. No causal, universal-correctness or concurrency-speedup claim follows from this adapter.
