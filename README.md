# Axiom — economic intelligence prototype

Axiom combines publisher-native economic data, verified factual retrieval, bounded statistical investigation, and a reviewable semantic graph. It is designed to help an analyst move from a question to evidence, investigate useful relationships, and preserve what was learned with its source, scope, uncertainty, and history.

Deterministic software owns exact source binding, arithmetic, candidate contracts, evidence applicability checks, graph writes, and replay. A model may select a question worth investigating and interpret source evidence inside a bounded workflow. Statistical association can prioritize a semantic check; it cannot prove semantic equivalence, causation, or prediction. Human review is required before an exploratory semantic claim becomes authoritative.

## Submission entry point

Start with the [submission index](artifacts/submission/START-HERE.md) for the report, eight-slide pitch, demo recording, technical handover and learning guide. Use the final submission branch for public-source review. The earlier frozen product and both experiments remain available at the exact revisions in that index.

## Reviewer setup

From a fresh checkout, run the compact public-source setup. It requires Python 3.13 and Poppler (`pdftotext`).

```sh
scripts/compact_reviewer.sh
AXIOM_SEMANTIC_STORE=.axiom/compact-reviewer/semantic.sqlite \
  .venv-reviewer/bin/python -m src.axiom.local_ui --port 8765
```

Open [Ask Axiom](http://127.0.0.1:8765) and use Structured CPI lookup. The setup downloads five publisher files (3,963,249 bytes), checks their pinned SHA-256 digests, builds a small CPI database and independently replays all four reference pairs. When a changing API page no longer matches its capture, the as-issued MoSPI PDF still provides the pinned reference values. Setup reports each API replay separately. The compact route demonstrates source evidence and exact CPI and PPAC scopes when the pinned source pages are available. It then checks the recorded fuel approval and graph transition, traverses the historical edge, and verifies the Chennai PPAC reading from the publisher capture. This replay uses zero model calls, creates zero decisions and ships no raw source files. See [the compact reviewer guide](artifacts/final-bridge/REVIEWER.md).

The full captured-data workflow adds economic discovery, decomposition and the larger native catalogue. It requires an authorized capture bundle, its separately confirmed owner manifest, and the pinned research captures. The [full reviewer guide](artifacts/phase10/REVIEWER_SETUP.md) documents the protected setup. The full external restore remains conditional on those artifacts.

## Economic mechanism investigation

The model-free national petrol study links source-verified wholesale and consumer price changes to the CPI basket and a separate freight hypothesis. The case includes an independent Transport CPI accounting replay, historical abnormal-movement checks and two refusal controls. Read the [results and replay command](artifacts/economic-mechanisms/RESULTS.md).

## Current state

- **Ask Axiom** supports model-free exact CPI scope and edition selection with citation and replay. Natural-language interpretation is available through the existing local provider path.
- **Semantic Studio** supports a deterministic evidence workspace and bounded local guided, methodology and autonomous workflows. The original guided fuel draft preserved a lineage error. A separately attributed, evidence-bound successor later received genuine human approval. The paddy successor remains pending.
- **Knowledge Explorer and Review** show native publisher terms, graph versions and proposals. A local human decision is required before publication. In the later matched live comparison, both readers selected the public-source lookup and gave zero graph citations. A separate deterministic traversal replayed the approved edge and observation.
- **Discovery and Investigation** use exact source bindings and numerical replay. The endpoint-balanced survey completed 12 independently replayed pairs on the captured Kerala frame.

See the [release handover](artifacts/final-bridge/HANDOVER.md), the [technical guide](artifacts/final-bridge/TECHNICAL_GUIDE.md), and the [previous Phase 10 handover](artifacts/phase10/HANDOVER.md).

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

For the full offline regression, first use the protected full-data restore and pinned test fixtures. The compact public setup verifies the scoped submission without those fixtures. The full regression command is:

```sh
.venv-reviewer/bin/python -m pytest -q --ignore=tests/test_references.py
```

The excluded reference module performs official-source checks and archived-release comparisons. A separate Phase 10 validation recorded four CPI checks against the captured October 2026 release. The code and results are summarized in [CPI validation evidence](artifacts/phase10/HANDOVER.md).

## Data and privacy

`data/raw/`, `data/processed/`, `.axiom/`, credentials, and model weights are excluded from Git. Keep source bundles and semantic stores local. Do not commit confidential assignment material, unrestricted model responses, private prompts, or account-access logs. Consult [repository data policy](docs/repository-data.md) before restoring or sharing source material.

Historical handovers describe the implementation and evidence available at their recorded phase. They remain useful for replay, but newer Phase 10 evidence supersedes their status statements.
