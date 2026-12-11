# Axiom — local economic intelligence prototype

Axiom combines a captured economic-data catalogue, semantic knowledge tools, verified factual retrieval and bounded statistical investigation. The factual and CPI decomposition routes remain separate from exploratory statistical associations. Association results do not establish semantic equivalence, causation or predictive triggers.

## Current integrated implementation

The `codex/phase9g-integration` branch combines the shared Axiom application, commodity-free discovery, connected graph/reader contracts and the reusable hosted Groq adapter. See the [Phase 9G integration handover](artifacts/phase9g-integration/HANDOVER.md) and [Phase 9G.3 survey evidence](artifacts/phase9g3/HANDOVER.md).

The same `DiscoveryCoordinator` serves the CLI and local UI. Topic-scoped runs can return replayed numerical findings with a `partial` disposition when no validated semantic hypothesis is available. Commodity-free catalogue runs use a bounded deterministic comparator, currently make zero model calls, and do not create semantic claims. Neither statistical profile is a causal or predictive authorization.

The Groq adapter and the original two frozen requests are retained under [`artifacts/phase9g2-hosted/`](artifacts/phase9g2-hosted/). At the supplied integration input head `cb0c1e0`, the access preflight was blocked at Cloudflare before model-list access and no hosted inference call had been submitted. During this integration, the remote hosted branch advanced to `daaf393`; its public diagnostic artifact records two HTTP 400 submissions, zero calls remaining, no usable model output, and `$0` billed. This integration branch deliberately retains the supplied `cb0c1e0` snapshot. The adapter is not the default application provider. Keep the frozen inputs unchanged; the current exhausted diagnostic must not be retried. The original local Qwen diagnostic and graph-reader limits are recorded in the [Phase 9G.2 handover](artifacts/phase9g2/HANDOVER.md).

Earlier evidence remains under `artifacts/`, including the [Phase 9E application and replay record](artifacts/phase9e/IMPLEMENTATION.md) and [Phase 9G.1 design](research/phase9g1/EXECUTION_BLUEPRINT.md). The four mandatory CPI reference expectations remain in [tests/test_references.py](tests/test_references.py).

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

For a product-focused comparison, preview a topic-scoped request:

```sh
.venv/bin/python -m src.axiom.semantic_cli discovery preview \
  "Investigate monthly tomato price relationships in Kerala." --scope Kerala
```

Execute the returned run with `--max-model-calls 0` to exercise only deterministic statistics and replay. In that mode the result can be `partial` with `no_validated_model_hypothesis`; this describes the missing model hypothesis, not the replayed numerical findings. A regular factual question or graph-reader `read` command may call the configured local Ollama model. The Phase 9G factual UI check used a proposal fixture and made no model calls.

The shared graph neighborhood is available through `axiom-semantic neighborhood` and the UI `/graph` route. The `axiom-semantic read` command has a separate graph-reader role, requires a local model, and is covered here by offline path/citation fixtures; no live semantic-reader answer is established.

The four source-reference checks in `tests/test_references.py` contact the official CPI source and read the archived release PDF. They are not part of the offline regression command; they were not run in the Phase 9G integration. Preserve their expected pairs and run them separately when official-source verification is intended. For the offline software suite, use:

```sh
.venv/bin/python -m pytest -q --ignore=tests/test_references.py
```

## Historical material

Earlier phase reports, source captures, manifests, traces and negative evaluations remain under `research/`, `docs/` and `artifacts/`. Their claims describe the implementation and evidence available at the recorded phase; consult the linked handovers for current status and limitations.
