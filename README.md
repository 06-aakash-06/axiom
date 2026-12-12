# Axiom — verified economic investigation

Axiom is a Track B semantic intelligence prototype over Indian official statistics. It keeps publisher concepts, data scope, units, release vintage and source identity attached to each result. Deterministic software checks source bindings, arithmetic, evidence obligations and replay. Bounded local models can select investigation actions; people remain responsible for approving semantic relationships.

## Submission

Start with the [submission index](artifacts/submission/START-HERE.md) for the three-page evaluation report, eight-slide pitch, captioned demonstration, technical handover and learning guide. The submission branch is `codex/axiom-definitive-submission`, created from the protected release `4c72ba51b7d30f7170703e2fd87c2bf9c41f3271`.

## Compact reviewer setup

From a fresh checkout with Python 3.13 and Poppler (`pdftotext`):

```sh
scripts/compact_reviewer.sh
```

The one-command path checks five publisher file hashes, replays four CPI index/rate pairs (eight values), and replays the recorded fuel approval and downstream PPAC observation. It uses zero model calls, creates zero human decisions, and does not require the private full-data archive. A compact local UI is optional:

```sh
AXIOM_SEMANTIC_STORE=.axiom/compact-reviewer/semantic.sqlite \
  .venv-reviewer/bin/python -m src.axiom.local_ui --port 8765
```

## Integrated capabilities

- **Economic investigation:** source-bound WPI/CPI changes, sensitivity, historical abnormal-movement checks, Transport CPI decomposition, documented mechanisms and explicit refusal controls. Results are descriptive; the pathway is an analyst-curated packet pending review.
- **Persistent deterministic investigation:** verified findings are kept apart from user statements. Follow-ups resolve supported period changes and ask for clarification when geography changes.
- **Read-only orchestration:** typed independent tasks can execute concurrently, attach source receipts and aggregate verified facts. A failed task leaves valid independent results available; no graph writes occur.
- **Frozen acceptance:** the original 40-case inventory and baseline remain unchanged. New full-data technical checks are recorded separately in `artifacts/independent_acceptance/supplemental-v1/`.

## Acceptance and limits

The protected compact baseline records 28 passes, 8 blocked, 1 not executed and 1 not applicable, plus two separate retrospective model failures. The full-data supplementary adapter independently replays descriptive association, sensitivity, abnormal movement, deterministic follow-up and concurrent result aggregation. It does not promote frozen cases from blocked status. See the [acceptance report](artifacts/independent_acceptance/REPORT.md) for exact source hashes, regression boundaries and open cases.

The national petrol example produced 21 monthly changes with Pearson r = 0.0454; omitting the preselected influential month gave r = −0.0325. This unstable near-zero association does not identify a transmission effect. The retrospective CPI screen flagged 0/36 scan months under its primary rule and 3/36 under its calendar-month sensitivity. Neither is a prediction. The verified Transport division accounting change is 0.8374 percentage points; it is not an allocation to petrol or proof of a cause.

No claim is made of universal correctness, reliable autonomous ontology construction, improved live-reader decisions, parallel model reasoning or a concurrency speedup. Live-model and independent semantic adjudication cases remain unresolved.

## Data and safety

Raw captures, processed databases, semantic stores, credentials, model weights and environments remain outside Git. The original assignment PDF is restricted and is not included. Consult [repository data policy](docs/repository-data.md) before restoring or sharing data. The [archive inventory](artifacts/submission/ARCHIVE-AND-CLEANUP.md) describes preserved worktrees and branches without deleting them.
