# Axiom · Statistical intelligence

Data discovery for an evidence-aware statistical intelligence platform. The snapshot was acquired on 4 December 2026 (India time). It contains 1,513,688 current CPI observations on base 2024 plus 432 linked national historical observations. The four live assignment checks passed and were independently corroborated against the November 12 MoSPI publication.

For the integrated platform, start with the [Phase 4 walkthrough](docs/design_review_demo.md) and [evaluation](docs/phase4/04_end_to_end_evaluation.md). For the original data discovery, start with the [discovery summary](docs/10_discovery_summary.md), [data inventory](docs/02_data_inventory.md), [quality report](docs/04_data_quality_report.md) and [51 evaluation questions](docs/benchmark.jsonl).

## December 9 design review

Start with the [Phase 6F technical handover](artifacts/phase6f/handover.md) and the [demonstration runbook](artifacts/phase6f/demo.md). The existing local interface includes a scoped CPI investigation view with explicit confirmation, verified findings, and outstanding evidence obligations. The independent factual acceptance gate remains failed at 13/17 supported correctness.

## Reproduce

Use Python 3.13.11 and Poppler's `pdftotext` (tested with 25.06.0). Run commands from the project root. The acquired raw and processed data already exist in this workspace.

```sh
python3.13 -m venv .venv313
. .venv313/bin/activate
python -m pip install -r requirements.lock

python -m scripts.evidence
python -m scripts.archive
python -m scripts.acquire
python -m scripts.bridge
python -m scripts.prepare
python -m scripts.explore
python -m scripts.benchmark
python -m unittest discover -s tests -v
```

`scripts.acquire` uses CPI Current January 2025 through October 2026 and the full linked Back release. Default acquisition verifies cache hashes and reuses valid response bodies. The first acquisition downloads hundreds of pages on three worker connections and takes several minutes. Budget at least 0.7 GB for raw inputs and database construction. To reproduce the exact December 4 results, use this frozen raw directory. To acquire a clean snapshot, run from a separate checkout with an empty cache. A later upstream release or revision can alter the live totals and reference test expectations, so retain the original cache for comparisons.

For fresh checks without redownloading the bulk snapshot:

```sh
MOSPI_LIVE_VALIDATION=1 python -m unittest discover -s tests -p test_references.py -v
python -m scripts.mcp_probe
```

The four numerical tests preserve each live run in a timestamped folder. An assertion failure identifies the context and source values. The tests require the downloaded October publication and use cached API responses unless live validation is requested (or a validation cache is absent). The optional MCP probe stores read-only live tool responses and protocol metadata.

## Inspect the artefacts

```sh
sqlite3 -header -column data/processed/cpi.sqlite '
SELECT period, geography, sector, category, index_value, yoy_percent,
       release_status, raw_path, source_row
FROM cpi
WHERE series = "Current" AND period = "2026-10"
  AND geography_id IN (1,31) AND sector_id = 3 AND code IN ("GENERAL","01")
ORDER BY geography, code;'
```

- `data/raw/` retains HTTP payloads, catalogue metadata, acquisition probes, PDFs and the official weights workbook, with sidecars that record effective URL, timestamps, headers and hashes.
- `data/processed/cpi.sqlite` has exact published index/rate integer hundredths, decimal weight text, the hierarchy, release vintages, and raw source references. `quality.json` contains EDA, and `division_contributions.csv` records an approximate national Combined YoY decomposition.
- `docs/ontology.json` proposes graph-independent types and constraints. `docs/benchmark.jsonl` carries questions, expected results, necessary scope, reasoning and evidence.
- API and publication artefacts use public GETs and authenticated access is unnecessary for core CPI. Local datasets, virtual environments and common secret files are Git-ignored. For external redistribution refer to the original official sources and their applicable terms.

## Research reports

1. [MoSPI infrastructure](docs/01_mospi_infrastructure.md)
2. [Data inventory](docs/02_data_inventory.md)
3. [CPI schema and data dictionary](docs/03_cpi_schema_and_data_dictionary.md)
4. [Data quality report](docs/04_data_quality_report.md)
5. [Economic semantics](docs/05_economic_semantics.md)
6. [Preliminary ontology](docs/06_preliminary_ontology.md)
7. [Supporting datasets](docs/07_supporting_datasets.md)
8. [Existing systems and gap analysis](docs/08_existing_systems_and_gap_analysis.md)
9. [Question answerability](docs/09_question_answerability.md)
10. [Discovery summary](docs/10_discovery_summary.md)

## Phase 2 · Axiom

[December 7 design review](docs/design_review_one_page.md) · [Phase 2 executive summary](docs/phase2/07_executive_summary.md) · [Experimental results](docs/phase2/04_experimental_results.md)

Run from the repository root using the same Python environment and the existing CPI SQLite and publication snapshots. Phase 2 reads those files and writes only new experiment outputs. The deterministic prototype uses the standard library and the Phase 1 tools for pinned document extraction.

```sh
. .venv313/bin/activate
python -m scripts.phase2.freeze
python -m scripts.phase2.run
python -m scripts.phase2.selector_stress
python -m unittest discover -s tests -v
```

The model replay reads the captured calls under `artifacts/phase2/model_calls/`. To collect missing calls with the same prompts, run `python -m scripts.phase2.models` with the documented models already installed in local Ollama. The script makes loopback requests only and skips previously captured calls. The core comparison can run with no model responses available. For a fresh graph projection, install `requirements-phase2-rdf.lock` in an optional environment and run `python -m scripts.phase2.project_rdf`.

Start with `artifacts/phase2/results.json`, `traces.jsonl`, `boundaries.json`, `selector_stress.json`, `discovered_rules.json` and `ontology_overlay.json`. The frozen selection and holdout scores, split hashes, model timing/token records and methodology passages are retained alongside them. See the [methods and split design](docs/phase2/03_experimental_methodology.md) for experiment scope, and the [architecture notes](docs/phase2/06_architecture_and_feasibility.md) for the submission boundary.

## Phase 3 · Adaptive applicability and grounded answers

[Design review note](docs/design_review_one_page.md) · [December 7 walkthrough](docs/design_review_demo.md) · [Phase 3 findings](docs/phase3/07_executive_summary.md)

Use the Phase 1 environment and pinned data. Phase 3 writes its own outputs and verifies hashes of the official SQLite database and Phase 2 artefacts.

```sh
. .venv313/bin/activate
python -m scripts.phase3.freeze
python -m scripts.phase3.evaluate
python -m scripts.phase3.weight_stress
python -m scripts.phase3.demo
MOSPI_LIVE_VALIDATION=1 python -m unittest discover -s tests -v
```

Optional live investigator comparison uses the installed Qwen 2.5 7B Instruct Q4 model over local Ollama. `python -m scripts.phase3.agents` runs the final protocol and writes a new live trace. The saved trace in `artifacts/phase3/agent_runs_v3.json` can be shown without a model or network. The retrieval workflow itself is deterministic.

```sh
python -m src.axiom.cli ask 'What was the Bihar Urban CPI index in June 2026?' --brief
python -m src.axiom.cli stage
python -m src.axiom.cli review axiom:cpi-rate-reconciliation@3
python -m src.axiom.cli --registry artifacts/phase3/demo/sandbox_reviews.jsonl --sandbox-ledger verify artifacts/phase3/demo/D.json
```

The operational registry stores local human decisions under `.axiom/`. Staging creates pending proposals. For human approval, rejection and restoration, see the [review workflow](docs/phase3/04_ontology_workflow.md). The sandbox ledger bundled with the demo is labelled, read separately and cannot be used as the default operational ledger. To evaluate an unapproved calculation, add `--experimental` to ask and to evidence replay. Normal calculations require a reviewed active rule.

## Phase 4 · Integrated intelligence platform

[Executive summary](docs/phase4/06_executive_summary.md) · [Evaluation](docs/phase4/04_end_to_end_evaluation.md) · [Review walkthrough](docs/design_review_demo.md)

From the repository root, with the frozen December 4 SQLite database and its raw CPI/API and publication evidence available in the existing `data/` layout:

```sh
python3.13 -m venv .venv313
. .venv313/bin/activate
python -m pip install -r requirements.lock
shasum -a 256 -c artifacts/phase4/preserved.sha256
shasum -a 256 -c artifacts/phase4/holdout.sha256
python -m unittest discover -s tests -v
python -m scripts.phase4.demo
python -m scripts.phase4.evaluate
python -m scripts.phase4.planning_metrics
```

Keep a copy of the frozen store and raw evidence together. If the data are absent, restore the authorised bundle before running the offline demos. Phase 1 acquisition scripts retrieve data from official sources and may retrieve later values. Keep refreshes in a separate workspace or data version. See [snapshot access and reproduction conditions](docs/phase4/05_architecture.md).

```sh
python -m src.axiom.platform ask 'What was All India headline inflation in October 2026?' --brief
python -m src.axiom.platform --sandbox capabilities --series Back
python -m src.axiom.platform --sandbox ask 'Compare Tamil Nadu and All India headline inflation for October 2026 and show which divisions account for the gap.' --brief
python -m src.axiom.platform --sandbox impact artifacts/phase4/demo-publication-event.json
python -m src.axiom.local_ui --sandbox
```

Open the address printed by the local interface. Run `python -m scripts.phase4.smoke` to check all views on a temporary loopback server. `scripts.phase4.demo` creates expressly labelled simulated reviews under `artifacts/phase4/`. Its saved ledger ends after a restore to V2. The artifact contains both the V2 and V3 investigation outputs, including the saved V3 claim. Actual review uses the [owner-authorised Phase 3 workflow](docs/phase3/04_ontology_workflow.md).

Use `platform ask --save FILE` to export evidence and `platform verify FILE --mode both` to replay it with the same registry namespace. `platform ask --index` opts into recording verified investigations. With sandbox mode, supply a separate `--store` path before indexing. The impact command takes an explicit rule or publication event. This keeps verification and revalidation read-only.

Optional current-source checks and live model execution:

```sh
MOSPI_LIVE_VALIDATION=1 python -m unittest discover -s tests -p test_references.py -v
python -m scripts.phase4.evaluate --model qwen2.5:7b-instruct-q4_K_M
python -m scripts.phase4.evaluate --model qwen2.5:7b-instruct-q4_K_M --conventional
python -m scripts.phase4.evaluate --model llama3.2:3b
```

Live-source checks write isolated request captures. Live model runs use existing models over local Ollama. Saved model traces are available for offline inspection. The deterministic planner and demo require neither a running model nor an external account.

## Phase 5A · Design review readiness & independent evaluation

[Phase 5A summary](docs/phase5/08_executive_summary.md) · [Design review prep](docs/phase5/05_design_review_preparation.md) · [Reviewer accessibility](docs/phase5/07_reviewer_accessibility.md) · [Study guide](docs/phase5/09_project_study_guide.md)

Note for reviewers: `data/processed/cpi.sqlite` (`278 MB`) and `data/raw/` (`117 MB`) are Git-ignored (`~160 MB` compressed as a frozen bundle). Native Windows reviewers should use WSL2 or Docker because `src/axiom/registry.py` and `src/axiom/impact.py` use POSIX `fcntl`/`pwd` file locks, and Poppler `pdftotext` is required for PDF edition replay.

```sh
# Blind external question-set evaluation (runtime sees only question strings)
python -m scripts.phase5.blind_eval --questions path/to/blind_questions.jsonl --out artifacts/phase5/blind_results.json

# Open-ended investigation experiment (frozen 6 objectives, deterministic vs local Ollama)
python -m scripts.phase5.objectives
python -m scripts.phase5.investigate_exp --routes phase4_single_shot fixed_template
python -m scripts.phase5.score_investigations
```

### Phase 6B factual questions

The default `ask` command and loopback UI use the typed factual workflow with
the local Ollama model `qwen2.5:7b-instruct-q4_K_M`. The platform CLI accepts
`--model` to select another installed local model. The archived Phase 4
investigation is available with `python -m src.axiom.platform ask --legacy ...`.
Use that flag for the older decomposition walkthrough above.

Run `python -m src.axiom.cli chat` for a multi-turn session. Enter one question
per line and use `/reset` to clear the session. The local UI also offers a reset
button and keeps each browser session separate while the server is running.
Evidence and evaluation instructions are in `artifacts/phase6b/handover.md`.

## Phase 6B evaluation status

Phase 6B implemented the operational factual CPI route, but its independent held-out evaluation did not meet the reliability targets. Supported end-to-end correctness was 12/26 (46.2%) after a disclosed post-execution ground-truth adjudication; the original preregistered scoring is also preserved. The evaluation found one context-dependent wrong-scope numerical answer that passed verification and broad unnecessary rejection. Phase 6B is not independently validated as sufficiently reliable for Phase 6C integration. See `artifacts/phase6b_holdout/handover.md` and `failure_analysis.md` for denominators, failures, limitations, and reproduction details.

## Versioned source versus local data

Source code, tests, documentation, evaluation manifests, results, and provenance hashes are versioned. Acquired datasets, processed databases, and raw third-party captures stay local and are excluded from Git. Their local preservation, version/hash requirements, and fresh-acquisition limitations are documented in `docs/repository-data.md`.
