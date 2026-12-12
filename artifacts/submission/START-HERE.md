# Axiom submission

**Primary entry point** is the [final submission branch](https://github.com/06-aakash-06/axiom/tree/codex/axiom-final-submission). It packages the verified investigative code with a public-source, model-free reviewer route and the submission files. The repository homepage opens the older main branch.

| Submit | File |
| --- | --- |
| Repository | [Branch README](../../README.md) |
| Evaluation report, three pages | [Axiom-Evaluation-Report.pdf](Axiom-Evaluation-Report.pdf) |
| Pitch deck, eight slides | [Axiom-Pitch.pdf](Axiom-Pitch.pdf) |
| Demo recording, 2:54 with on-screen captions | [Axiom-Demo.mp4](Axiom-Demo.mp4) |

## Reviewer setup

From a fresh checkout of this branch with Python 3.13, Poppler (`pdftotext`) and network access:

```sh
scripts/compact_reviewer.sh
```

The command creates a local environment, verifies public source hashes, replays the four CPI pairs, builds and exercises the compact evidence workspace, then replays the recorded historical fuel approval. Look for `mode: recorded human approval, model-free path replay`, six path evidence references, and Chennai **107.77 INR/litre** on 5 November 2026. The command uses zero inference and writes zero new human decisions. If a current API capture differs, archived CPI results still replay. Endpoint availability is reported separately. The full historical data archive is unnecessary for this sequence.

Fresh-checkout setup completed in **9 seconds** with five public inputs, eight measures matching both archive and API, three source-evidence tools, and six graph-path evidence references. Archive-only setup passed in **6 seconds** with zero API replays and the same verified PPAC result. These wall times include the script’s dependency step and exclude cloning and prerequisite installation.

## What to demonstrate

Use the [ten-minute script](PITCH.md) in order. Run the compact command and show the live evidence workspace and recorded approval replay. Use recorded outputs for guided model choices, autonomous selection, adaptive investigation and the matched reader. Use the protected local restore or the marked recording for statistical discovery and decomposition. [Technical handover](TECHNICAL.md) · [Learning guide](LEARN.md)

## Provenance and branch map

| Revision | Purpose |
| --- | --- |
| [Frozen release, `2e62f2a`](https://github.com/06-aakash-06/axiom/tree/2e62f2a9120673b828ea471df89984368527cfc6) | Earlier independently audited compact product, guided evidence, recorded guided failure and quantitative investigation |
| [Autonomous experiment, `85ae950`](https://github.com/06-aakash-06/axiom/tree/85ae95092dee509a200db5d890d00431db9a0310/artifacts/autonomous-proof) | Model-owned pair selection and acquisition, zero passing verdicts in four attempts |
| [Investigative intelligence, `2ba2292`](https://github.com/06-aakash-06/axiom/tree/2ba2292757b4c6326bc8ad4b3ed87cae8afd2075/artifacts/investigative-intelligence) | Adaptive investigation, immutable amendments, owner approval, live matched reader and model-free traversal |
| [Final submission branch](https://github.com/06-aakash-06/axiom/tree/codex/axiom-final-submission) | Same investigative code with reviewer packaging and recorded public-source fuel replay |

The genuine historical decision applies only to publisher-level PPAC source navigation. The compact replay reconstructs the exported one-edge transition, verifies its content identities and reruns the PPAC observation. It does not re-create the historical review event or import the old graph into the compact store. The original reviewer identity, raw model output, private store and full review envelope remain local. The original review digest is a recorded reference in the export. Both matched live arms chose the same public-source action, returned zero graph citations and verified the same observation. Paddy remains pending.

## Owner checklist

- Submit the commit-specific repository link from the handover and upload the three files above. Confirm that all four links open as a reviewer.
- Rehearse the sequence once on the pitch machine. Keep the captioned recording and the compact terminal receipt ready if a network or UI step fails.
- State your personal contribution in your own words. Disclose that Codex supported implementation, testing, evaluation runs, and submission preparation. Identify earlier model roles as Axiom product behavior.
- Treat the earlier design check-in as a historical requirement. The original one-page submission and call completion were outside this freeze verification.
