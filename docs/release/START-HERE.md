# Reviewer guide

## What Axiom does

Axiom helps an analyst ask a bounded question about Indian price statistics and inspect the source, scope, vintage and calculation behind an answer. Its primary assignment layer is the **semantic layer**. A graph records what native concepts and reviewed relationships mean; retrieval, statistics and verification supply supporting capabilities.

The product is a research prototype. Its strongest repeatable path is scoped, source-bound CPI fact retrieval. It also supports graph-directed evidence navigation and a saved, complete economic investigation. The latter is a single targeted repeated case, not independent acceptance of general autonomous reasoning.

## Fresh reviewer setup

Requirements: macOS or Linux shell, Python 3.13 and network access to the official public-source endpoints. The setup uses locked project dependencies and pinned public captures. It makes no model calls.

```sh
git clone --branch codex/axiom-submission https://github.com/06-aakash-06/axiom.git
cd axiom
scripts/compact_reviewer.sh
```

The script checks five source pins, then reproduces eight values for four CPI scope-period pairs. The included rows cover All India Combined General September and October 2026, All India Combined Food and Beverages October 2026, and Tamil Nadu Combined General October 2026. Each result retains the index, year-over-year rate, edition and source locator.

To launch the optional local research UI after setup:

```sh
AXIOM_SEMANTIC_STORE=.axiom/compact-reviewer/semantic.sqlite \
  .venv-reviewer/bin/python -m src.axiom.local_ui --port 8765
```

Open `http://127.0.0.1:8765`. The app binds to loopback. Stop it with Ctrl-C.

## Recorded economic investigation

After setting up the Python environment, run:

```sh
python -m scripts.complete_agentic_slice regression
python -m scripts.complete_agentic_slice show
```

The regression command shows how the earlier recorded arms misunderstood opposite correlation signs and requested premature finish. The `show` command prints the later recorded live trace and explanation. These commands use saved receipts and issue no model requests, database writes or human approvals. Activate `.venv-reviewer` first when the system Python does not have the locked dependencies.

## Read next

1. [Economics and data](ECONOMICS.md)
2. [Platform architecture](ARCHITECTURE.md)
3. [Semantic layer](SEMANTIC-LAYER.md)
4. [Models and tools](AGENTS-AND-TOOLS.md)
5. [Evaluation and limits](EVALUATION.md)
6. [Investigation walkthrough](WALKTHROUGH.md)
7. [Presentation guide](PRESENTATION.md)
8. [Phase compendium](../history/PHASE-COMPENDIUM.md)
