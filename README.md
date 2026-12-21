# Axiom Research Workspace

Axiom is a local, evidence-aware workspace for investigating bounded questions about official economic statistics. It resolves each question to a native series, geography, measure and period; retrieves only the required observations; replays publisher evidence; and exposes the calculations, sources and unresolved limits in the browser.

![Axiom Research Workspace showing the question and investigation panels](docs/research-platform/workspace.png)

**Evaluator setup:** start with the [Evaluator Quickstart](docs/research-platform/QUICKSTART.md). It covers the private capture handoff, Docker setup, optional local models and the pinned reproducibility checkout. See [data access and acquisition](docs/research-platform/DATA-ACCESS.md) for the redistribution review and official-source route.

## What it includes

- Typed, bounded investigation plans with deterministic execution, optional confirmed model interpretation, structured scope selection and downloadable investigation records.
- Publisher replay for retrieved source rows, exact arithmetic for supported comparisons and statistics, and visible evidence obligations and execution traces.
- Two Transport workflows: **Demo** replays the preserved recorded investigation; **Live Demo** runs the bounded Transport case with the pinned local model and completion controller.
- A versioned reviewed semantic graph for publisher navigation, with a clear distinction between navigation context and evidence of statistical inputs or causality.
- Docker Compose and native launch paths, capture validation, pinned Python dependencies, frozen browser acceptance suites and historical research evidence.

## Architecture

```text
Question or structured scope
        ↓
Interpretation and native catalogue binding
        ↓
Validated bounded plan → dataset adapter → publisher evidence replay
        ↓                              ↓
Exact calculation              Source checks and receipts
        └──────────────→ browser result, trace and export
```

The general workspace binds operation, series, capture and ordered periods before execution. It reads local SQLite snapshots and source adapters, checks publisher evidence, and reports calculations with their inputs and limitations. Model interpretation proposes a scope for evaluator confirmation; it does not authorize retrieval or publish graph facts. The specialized Transport workflow retains its separate controller, evidence obligations and inference limit. See the detailed [architecture](docs/research-platform/ARCHITECTURE.md).

## Supported datasets

| Dataset family | Supported scope |
|---|---|
| MoSPI CPI | Monthly index and published year-over-year rate by category, geography, sector and edition |
| OEA WPI | National monthly item or aggregate index, base 2022–23, with explicit snapshot selection when captures overlap |
| PPAC | Daily metro petrol and diesel retail quotations; monthly means when every calendar day is captured |
| Kerala DES Market Intelligence #85 | Published monthly market-centre prices with native commodity variety and unit |
| Kerala DES Statewide Essential Prices #86 | Published statewide monthly item prices |
| Kerala DES Agricultural Statistics 2024–25 | Selected crop-year area, production and yield, and selected monthly farm prices |

The [capability matrix](docs/research-platform/CAPABILITIES.md) lists supported operations and boundaries. Setup requires a separate versioned capture bundle delivered through the approved evaluator channel; the bundle is not part of this public repository. The [data access guide](docs/research-platform/DATA-ACCESS.md) explains why and documents official publisher sources.

## Installation

Follow the complete [Evaluator Quickstart](docs/research-platform/QUICKSTART.md). In brief, install Docker Compose and Python 3.11+, clone `main`, install the privately delivered capture archive with its published SHA-256 check, then start the service:

```sh
git clone --branch main https://github.com/06-aakash-06/axiom.git
cd axiom
python3 scripts/research_data.py install /path/to/axiom-research-data-v1.zip evaluator-data \
  --sha256 3adf7b02bf847a84063ef09351ce6ca993ee44dfd3fcb11a7c8c03ef8da3c416
docker compose up --build --wait
```

Open [http://127.0.0.1:8765/ask](http://127.0.0.1:8765/ask). Deterministic investigations work without a model. Optional interpretation and **Live Demo** use local Ollama models; the Quickstart gives the exact model tags and setup. For reproducibility against the original v0.1.0 source snapshot, use the immutable [`research-platform-v0.1.0` tag](https://github.com/06-aakash-06/axiom/tree/research-platform-v0.1.0).

## Example questions

- “What was WPI All Commodities in October 2026?”
- “Calculate WPI inflation for Wheat in October 2026.”
- “Compare PPAC petrol prices in Delhi and Chennai on 2026-11-05.”
- “Show DES #86 Carrot prices from January 2026 to June 2026.”
- “Compare Kerala Agricultural Statistics 2024-25 Coconut yield in Alappuzha and Kollam.”

Examples fill the editable question form. If multiple native series, editions or captures fit, Axiom asks for clarification; the structured selectors can bind the exact scope directly.

## Investigation reports and evidence

- [Acceptance and generalization results](docs/research-platform/ACCEPTANCE.md) — frozen browser suites, observed dispositions, failures and limits.
- [Transport investigation](docs/research-platform/TRANSPORT.md) — fresh live-run observations and preserved recorded-workflow context.
- [Kerala generalized investigation](docs/research-platform/KERALA.md) — source-backed examples and limitations.
- [Release manifest](docs/research-platform/RELEASE.md) — public source identity, private data delivery, protected evidence and pinned models.
- [Original submission report](artifacts/submission/Axiom-Evaluation-Report.pdf) and [original pitch](artifacts/submission/Axiom-Pitch.pdf).

![Verified Kerala agriculture result from the generalized workspace](docs/research-platform/kerala-chart.png)

## Known limitations

- The release is a single-user local workspace. Linux AMD64, Windows/WSL2 and a separate evaluator computer remain unvalidated; tested environments and configurations are listed in [Portability](docs/research-platform/PORTABILITY.md).
- Exact replay depends on the separately delivered capture bundle and its matching manifest. Public source links do not reproduce the frozen snapshot.
- Missing observations, ambiguous native scopes and operation-budget limits can prevent an answer or produce a partial result.
- Cross-series association describes paired changes. The available captures do not establish causal attribution, and the graph’s publisher navigation does not establish exact CPI input lineage.
- Optional model services and model weights are local prerequisites for model-assisted interpretation and the live Transport workflow; they are not included in the public repository.

## Project history

The original submission, research records, contributor commit history and protected evaluation evidence remain in Git. The public `main` branch contains the Research Workspace v0.1.0 implementation and evaluator setup. The immutable release tag preserves the v0.1.0 source snapshot.
