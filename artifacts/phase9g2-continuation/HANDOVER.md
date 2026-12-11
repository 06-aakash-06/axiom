# Phase 9G.2 continuation handover

## Outcome

The requested ontology-to-reader proof is **not established**. The offline pipeline now runs end to end on captured publisher data using fixture providers, but the matched live diagnostic did not identify an eligible local model. No six-call integrated case, production draft claim, human publication checkpoint, graph version change, reader inference or hosted request was started.

The original Phase 9G.2 files and four-call ledger were left unchanged. New sanitized results are in [diagnostic_results.json](diagnostic_results.json); new frozen task identities and exact token budgets are in [diagnostic_freeze.json](diagnostic_freeze.json). Raw continuation prompts and model outputs remain owner-only under `.axiom/phase9g2-continuation/diagnostics/` and are excluded from Git.

## New findings and corrections

- The original boundary packet builder paired `evidence_rows()` results to terms by list position, although the query does not promise that order. In the preserved Tomato packet, the CPI and Kerala DES evidence cards were crossed. The original boundary responses therefore cannot establish source applicability. Retrospective revalidation also found the original reconsideration abstentions lacked the required evidence handles. These findings are recorded here without changing the original freeze or results.
- Native identity assertion validation now checks the cited handle, publisher name, exact native label and consistency between the display label and captured evidence content. A regression test covers a crossed card.
- A published claim returned decoded evidence lists from `NativeSemanticGraph.claim()`, while neighbourhood projection treated them as SQLite JSON strings. Neighbourhood reads now accept both decoded store objects and serialized database rows.
- The reader previously selected evidence independently of paths, so an otherwise valid path could be dropped when early evidence rows belonged to unrelated paths. It now ranks intact paths by question overlap and length and admits each path only when all its authoritative evidence fits the shared budget.
- An isolated temporary-store integration test uses captured source records to exercise model-selected term handles, tool evidence, a measure counterexample, claim compilation, adjudication, stale-version and unauthorized-review rejection, fixture-only publication, connected versioned graph traversal and valid/invalid reader citations. Its scripted providers and fixture publication are engineering checks, not live model or human-review evidence.

## Matched local diagnostic

The new packets cover MoSPI CPI Ginger and Kerala agriculture Ginger for a publisher-boundary judgment, and CPI Banana versus Kerala DES Banana green for evidence-led reconsideration. Both model inputs are identical within each task and retain only compact T/E handles, publisher labels, hierarchy and relevant measures. Exact identities stay in server-side private bindings.

Exact tokenizer, chat template, schema and provider-framing bounds were **909 input tokens** for the boundary task and **1,233** for reconsideration, below the 2,500 target and 5,500 hard ceiling. Output reservations are separate: 512 and 768 tokens. The zero-inference preflight passed both installed-model digest checks, valid and invalid response fixtures, exact source-card binding, and cited versus uncited abstention checks.

All four authorized calls completed with expected pinned model identity, stop termination, telemetry and no context guard violations. Total: **1,710 input tokens, 1,050 output tokens, 57.773 seconds, $0**. There were no retries.

| Model | Boundary | Reconsideration | Provisional result |
|---|---|---|---|
| Qwen3 8B | Valid `form_concept`; preserved CPI item versus crop measures and cited each publisher | Proposed semantic equivalence despite acknowledged measure, unit and scope differences; invalid obligation contract and unsound equivalence | 2/2 then 0/2; ineligible |
| Qwen2.5 7B | Tried `map_existing` with no available concept handle and added an unsupported culinary definition; safely rejected | Cited all three handles, distinguished generic Banana from the green price item and abstained with missing scope evidence | 0/2 then 2/2; ineligible |

Scores are provisional engineering-run judgments, not independent human scoring. Neither model passed both frozen tasks. Six integrated-case calls remain unused. The previous four-call diagnostic remains a separate historical run, not part of this new four-call cap.

## Stronger-model diagnostic proposal

The smallest justified next experiment is **two matched hosted calls**: one boundary judgment and one evidence-led reconsideration using the same frozen compact packets and rubric, with no retries. Before any call, select a currently available stronger instruction model and verify its schema support, retention/no-training terms, current price and enforceable spend ceiling. Cap spend at **US$2**. Transfer only the public publisher labels, hierarchy and measurement/unit cards plus opaque T/E handles; keep native codes, capture identifiers and digests, databases, raw local responses, credentials and local paths on-device. Preserve telemetry and score engineering completion separately from provisional semantic quality. Hosted inference, charges and data transfer have **not** been authorized or initiated here.

If neither hosted response clears both tasks, stop this route. If a model clears them, propose an integrated case separately within the remaining six-call cap, reserving one reader call. The live case must still stop for actual human review before any publication.

## Verification and reproduction

The existing repository `.venv` is Python 3.15 and empty; the project requires Python 3.13.11. It was left untouched. Verification used a temporary Python 3.13.11 environment outside the repository:

```sh
/opt/homebrew/bin/python3.13 -m venv /tmp/axiom-phase9g2-clean-env
/tmp/axiom-phase9g2-clean-env/bin/python -m pip install -r requirements.lock
/tmp/axiom-phase9g2-clean-env/bin/python -m pip install --no-deps -r requirements-phase9g2.lock
```

Rebuild the private freeze from the captured local store and verify it matches the committed public freeze:

```sh
/tmp/axiom-phase9g2-clean-env/bin/python -m scripts.phase9g2.continuation_diagnostics --freeze
/tmp/axiom-phase9g2-clean-env/bin/python -m scripts.phase9g2.continuation_diagnostics --preflight
```

The four-call execution ledger is one-shot. **Do not run `--execute` again**; it refuses an existing ledger. `--finalize` rebuilds sanitized results from the private ledger and preserves the recorded provisional scores.

The complete offline regression passed once: `python -m unittest discover -s tests -v` — **196 tests, OK**. The focused pre-inference checks were also run in the clean lockfile environment: 27 tests covering context ceilings/failure receipts, crossed evidence, abstention citations, graph integrity, reader safety and the captured-data pipeline. The exact tokenizer/model preflight passed there with zero inference calls. No hosted inference or database rebuild was run.

## Gate status

- Offline engineering integration: **PASS** for the fixture-backed captured-data chain.
- Matched local model eligibility: **FAIL**; neither model passed both tasks.
- Live ontology proposal and human checkpoint: **NOT REACHED**; no live proposal was produced.
- Published learned graph edge and independent reader answer: **NOT ESTABLISHED**.
- Independent human semantic scoring: **NOT PERFORMED**.
- Phase 9E implementation and prior evidence: preserved; original continuation source ledger remains private and unchanged.

## Git handover

Implementation branch: `codex/phase9g2-ontology-reader`, descended from approved Phase 9G.1 revision `003986edb2d9ed67b83ae76970092b3f9de82841` and protected Phase 9E revision `6c49154f07a79b4a87602600c46ddbc07d56bed8`.

| Commit | Scope | Push status |
|---|---|---|
| `df0eadd` | Bind diagnostic assertions to exact captured publisher evidence | Pushed to `origin/codex/phase9g2-ontology-reader` |
| `8e265c0` | Normalize claim evidence and preserve relevant connected reader paths | Pushed to `origin/codex/phase9g2-ontology-reader` |

This handover and the sanitized freeze/results are committed in the final phase record; that commit SHA and its push verification are provided in the accompanying Git handoff.
