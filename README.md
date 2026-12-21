# Axiom Research Workspace

Axiom investigates bounded economic questions against captured official statistics. It resolves the requested native series and period, retrieves observations, replays publisher evidence, runs qualified calculations, and exposes the full investigation in a browser.

![Research Workspace home screen](docs/research-platform/workspace.png)

## Run locally

Clone the public application repository and obtain the separate versioned capture bundle through the evaluator's approved transfer channel. The application requires the frozen publisher captures for reproducible verification.

```sh
git clone --branch codex/research-platform https://github.com/06-aakash-06/axiom.git
cd axiom
python3 scripts/research_data.py install /path/to/axiom-research-data-v1.zip evaluator-data \
  --sha256 3adf7b02bf847a84063ef09351ce6ca993ee44dfd3fcb11a7c8c03ef8da3c416
docker compose up --build --wait
```

Open [http://127.0.0.1:8765/ask](http://127.0.0.1:8765/ask). Docker Compose and Python 3.11 or newer are required for this setup. The image includes Python 3.13 and Poppler. Deterministic research works without Ollama. For model interpretation and the specialized live Transport run, start Ollama on the host and pull the relevant models.

```sh
ollama pull qwen2.5:7b-instruct-q4_K_M
ollama pull ministral-3:8b-instruct-2512-q4_K_M
```

The location of the data directory, browser port, and Ollama origin are configurable in `.env`. See [Evaluator Quickstart](docs/research-platform/QUICKSTART.md) and [Portability validation](docs/research-platform/PORTABILITY.md).

## Explore the captured data

| Dataset family | Native scope |
|---|---|
| MoSPI CPI | Monthly index and published YoY rate by category, geography, sector and edition |
| OEA WPI | National monthly item or aggregate index, base 2022–23, explicit snapshot selection where captures overlap |
| PPAC | Daily metro petrol and diesel retail quotations, plus monthly means when every calendar day is captured |
| Kerala DES Market Intelligence #85 | Published monthly market-centre prices with native commodity variety and unit |
| Kerala DES Statewide Essential Prices #86 | Published statewide monthly item prices |
| Kerala DES Agricultural Statistics 2024–25 | Selected crop-year area, production and yield and selected monthly farm prices |

Try “What was WPI All Commodities in October 2026?”, “Compare PPAC petrol prices in Delhi and Chennai on 2026-11-05”, or “Show DES #86 Carrot prices from January 2026 to June 2026.” The examples fill the same editable form as typed questions. Axiom asks for clarification if multiple native series, editions or captures fit. Structured scope selection lets you choose a series and capture directly.

See the [supported question catalogue and capability matrix](docs/research-platform/CAPABILITIES.md).

## How verification works

The general workspace compiles deterministic or evaluator-confirmed model interpretation into a typed operation. It binds series and capture identifiers through the catalogue, validates dimensions and budgets, and retrieves only requested operands. Publisher bytes and source rows are replayed separately for CPI, WPI, PPAC and the three Kerala families. The answer exposes verified rows, exact fractions, source URLs and checksums, the actual execution events, unresolved evidence obligations and expandable model receipts. The versioned reviewed semantic graph supplies navigation where relevant.

**Demo** opens the recorded Transport case. **Live Demo** executes the predefined Transport investigation with the pinned local model and completion controller. **Ask** runs general questions with confirmed intent and deterministic tools. The original submission and historical acceptance evidence remain available. [Architecture](docs/research-platform/ARCHITECTURE.md) · [Original submission](artifacts/submission/Axiom-Evaluation-Report.pdf)

## Evaluation and limits

- [Acceptance and generalization](docs/research-platform/ACCEPTANCE.md)
- [Kerala generalized investigation](docs/research-platform/KERALA.md)
- [Transport investigation and container rerun](docs/research-platform/TRANSPORT.md)
- [Data distribution and deployment](docs/research-platform/PORTABILITY.md)
- [Release manifest](docs/research-platform/RELEASE.md)

Axiom uses frozen captures, finite operation budgets and explicit statistical scopes. The current build supports single-local-user sessions. Missing observations and ambiguous interpretations are visible. Cross-series association describes paired changes, and causal attribution requires a research design and evidence beyond these captures.
