# Reviewer setup and evidence modes

## Full captured-data run

Required: Python **3.13.11**, Poppler (`pdftotext`), the exact versions in `requirements.lock`, pytest 9.2.0, the authorized owner-restored `data/raw/` and `data/processed/` files, and an owner-supplied SHA-256 manifest that covers both data trees. Also restore every locally excluded capture path in `artifacts/phase9b/pinned-manifest.json`, including the Phase 9A economic samples and the Phase 6A MoSPI filter capture. Restore these inputs under their authorized terms. Do not fetch, publish, or commit the bundles as part of setup.

In a checkout with no existing `.axiom/phase10/reviewer/semantic.sqlite`:

```sh
mkdir -p .axiom
find data/raw data/processed -type f -print0 \
  | xargs -0 shasum -a 256 > .axiom/reviewer-data.sha256
PYTHON_BIN=python3.13 scripts/phase10/reviewer_setup.sh
```

The data manifest must use repository-relative paths and cover only the `data/raw/` and `data/processed/` trees. The separate pinned capture manifest checks every path listed under `research/phase9a/samples/` and `research/phase6a/samples/`. The script verifies both manifests, the pinned CPI database, economic DB schema/integrity, dependencies and Poppler before building metadata projection in a fresh isolated store at `.axiom/phase10/reviewer/semantic.sqlite`. It then checks application startup, exercises four production factual-route cases and the scoped CPI decomposition route, runs the production catalogue CLI with model calls disabled, and independently replays every displayed statistical result. It refuses to overwrite an existing reviewer store and does not use `.axiom/semantic.sqlite`.

The helper reports its own duration. The measured clean local clone completed in **30.891 seconds** on 12 December 2026, including dependency installation, both preflight passes, isolated projection, product routes, discovery and replay. Pip used cached package artifacts. Data restoration and manifest generation were done before timing and must be reported separately. See [the setup receipt](reviewer_setup_result.json). The measured path finished below the 15-minute setup target; an external reviewer still needs the owner-restored bundle and samples.

To run the UI against the disposable reviewer projection, set its store explicitly:

```sh
AXIOM_SEMANTIC_STORE=.axiom/phase10/reviewer/semantic.sqlite \
  .venv-reviewer/bin/python -m src.axiom.local_ui --port 8765
```

This keeps graph and discovery reads/writes within the reviewer store. The knowledge-review route reads the separate local Phase 10 campaign receipts and remains read-only; a clean reviewer checkout may have no campaign run to display.

## Fixture-only software check

When the owner cannot provide the authorized bundle, a reviewer can still inspect local contracts and run the offline tests without presenting them as an economic demonstration:

```sh
python3.13 -m venv .venv-reviewer
.venv-reviewer/bin/python -m pip install -r requirements.lock pytest==9.2.0
.venv-reviewer/bin/python -m scripts.phase10.reviewer_preflight --mode fixture
.venv-reviewer/bin/python -m pytest -q --ignore=tests/test_references.py
```

Fixture mode validates the interpreter, locked packages, PDF tool, and UI startup only. It does not verify captured data, CPI values, the native catalogue, or any statistical findings. The four official CPI checks have already been performed against the captured source release in the Phase 10 environment; a fresh reviewer without the bundle cannot reproduce them.

## No-network and authority guarantees

`reviewer_setup.sh`, `reviewer_preflight.py`, `product_route_smoke.py`, and `reviewer_demo.py` make zero model calls and zero official economic-data requests. Package installation may use the configured Python package index. The demo uses the captured data and a disposable semantic store. Statistics remain exploratory; the product does not automatically publish a semantic claim. The hosted semantic campaign failure is described in [the handover](HANDOVER.md), including the unknown token/time accounting and zero-retry stop.
