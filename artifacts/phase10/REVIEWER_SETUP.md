# Reviewer setup and evidence modes

## Full captured-data run

Required: Python **3.13.11**, Poppler (`pdftotext`), the exact versions in `requirements.lock`, pytest 9.2.0, the authorized owner-restored `data/raw/` and `data/processed/` files, the original owner-supplied SHA-256 manifest, and that manifest's digest delivered over a separate trusted channel. Also restore every locally excluded capture path in `artifacts/phase9b/pinned-manifest.json`, including the Phase 9A economic samples and the Phase 6A MoSPI filter capture. Restore these inputs under their authorized terms. Do not fetch, publish, or commit the bundles as part of setup.

In a checkout with no existing `.axiom/phase10/reviewer/semantic.sqlite`:

```sh
AXIOM_REVIEWER_DATA_MANIFEST=/authorized/restore/original-bundle.sha256 \
AXIOM_REVIEWER_MANIFEST_SHA256=<digest-confirmed-separately-by-owner> \
PYTHON_BIN=python3.13 scripts/phase10/reviewer_setup.sh
```

The trust digest must come from the owner independently of the restored files. A checksum list generated from the current checkout is not a trusted provenance record. The preflight verifies the manifest's exact byte digest, then verifies every hash and requires exact file coverage of `data/raw/` and `data/processed/` with no unlisted paths. The separate pinned capture manifest checks every required captured path. The script verifies the trusted bundle, captures, pinned CPI database, economic DB schema/integrity, dependencies and Poppler before building metadata projection in a fresh isolated store at `.axiom/phase10/reviewer/semantic.sqlite`. It then checks application startup, exercises the four mandatory reference pairs for both index and YoY through the factual UI route, runs the scoped CPI decomposition route, runs the production catalogue CLI with model calls disabled, and independently replays every displayed statistical result. It refuses to overwrite an existing reviewer store and does not use `.axiom/semantic.sqlite`.

Restore the owner-provided archive at the repository root, preserving the `data/raw/`, `data/processed/`, and pinned-capture relative paths. Set the two environment variables above to the original manifest file and its separately confirmed digest; never make a replacement manifest from the restored tree. If the owner supplies a tar archive, for example, extract it with `tar -xf /authorized/restore/axiom-data.tar -C .` from this checkout root, then run the setup command.

The currently observed required transfer content is **500,898,689 uncompressed bytes across 1,115 files**: 1,098 `data/raw/` files (129,634,246 bytes), 5 `data/processed/` files (324,195,525 bytes), and 12 pinned captures (47,068,918 bytes). No authorized archive was found, so compressed transfer size is unknown. The reviewer must obtain the exact bundle and original manifest from its authorized owner; neither is included in Git.

The helper reports its own duration, including package installation; uncached dependency download time therefore appears in the run. Data transfer/restoration and receipt of the original manifest are external prerequisites and excluded from the timer. The previous **30.891-second** clean-clone observation on 12 December 2026 used cached packages and predates trusted-manifest verification and the added index-route checks; it is a historical cached-path measurement, not the current full setup time. See [the prior setup receipt](reviewer_setup_result.json).

To run the UI against the disposable reviewer projection, set its store explicitly:

```sh
AXIOM_SEMANTIC_STORE=.axiom/phase10/reviewer/semantic.sqlite \
  .venv-reviewer/bin/python -m src.axiom.local_ui --port 8765
```

This keeps graph and discovery reads/writes within the reviewer store. The `/knowledge-review` route reads the private release-gate campaign store at `.axiom/phase10/release-gate-v1/` and remains read-only; a clean reviewer checkout may have no campaign run to display. The original failed Phase 10 attempt remains in its legacy private ledger and archived public receipt; new attempts use a separate ledger and result root.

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
