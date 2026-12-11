# Axiom — economic intelligence prototype

Axiom combines publisher-native economic data, verified factual retrieval, bounded statistical investigation, and a reviewable semantic graph. It is designed to help an analyst move from a question to evidence, investigate useful relationships, and preserve what was learned with its source, scope, uncertainty, and history.

Deterministic software owns exact source binding, arithmetic, candidate contracts, evidence applicability checks, graph writes, and replay. A model may select a question worth investigating and interpret source evidence inside a bounded workflow. Statistical association can prioritize a semantic check; it cannot prove semantic equivalence, causation, or prediction. Human review is required before an exploratory semantic claim becomes authoritative.

## Current state

- The integrated local application has factual CPI retrieval and decomposition, catalogue-wide economic discovery, graph exploration, and a read-only isolated knowledge-review workspace.
- The production CLI and local UI share the same captured-data discovery workflow. Endpoint-aware selection reduces repeated exposure on the frozen comparison frame while preserving source-family coverage and numerical replay.
- A bounded semantic compiler and isolated hosted campaign runner are implemented. One hosted JSON Object Mode inference returned a response but failed local action-schema validation at candidate selection. The campaign stopped without a retry; no evidence tool ran, claim was compiled, human review occurred, or reader used new knowledge. Token usage and duration for that failed validation are unknown. The authoritative graph was unchanged.
- The final Phase 10 state and evidence are summarized in [the handover](artifacts/phase10/HANDOVER.md). Earlier implementation evidence remains in [`artifacts/`](artifacts/).

## Reviewer setup

Use Python 3.13.11. A full economic demonstration requires the authorized owner-restored source bundle and processed databases, plus every excluded sample capture listed in the pinned capture manifest (Phase 9A and Phase 6A). These data are intentionally excluded from Git. Restore them locally and create `.axiom/reviewer-data.sha256` with paths relative to the repository root for `data/raw/` and `data/processed/`. Do not download or redistribute a replacement bundle as part of setup.

From a clean checkout with the authorized bundle restored, a matching manifest present, and no existing `.axiom/semantic.sqlite`, run:

```sh
PYTHON_BIN=python3.13 scripts/phase10/reviewer_setup.sh
```

The helper creates a virtual environment, installs pinned application dependencies plus pytest, checks both manifests before projection, and uses a separate reviewer store at `.axiom/phase10/reviewer/semantic.sqlite`. It exercises four factual UI cases and the scoped CPI decomposition route, runs the catalogue-wide survey and independently replays its results. It makes **zero model calls and zero official economic-data requests**; package installation may use the configured Python package index. It refuses to replace an existing reviewer store and does not touch `.axiom/semantic.sqlite`. See [reviewer setup and evidence](artifacts/phase10/REVIEWER_SETUP.md) for restore requirements and modes when the data bundle is unavailable.

The fresh local clone rehearsal completed in 30.9 seconds after restoring the authorized bundle and pinned samples. It used cached package artifacts; data restore and manifest creation were completed before timing. See the [measured reviewer result](artifacts/phase10/reviewer_setup_result.json). A public reviewer still needs the owner-restored data and capture files.

## Run the local application

After installing dependencies and restoring the required data:

```sh
AXIOM_SEMANTIC_STORE=.axiom/phase10/reviewer/semantic.sqlite \
  .venv-reviewer/bin/python -m src.axiom.local_ui --port 8765
```

Open `http://127.0.0.1:8765/`. Main routes:

- `/` — Ask Axiom factual retrieval
- `/investigation` — CPI decomposition and scoped investigation
- `/discovery` — preview and execute bounded economic discovery
- `/graph` — versioned graph exploration
- `/knowledge-review` — read-only view of isolated Phase 10 candidate evidence

Catalogue discovery can also run through the CLI:

```sh
.venv-reviewer/bin/python -m src.axiom.semantic_cli discovery preview \
  "Explore Kerala's economy and identify interesting relationships worth investigating." \
  --scope Kerala
```

Confirm the exact scope and the returned run ID before execution:

```sh
.venv-reviewer/bin/python -m src.axiom.semantic_cli discovery execute <RUN_ID> \
  --scope Kerala --max-model-calls 0
```

This catalogue-wide mode compares a bounded sample of captured series and replays the numeric results. It does not publish semantic claims or grant causal authority.

## Verification

Run the offline regression suite with the reviewer environment:

```sh
.venv-reviewer/bin/python -m pytest -q --ignore=tests/test_references.py
```

The excluded reference module performs official-source checks and archived-release comparisons. A separate Phase 10 validation recorded four CPI checks against the captured October 2026 release. The code and results are summarized in [CPI validation evidence](artifacts/phase10/HANDOVER.md).

## Data and privacy

`data/raw/`, `data/processed/`, `.axiom/`, credentials, and model weights are excluded from Git. Keep source bundles and semantic stores local. Do not commit confidential assignment material, unrestricted model responses, private prompts, or account-access logs. Consult [repository data policy](docs/repository-data.md) before restoring or sharing source material.

Historical handovers describe the implementation and evidence available at their recorded phase. They remain useful for replay, but newer Phase 10 evidence supersedes their status statements.
