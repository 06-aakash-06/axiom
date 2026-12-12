# Axiom final submission index

This is the definitive integration candidate on `codex/axiom-definitive-submission`, based on protected release `4c72ba51b7d30f7170703e2fd87c2bf9c41f3271`. The candidate is pushed only after the final checks in `TECHNICAL-QA.md`. The protected release remains an unchanged fallback.

## Submit

| Item | File or link |
| --- | --- |
| Repository | [Axiom definitive submission branch](https://github.com/06-aakash-06/axiom/tree/codex/axiom-definitive-submission) |
| Evaluation report, 3 pages | [Axiom-Evaluation-Report.pdf](Axiom-Evaluation-Report.pdf) |
| Pitch, 8 slides | [Axiom-Pitch.pdf](Axiom-Pitch.pdf) |
| Captioned demo, 2:54 | [Axiom-Demo.mp4](Axiom-Demo.mp4) |

Submit those three files and the commit-specific repository link. The demo predates this integration: it demonstrates the compact factual route, recorded approved-edge replay and historical product experiments. It does not demonstrate the new persistent session, statistical-mechanism replay, or concurrent investigation CLI.

## Run the compact reviewer route

From a fresh checkout with Python 3.13, Poppler (`pdftotext`) and network access:

```sh
git clone --branch codex/axiom-definitive-submission https://github.com/06-aakash-06/axiom.git
cd axiom
scripts/compact_reviewer.sh
```

The command verifies five pinned public inputs, replays all eight CPI index/rate values, and replays the recorded fuel relationship and six evidence references, including Chennai PPAC **₹107.77/litre** on 5 November 2026. It makes zero model calls and creates zero human decisions. The combined final run completed in under 15 minutes; exact runtime and capture checks are recorded in the independent acceptance report.

To open the optional local application after setup:

```sh
AXIOM_SEMANTIC_STORE=.axiom/compact-reviewer/semantic.sqlite \
  .venv-reviewer/bin/python -m src.axiom.local_ui --port 8765
```

## Learn and rehearse

- Read [LEARN.md](LEARN.md) in order, then work through its exercises.
- Rehearse the [10-minute pitch and technical Q&A](PITCH.md).
- Use the standalone [technical Q&A](TECHNICAL-QA.md) for detailed reviewer questions.
- Use [DEMO.md](DEMO.md) for the current video boundary and live/recorded switch points.
- Use [TECHNICAL.md](TECHNICAL.md) for code paths, formulas, scope and system boundaries.

## Evaluation and evidence

- [Independent acceptance results](../independent_acceptance/REPORT.md) explain the frozen 40-case score and separately versioned full-data checks.
- `../independent_acceptance/baseline.json` is the original frozen result. Candidate and integrated outputs are in `../independent_acceptance/candidates/` and `../independent_acceptance/integrated/`.
- [Economic mechanism study](../economic-mechanisms/RESULTS.md) includes sources, methods, limits and a replay command.
- [Supplementary semantic experiment](../semantic-completion/RESULTS.md) preserves the 0/3 accepted construction result and zero live graph uptake; its application changes are excluded.
- [Archive and cleanup inventory](ARCHIVE-AND-CLEANUP.md) classifies local worktrees and remote branches. It is a review plan; it removes no data or branches.

The full captured-data databases and raw files stay in a protected local worktree. They are not required for the compact submission. The recorded full-data adapter outputs are excerpts with source identities, not a replacement for the private capture bundle.

## Owner actions

1. Review the final pushed commit and upload the three submission items above.
2. Rehearse the eight slides and 10-minute pitch, then personalize the contribution statement.
3. Disclose AI coding and evaluation assistance. Axiom's recorded product-model actions and the human approval are identified separately in the report.
4. Keep the protected `4c72ba5` release and all private capture bundles until submission is accepted.
