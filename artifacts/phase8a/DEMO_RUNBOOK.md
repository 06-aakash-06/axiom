# Axiom demonstration runbook — frozen for review

- **Application revision:** 5c7cc34a765791a9fc32ba50456edab5b147db9b
- **Phase 8A docs:** documentation-only; not the application revision.
- **Inference boundary:** no live model call was made while preparing this runbook. Commands marked **NOT EXECUTED IN PHASE 8A** are checked by source inspection only.

## 1. Environment prerequisites

- macOS with the repository checked out and the shell in its root directory.
- Python 3.13.11 and the existing .venv313 environment with requirements.lock installed.
- The authorized, frozen local CPI SQLite database and raw evidence bundle.
- Poppler pdftotext for the PPAC PDF adapter.
- Ollama available on loopback, with qwen2.5:7b-instruct-q4_K_M already installed.
- For the browser demonstration, port 8765 unused.

The large data directory, model weights, local environment and local rule ledger are ignored from Git. Exact replay requires the matching authorized bundle. Do not reacquire or overwrite it during the review.

### Non-inference availability checks

From the repository root:

    .venv313/bin/python --version
    pdftotext -v
    ollama list

These checks do not call model inference. They were **NOT EXECUTED IN PHASE 8A**; their expected use is based on environment and source inspection.

## 2. Start the local interface

    PYTHONPATH=. .venv313/bin/python -m src.axiom.local_ui --sandbox --port 8765

**NOT EXECUTED IN PHASE 8A.** Source-inspected entry point: src/axiom/local_ui.py. The server binds to 127.0.0.1. The sandbox uses the isolated Phase 4 demonstration review ledger. It does not make a hosted call.

Open:

    http://127.0.0.1:8765/investigation

The factual question view is at the root URL. Do not enter a question there until ready to make a live local model call.

## 3. Safe scope-confirmation procedure

1. Use the investigation view.
2. Paste one recommended question below and choose **Preview scope**.
3. Read the displayed category, geography, population, reference period, comparison period, measure and evidence purpose aloud.
4. If any field differs from the request, do not confirm. Use **Reset investigation**, then stage a corrected supported question.
5. Only after the displayed scope matches, choose **Confirm and run**. This begins local Qwen inference and tool execution.
6. Read status, source IDs, findings, completeness obligations and unresolved limitations.
7. Reset before changing the investigation target.

The confirmation token is session- and revision-bound. A stale or foreign token is rejected.

## 4. Recommended live questions

### A. Delhi Urban housing mechanical explanation

    Explain Housing, water, electricity, gas and other fuels CPI annual inflation in NCT of Delhi (Urban) from 2026-09 to 2026-10 with native evidence.

Expected from the preserved case: published rate movement **−0.01 percentage points**. The separate index-derived diagnostic is about **+0.05939 pp** from the current index and **−0.07033 pp** from the year-earlier index, using the numerator-first convention. Expected objective status is supported findings. This is mechanical evidence, not a causal explanation.

### B. Tamil Nadu transport with qualified context

    Investigate Transport CPI annual inflation in Tamil Nadu (Combined) from 2026-09 to 2026-10 with qualified context.

Expected from the saved development trace: published movement **+0.72 pp**; crude WPI **+6.1754%**; Chennai petrol and diesel and personal-transport fuel CPI flat; passenger-services CPI index **+0.3241%**. Expected status is insufficient mechanism evidence. Use the saved trace if action order or live inference differs.

The natural-language route maps “Investigate” to its mechanism objective. It does not establish a divergence-specific objective; do not describe the live route as a dedicated divergence agent.

## 5. Factual CLI entry point

The platform command defaults to the Qwen factual proposal provider. It performs live local inference:

    PYTHONPATH=. .venv313/bin/python -m src.axiom.platform ask 'What was All India headline inflation in October 2026?' --brief

**NOT EXECUTED IN PHASE 8A.** The preserved answer is **6.09%**, unit percent_yoy, and the source marks October provisional. Historical output: artifacts/phase6f/factual-cli.log. Use this saved output if Ollama is unavailable or a live response fails; do not claim the saved answer was freshly generated.

The interactive factual CLI is:

    PYTHONPATH=. .venv313/bin/python -m src.axiom.cli chat

**NOT EXECUTED IN PHASE 8A.** It uses `/reset` to clear conversational context. Each `platform ask` command is a separate process/session.

## 6. Investigation CLI entry point

The source-inspected interactive confirmation entry point is:

    PYTHONPATH=. .venv313/bin/python -m src.axiom.investigation_agent --question 'Explain Housing, water, electricity, gas and other fuels CPI annual inflation in NCT of Delhi (Urban) from 2026-09 to 2026-10 with native evidence.'

**NOT EXECUTED IN PHASE 8A.** It prints the proposed scope; inspect it and type exactly YES only if every field is correct. Any other input cancels. The CLI entry creates a new session per invocation. The typed request path accepts a JSON request but bypasses the natural-language preview, so it is not the recommended review demonstration.

## 7. Saved trace fallbacks

These commands inspect existing saved output and make no inference call:

    jq -c '{case, status:.run.status, findings:.run.findings, completeness:.run.completeness}' artifacts/phase6f/live-demonstration.jsonl

    jq -c 'select(.case == "tamil-nadu-transport" or .case == "kerala-brinjal") | {case, status:.run.status, findings:.run.findings, obligations:.run.completeness.obligations}' artifacts/phase6f/live.jsonl

    jq -c 'select(.case == "X06") | {case, scoring, result:.result}' artifacts/phase7a/replay-qwen.jsonl

The first record is Delhi housing; the second includes Tamil Nadu transport and Kerala brinjal; the third shows the corrected no-claim Coastal-scope replay. All three files are preserved historical traces.

## 8. Reset and shutdown

- Investigation page: choose **Reset investigation** before a new target.
- Factual page: choose **Reset conversation** before changing conversational scope.
- Factual CLI chat: type /reset.
- Restarting the local server clears all in-memory UI sessions. It does not alter source files or the frozen dataset.
- Stop the server with Ctrl-C.

Do not delete .axiom/reviews.jsonl or data files as a reset step.

## 9. If Ollama or a live response is unavailable

1. Do not switch to a hosted provider or download another model.
2. Keep the failed response visible and do not retry the frozen benchmark as if it were the same run.
3. Use the saved trace fallbacks above and clearly say the values came from the preserved run.
4. For an incorrect or uncertain scope, do not confirm or repeat the question with guessed labels. Reset and use the saved supported-scope trace.
5. If a source is unavailable, report the application’s clarification/abstention or coverage status. Do not infer a missing value.

## 10. Commands intentionally not listed as quick-demo steps

Historical evaluation runners in artifacts/phase6f/run_live.py and artifacts/phase7 contain frozen or exclusive-output traces. A new execution would be a new inference run and can create additional results. Use only when an expressly approved new evaluation is planned; it is outside the Phase 8A freeze.
