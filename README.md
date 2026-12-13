# Axiom

Axiom is an economic-statistics research prototype focused on **Track B: the semantic layer**, supported by source-bound retrieval and statistical tools. It keeps official measurements, their exact scope and release provenance attached as an analyst investigates a question. Human review controls publication of new semantic relationships.

## Reviewer entry point

This branch, [`codex/axiom-submission`](https://github.com/06-aakash-06/axiom/tree/codex/axiom-submission), is the consolidated submission candidate. The protected fallback remains [`4c72ba5`](https://github.com/06-aakash-06/axiom/commit/4c72ba51b7d30f7170703e2fd87c2bf9c41f3271). The submission candidate descends from the definitive technical release, the reviewed workstation UI, the matched graph-utility experiment, and the complete targeted investigation. See [the lineage and phase history](docs/history/PHASE-COMPENDIUM.md) for exact immutable evidence references.

Start with [the reviewer guide](docs/release/START-HERE.md), which gives compact setup, local UI, recorded investigation, and the limits of each path.

## Current release documentation

- [Platform architecture and implementation](docs/release/ARCHITECTURE.md)
- [Economics, sources and statistics](docs/release/ECONOMICS.md)
- [Semantic layer, ontology and graph governance](docs/release/SEMANTIC-LAYER.md)
- [Models, tools and investigation orchestration](docs/release/AGENTS-AND-TOOLS.md)
- [Evaluation, model selection and guardrails](docs/release/EVALUATION.md)
- [Complete investigation walkthrough](docs/release/WALKTHROUGH.md)
- [Learning and presentation guide](docs/release/PRESENTATION.md)
- [Chronological development history](docs/history/PHASE-COMPENDIUM.md)

## Reproduce

With Python 3.13 and the locked dependencies installed, run the compact reviewer path:

```sh
scripts/compact_reviewer.sh
```

This model-free route validates five pinned public inputs, replays eight CPI index/rate values, and replays the recorded fuel relationship with six evidence references. It makes no model calls and creates no human decisions.

After the environment is set up, reproduce the historical controller failure regression and display the later saved investigation:

```sh
python -m scripts.complete_agentic_slice regression
python -m scripts.complete_agentic_slice show
```

Both commands replay or display saved evidence. Neither performs inference. For exact claims, recorded/live distinctions and data requirements, use the [walkthrough](docs/release/WALKTHROUGH.md).

## Honest limits

The complete investigation is a targeted repeated case scored by its implementer, not a held-out benchmark. It does not prove generalization or model superiority. Autonomous semantic construction remains unreliable. The approved fuel relationship establishes publisher-level sourcing authority, not exact observation-level CPI input lineage. Statistical association is not causation; Transport CPI accounting is not Petrol's basket contribution; the economic mechanism overlay remains analyst-curated and pending review. The fixed acceptance benchmark remains partial, and the later unchanged compact gate records F03 as a policy failure because its scanner excludes the two required PDFs. The precise supplemental review is in [the evaluation guide](docs/release/EVALUATION.md).

The existing demonstration video remains an earlier recording. It was preserved unchanged and does not show the redesigned UI or complete agentic investigation. The repository excludes raw captures, processed databases, private stores, credentials, model weights and the original assignment PDF; see [repository data policy](docs/repository-data.md).

## Submission files

The final three-page evaluation report, eight-slide pitch and their editable LaTeX sources are under [`artifacts/submission/`](artifacts/submission/). The original video is retained unchanged at [`artifacts/submission/Axiom-Demo.mp4`](artifacts/submission/Axiom-Demo.mp4). Submission details and owner-specific actions are in the separate owner workspace, not embedded as a self-referential commit identity here. Use the exact final commit link supplied in that handover.
