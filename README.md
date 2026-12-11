# Axiom — local economic intelligence prototype

Axiom combines a captured economic-data catalogue, semantic knowledge tools, verified factual retrieval and bounded statistical investigation. The factual and CPI decomposition routes remain separate from exploratory statistical associations. Association results do not establish semantic equivalence, causation or predictive triggers.

## Current implementation

The current discovery work is documented in the [Phase 9G.3 handover](artifacts/phase9g3/HANDOVER.md). It adds a commodity-free, metadata-bounded Kerala survey to the shared CLI and local UI. The current survey selector is a deterministic comparator and makes zero model calls. Semantic runtime selection remains unresolved; this phase does not add model-generated semantic knowledge or publication authority.

The implementation preserves the earlier evidence packages, including the [Phase 9E application and replay record](artifacts/phase9e/IMPLEMENTATION.md), the [Phase 9G.1 approved design](research/phase9g1/EXECUTION_BLUEPRINT.md), and the [Phase 9G.2 graph and reader continuation](artifacts/phase9g2/). The four CPI reference pairs remain listed in [tests/test_references.py](tests/test_references.py).

## Environment and data

Use Python 3.13.11, as pinned by `.python-version` and `pyproject.toml`. Core package versions are in `requirements.lock`; pytest is used for the test suite. A fresh reviewer installation and timed setup have not been verified.

```sh
python3.13 -m venv .venv
.venv/bin/python -m pip install -r requirements.lock
.venv/bin/python -m pip install pytest==9.2.0
```

Run from the repository root. The working demonstration also needs the authorized captured source bundle, processed economic catalogue and semantic projection under the local paths documented in [repository data policy](docs/repository-data.md). Those inputs and SQLite stores are excluded from Git. A clean checkout without the data bundle cannot reproduce the recorded local survey until the authorized bundle is restored and checked against its manifests. Do not commit raw captures, databases, credentials, model weights or confidential assignment material.

The optional `requirements-phase9g2.lock` contains additional tokenizer and GGUF inspection tools used by the earlier model-context work. The Phase 9G.3 deterministic survey does not require local model inference or model downloads.

## Run catalogue-wide discovery

Preview scope and metadata coverage without reading numeric outcomes:

```sh
.venv/bin/python -m src.axiom.semantic_cli discovery preview \
  "Explore Kerala's economy and identify interesting relationships worth investigating." \
  --scope Kerala
```

Use the returned `run_id` to execute the deterministic survey and independent replay:

```sh
.venv/bin/python -m src.axiom.semantic_cli discovery execute <RUN_ID> \
  --scope Kerala --max-model-calls 0
```

Start the loopback UI with:

```sh
.venv/bin/python -m src.axiom.local_ui --port 8765
```

Open `http://127.0.0.1:8765/discovery`. The catalogue survey displays its sampled denominators, signed and lagged associations, replay receipts, Cabbage anomaly diagnostic, unexecuted follow-ups and version-pinned graph links.

The four source-reference checks in `tests/test_references.py` contact the official CPI source and read the archived release PDF. They are not part of the offline regression command; re-run them only when the authorized sources are available and external validation is intended. For the offline software suite, use:

```sh
.venv/bin/python -m pytest -q --ignore=tests/test_references.py
```

## Historical material

Earlier phase reports, source captures, manifests, traces and negative evaluations remain under `research/`, `docs/` and `artifacts/`. Their claims describe the implementation and evidence available at the recorded phase; consult the linked handovers for current status and limitations.
