# Design-review demonstration runbook

Run from `/Users/aakash/Documents/Intern-2` with Python 3.13, Poppler and the authorized frozen data bundle. Live runs use the already installed `qwen2.5:7b-instruct-q4_K_M` on Ollama loopback. Use unused output names because the runner preserves prior traces.

## 1. Confirm the scope in the local UI

```sh
.venv313/bin/python -m src.axiom.local_ui --sandbox --port 8765
```

Open [Scoped investigation](http://127.0.0.1:8765/investigation). Paste the following question and choose **Preview scope**. Check the target and periods, then choose **Confirm and run**. Allow about 20 seconds for the recorded housing case, with variation on live runs.

```text
Explain Housing, water, electricity, gas and other fuels CPI annual inflation in NCT of Delhi (Urban) from 2026-09 to 2026-10 with native evidence.
```

Expected headline **−0.01 pp** published YoY. The mechanical diagnostic has an approximately **+0.05939 pp** current-index effect and **−0.07033 pp** prior-year-index effect. The diagnostic concerns index-derived rates. Use **Reset investigation** before switching scope.

The same confirmation flow is available in the CLI. Type literal `YES` after inspecting the proposal.

```sh
.venv313/bin/python -m src.axiom.investigation_agent --question 'Explain Housing, water, electricity, gas and other fuels CPI annual inflation in NCT of Delhi (Urban) from 2026-09 to 2026-10 with native evidence.'
```

## 2. Show descriptive divergence

```sh
PYTHONPATH=. .venv313/bin/python artifacts/phase6f/run_live.py artifacts/phase6f/local-brinjal.jsonl --case kerala-brinjal
```

Kerala Combined brinjal has **+1.05 pp** published CPI annual-rate movement versus **−5.0214 pp** for annual growth derived from the Kerala DES price levels. Inspect the `published` and `derived_from_native_levels` tags, source IDs and the descriptive divergence. The two populations and native constructs remain distinct.

## 3. Show verified transport evidence with an unresolved mechanism

```sh
PYTHONPATH=. .venv313/bin/python artifacts/phase6f/run_live.py artifacts/phase6f/local-transport.jsonl --case tamil-nadu-transport
```

Tamil Nadu Combined transport's published YoY increased **0.72 pp**. The mechanical index decomposition replays. Crude WPI rose **6.1754%**, both Chennai pump series were flat, and passenger-service CPI rose **0.3241%**. The scoped contemporaneous pump-price implication lacked support. Statewide exposure and channel identification remain unresolved. The recorded run took 55 seconds, so keep the saved trace available.

## 4. Optional missing-data example

```sh
PYTHONPATH=. .venv313/bin/python artifacts/phase6f/run_live.py artifacts/phase6f/local-clothing.jsonl --case maharashtra-clothing-missing
```

September and October 2025 published annual rates are unavailable for the scoped Maharashtra Urban clothing case. The saved run records rejection and abstention with no numerical headline.

## Saved trace fallback and checks

```sh
jq 'select(.case == "tamil-nadu-transport" or .case == "kerala-brinjal") | {case, status: .run.status, findings: .run.findings, obligations: .run.completeness.obligations}' artifacts/phase6f/live.jsonl
jq '{case, status: .run.status, findings: .run.findings}' artifacts/phase6f/live-demonstration.jsonl
jq '{case, status: .run.status, gaps: .run.gaps}' artifacts/phase6f/live-continuation.jsonl
shasum -a 256 -c artifacts/phase6f/manifest.sha256
shasum -a 256 -c artifacts/phase6f/demonstration-manifest.sha256
PYTHONPATH=. .venv313/bin/python artifacts/phase6f/check_traces.py
PYTHONPATH=. .venv313/bin/python artifacts/phase6f/check_ui.py
PYTHONPATH=. .venv313/bin/python artifacts/phase6f/check_preservation.py
.venv313/bin/python -m unittest discover -s tests -v
```

To demonstrate the factual CLI separately, run `.venv313/bin/python -m src.axiom.platform ask 'What was All India headline inflation in October 2026?' --brief`. The verified value is **6.09%**. The saved investigation traces can be inspected without an inference server. The replay checks and real local routes require the authorized data bundle.
