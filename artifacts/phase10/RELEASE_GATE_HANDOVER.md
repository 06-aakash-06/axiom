# Phase 10 release-gate handover

**Date:** 12 December 2026

**Branch:** `codex/phase10-product-completion`

**Hosted spend:** ₹0

**Authoritative graph:** unchanged

## Result

The corrected open discovery case stopped after one provider request at `compiler_selection`. It produced no model decision, evidence request, semantic claim or human-review candidate. The boundary case was not started. No reader allocation was used, nothing was published, and there was no retry. The sanitized public receipt is [release-gate-v1-results.jsonl](release-gate-v1-results.jsonl); the exact local telemetry remains in the ignored `.axiom/phase10/release-gate-v1/` workspace.

The provider returned HTTP 400 with `invalid_request_error` / `json_validate_failed` and the message that JSON validation failed, referring to `failed_generation` for details. That detail was not retained in the safe receipt, so the specific invalid generated text and violated provider-side condition are unrecoverable. Do not attribute this to a missing field, extra field, bad candidate ID, token truncation or an application validator: no model object reached local validation.

The single request was reconstructed offline from the frozen case and its SHA-256 matched the failed attempt receipt. It used Groq strict JSON Schema mode with a closed object containing only `candidate_id`, an enum of the 12 displayed open-case candidates plus `abstain`, and no additional properties. The reasoning-inclusive completion ceiling was 896; the frozen input upper bound was 6,753 tokens and the stage reservation was 7,905 including the safety reserve. The `/models` check returned HTTP 200 and listed `openai/gpt-oss-120b`. The inference response reported no input, completion or reasoning usage fields; rate-limit headers showed 999 requests and 5,852 tokens remaining. These headers do not establish billed token usage. Elapsed request time was 2.207 seconds.

The attempt ledger records one failed `open_explorer` attempt, zero boundary attempts, zero reader attempts, and no missing historical ledger changes. The old Phase 10 failure and ledger were preserved. The new freeze and budget receipt are [release-gate-v1-preflight.json](release-gate-v1-preflight.json). Its private case digests were checked and both cases' budgets were rebuilt exactly before live execution.

## Verification

- **Offline regression:** 248 tests passed on Python 3.13.11. The live `tests/test_references.py` module was excluded; the run included all other test modules. `compileall` and `git diff --check` passed.
- **Compiler mechanics:** the fixture-only path reached a reviewable candidate with three simulated stages and two evidence-tool calls, but made zero network/model calls. This is contract evidence, not semantic proof or approval.
- **Factual UI:** eight local route checks covered both YoY and index for the four required CPI references. Each answer passed independent binding verification. The real `/investigation` preview-and-confirm route passed CPI arithmetic and operand/result replay with zero model calls. The captured October release vintage remains intact. See [the route smoke receipt](release_gate_product_route_smoke.json).
- **Discovery:** the endpoint-balanced captured-data results remain as previously reported; this release gate did not rerun or alter them.

## Reviewer readiness and submission gaps

The full reviewer restore remains blocked. The original owner-supplied manifest and its separately trusted SHA-256 were not available in this checkout. A locally generated manifest is not accepted as a trust anchor. The documented content requirement is 500,898,689 uncompressed bytes across 1,115 files, including 12 pinned captures; compressed transfer size and a current clean restore time remain unknown. Restore is an authorized owner action.

The assignment brief itself is not present as a source document in this repository; [the older requirement audit](../../docs/phase5/03_assignment_requirement_audit.md) says it was based on a Phase 5A handover specification. The ignored local [submission package draft](../../.axiom/phase10/SUBMISSION_PACKAGE.md) still describes a three-page report, eight-slide deck and three-minute video as pending. No completed final report, deck or video was found in the tracked submission package. Match the final package against the actual assignment brief if the owner can supply it.

## Startup and remaining actions

Start the local application against the isolated Phase 10 store:

```sh
AXIOM_SEMANTIC_STORE=.axiom/phase10/release-gate-v1/semantic.sqlite \
  .venv313/bin/python -m src.axiom.local_ui --port 8765
```

Open `http://127.0.0.1:8765/` for factual CPI retrieval, `/investigation` for the verified decomposition workflow, `/discovery` for captured economic discovery, and `/knowledge-review` for any reviewable campaign runs. No review command exists for this failed run because there is no claim.

The reviewer setup command, when the owner supplies the authorized bundle and original manifest, is:

```sh
AXIOM_REVIEWER_DATA_MANIFEST=/authorized/restore/original-bundle.sha256 \
AXIOM_REVIEWER_MANIFEST_SHA256=<trusted-out-of-band-digest> \
PYTHON_BIN=python3.13 scripts/phase10/reviewer_setup.sh
```

Minimum remaining submission work: obtain the actual assignment brief if available; arrange authorized reviewer data and its trusted original manifest; prepare the report, deck and demo from the verified fallback; state the failed semantic gate plainly; make no claim of human approval, knowledge reuse or live agentic success. The live model-tuning gate is closed after this failure.

## Git lineage

- `2c3611c` — release-gate implementation, tests and reviewer corrections (pushed).
- `717a22f` — fresh candidate and request-budget freeze (pushed before inference).
- The sanitized result and this handover are committed separately after the failed attempt; no `main` change or force-push was made.
