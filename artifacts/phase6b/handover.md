# Axiom Phase 6B handover

## What changed

The default platform CLI, standard CLI and local HTTP UI route factual CPI questions through `src/axiom/factual.py`. The LLM proposes an operation, measure and literal question spans. Recognized labels are provided as hints. Deterministic resolution binds those spans against the frozen catalogue and checks recognizable question constraints independently of the proposal. An accepted request carries a dataset, operation, operand scope, comparison period and field origins. Rejected turns report a disposition and leave verified session context intact.

The existing runtime executes one verified fact for a lookup and two verified facts for a difference or month-on-month calculation. Each claim is checked against the independently accepted operand plan before the existing verifier reselects frozen rows and checks original evidence. The renderer computes the answer from those records and includes the accepted scope. The answer validator checks that payload separately. Comparison subtraction uses percentage points for YoY and index points for index. Month-on-month applies the ratio to adjacent published indices, with four decimal places displayed. This composition currently has a deterministic checker backed by verified operands, rather than a new registry rule or stand-alone historical composition replay.

Session state contains the validated reference scope, last operation and comparison period, result and operand provenance. Explicit overrides take precedence. A scope-only “What about …?” immediately after a difference retains the comparison. A change to index drops the prior comparison. CLI chat scopes memory to the process. The single-process loopback UI uses a random cookie and retains up to 128 sessions in process. Reset clears working memory. Neither entry point persists the session across restarts.

Reused components include the CPI catalogue, `Plan`, frozen snapshot and release archive, `execute_plan`, rule registry, source provenance, `verify_record`, and Ollama proposal interface. The earlier planner and callable Phase 3 compatibility function remain available for existing regression and research workflows. The platform CLI exposes the earlier workflow through `--legacy`. The loopback UI is the HTTP entry point. No new standalone HTTP JSON service was added.

## Before and after

| Request | Prior audit | Phase 6B |
|---|---|---|
| Onion inflation in Atlantis | Could return verified All India General 6.09% for the old headline prompt | Live probe clarified and produced zero claims |
| Suburban CPI | Could silently use Combined | Mocked conflict test clarified and retained prior session scope |
| Aubergine | Could return General CPI | Live Kerala Urban request resolved Brinjal and returned −0.09% YoY |
| Food and beverages division | Lexical routing risk around food measures | Catalogue resolver binds division 01 separately from CFPI |
| Monthly movement | Ambiguous requests could return YoY | Explicit monthly movement rejects a YoY lookup proposal. Kerala onion MoM reproduced −3.0761% in development tests |
| Historical as-of | Could return the current snapshot | Recognized historical cutoff requests receive an explicit refusal. A supported explicit final edition uses the archived release |

The final live conversation returned Tamil Nadu onion October YoY 104.31%, change since September −0.73 pp, Kerala change +2.05 pp, Kerala October onion index 138.01, and Kerala October brinjal index 101.98. Ground truth was scored independently against frozen SQLite rows.

## Verification

- Baseline offline suite 35/35, including 4/4 reference pairs. The first invocation tried pytest, which is absent. The repository uses unittest.
- Final offline suite 42/42, comprising 35 existing tests and seven new test methods. The new suite combines deterministic resolver/verification checks and mocked planner integration. The mocked conversation passed all five turns, with reset and isolation checked separately.
- Assignment references through the new operational route with a scripted planner: 8/8 component observations, covering all four index/YoY pairs.
- Loopback HTTP smoke 5/5 with a scripted planner and two independent cookie jars.
- Live development suite 7/7 on installed Qwen 2.5 7B, including 5/5 conversation turns, one scoped aubergine request and one Atlantis rejection. Earlier prompt iterations had malformed nulls, inherited values copied into literal span fields, and an incorrect index-to-YoY proposal. Those traces are retained separately. The final prompt was tuned on these cases, so this is development evidence. The reserved candidates have not run.
- Live CLI index smoke returned 110.05. Live platform CLI rejected Atlantis without a claim, although its clarification mentioned the model's invented sector span rather than naming the unknown geography.
- All 7 protected hashes matched. The 454-entry baseline manifest records pre-change content. Its final check shows intended changes only among previously recorded paths. The baseline covered source, tests, scripts, docs, research, data and historical artifacts. The root README was outside that manifest and is included in the post-change manifest. New source and test paths are listed in the changed-file manifest. Untracked Git status is supplemental.

## Remaining correctness limits

Natural-language validation is incomplete. A model can omit an unknown parameter in an unrecognized construction. The independent guards cover common forms and the tested failures. Year inheritance is limited to recognizable month names and can require clarification around year boundaries. Historical cutoffs are rejected for recognized forms. The archive supports explicit publication editions where a corresponding release row exists. Cross-geography and cross-sector contrasts, richer index/YoY combinations and explanations remain outside the new factual route. The legacy experimental route retains its historical behavior. The loopback HTTP check used a scripted planner. Real model evidence comes from the evaluation and CLI probes.

## Reproduction

From the repository root:

    .venv313/bin/python -m unittest discover -s tests -v
    PYTHONPATH=.:tests .venv313/bin/python artifacts/phase6b/reference_smoke.py
    PYTHONPATH=.:tests .venv313/bin/python artifacts/phase6b/ui_smoke.py
    PYTHONPATH=. .venv313/bin/python artifacts/phase6b/live.py > artifacts/phase6b/live.jsonl
    .venv313/bin/python artifacts/phase6b/score_live.py
    shasum -a 256 -c artifacts/phase4/preserved.sha256
    .venv313/bin/python -m src.axiom.cli chat

The live command uses an existing loopback Ollama model. The offline suite and HTTP smoke do not need Ollama.

## Interface for the next phase

The provider boundary emits `Intent`. The resolver returns `Request`, including dataset, operation, origin metadata and accepted operand scope. Retrieval produces verifiable structured claims. `verify_binding` independently checks scope before source replay. Keep these boundaries when introducing each dataset's own catalogue, typed operand scope, evidence references and independent verifier. The Phase 6B implementation currently binds CPI through its existing runtime. Adapter registration is a future extension.

The next implementation step is to run an independently reviewed held-out factual evaluation, then use the reviewer-approved Phase 6A slice to define the first complementary dataset contract. Phase 6B ends at factual retrieval and verification.
