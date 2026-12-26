# Axiom

Axiom is an economic research workspace for India's official statistics. It combines LLM-proposed analytical intent with deterministic scope binding, read-only SQLite queries, source receipts and numerical checks. A controller tracks unresolved evidence and can return a partial result or ask for clarification.

```text
Question → typed model proposal → scope binding and confirmation → read-only tools
                                                        ↓
                                  source and arithmetic checks → answer or partial result
```

The model helps interpret questions and select bounded actions. The analytical engine selects data and computes results. Evidence checks and completion rules determine what can be reported. A reviewed semantic graph provides scoped links between sources. Explicit structured requests can use the analytical path without model calls. See the [architecture and tool contracts](docs/final/AGENTS.md) and [platform architecture](docs/release/ARCHITECTURE.md).

## Evaluation at a glance

| Historical evaluation | Result and conditions |
| --- | --- |
| Fresh Qwen run on candidate `ab67a3f` | 96/96 expected numerical slots correct across 12 exposed CPI questions. Eight results were answered and four partial. The benchmark runner automatically confirmed plans. |
| Saved-plan replay | 12/12 recorded plans reproduced their rows, coverage and status with zero model calls. This tests execution conditional on the saved plans. |
| First-attempt unseen set on `ab67a3f` | Three exact answers, three appropriate clarifications, two semantic misses, one threshold defect and four quota exits across 13 questions. |
| External claims in the 12-question run | One of 17 claims was flagged supported in the original report. A later stricter review classified that passage as contextual and found no fully verified obligations. |

The 12-question benchmark was exposed during development. Its numerical slots are rubric-defined values, not independent questions. Correct arithmetic does not establish that a plan captures the user's full intent. The latest evaluator release, `1a63ac9`, was not freshly benchmarked. See the [benchmark report](docs/final/BENCHMARK-REPORT.md) for model comparisons, tolerances and historical results. The later external-evidence review is summarized in the [experimental branch](https://github.com/06-aakash-06/axiom/tree/codex/portfolio-experiments).

## Additional experiments

Post-submission experiments investigated semantic plan intent and external-evidence classification. These are research findings, not capabilities integrated into the evaluator release. In the Semantic Intelligence V3 10-case holdout, intent correctness rose from 6/10 to 8/10; remaining errors and the small sample limit the result. External Evidence V2 reached 10/10 on a corrected 10-case replay, but that replay was non-blind. Neither experiment used fresh model inference. The [experimental summary](docs/experiments/README.md) provides development results, numerical-slot results, methods and limitations. It publishes sanitized findings, not the experimental implementation or the private materials needed for independent reproduction.

## Explore

- [Evaluator overview](https://axiom-demo-20wr.onrender.com/) and [benchmark explorer](https://axiom-demo-20wr.onrender.com/benchmark) contain recorded walkthroughs. Hosted access may require a separately supplied token and the service may sleep.
- [Live workspace](https://axiom-demo-20wr.onrender.com/ask) supports CPI-only requests when the service and any configured model provider are available. Recordings are not live inference.
- [Transport investigation](docs/final/TRANSPORT-REPORT.md) demonstrates bounded action selection, evidence obligations and causal restraint. [Kerala investigation](docs/final/KERALA-REPORT.md) shows a deterministic, cross-source correlation and sensitivity analysis.
- [Recorded question summaries](src/axiom/evaluator_recordings/) contain the saved evaluator walkthroughs. They are summaries rather than raw model traces.

## Run and test

Python 3.13 is required. The [quickstart](docs/research-platform/QUICKSTART.md) covers Docker and local execution. Full data-backed execution requires an authorized private bundle. The public repository does not include the CPI snapshot or other restricted captures. See [data access and redistribution](docs/research-platform/DATA-ACCESS.md). Some hosted functionality also requires provider credentials.

To run synthetic contract and evidence-checking tests without publisher data or model calls:

```sh
python3.13 -m venv .venv
.venv/bin/python -m pip install --no-deps -r requirements.lock
.venv/bin/python -m pip install pytest
.venv/bin/python -m pytest -q tests/test_analytical_contracts.py tests/test_research_claims.py
```

These tests exercise typed analytical contracts and synthetic external-evidence checks. They do not reproduce the data-backed benchmark. The [CI workflow](.github/workflows/ci.yml) lists a broader test selection, and the [evaluator documentation index](docs/release/EVALUATOR-INDEX.md) links operational, semantic and evaluation material.

## Project scope

The frozen CPI snapshot contains 1,514,120 observations. Full local mode also supports selected WPI, PPAC and Kerala DES data, subject to the authorized bundle and native coverage. Source identities, periods, units and vintages matter when combining datasets. Graph relationships authorize specific uses and do not establish causality or row-level lineage.

Axiom was developed for an assessment. AI coding assistants were used substantially during development, testing and documentation. The project is a research prototype, and the reported results are scoped to the documented runs.
