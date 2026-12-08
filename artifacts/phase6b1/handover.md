# AXIOM Phase 6B.1 executive handover

**Decision for the 9 December design review.** The revised factual CPI workflow meets the Phase 6B.1 engineering targets on the exposed regression and is ready for a separately authored independent holdout. Any decision about broader reliability or dataset integration should use that independent evidence.

Phase 6B treated a wrong model slot as a reason to reject the whole request, even when the user's words established the right scope. It also retained only the last successful scope. After rejecting a request for Rural, it used the older Combined scope for a dependent month request. The number passed source replay because it belonged to the accepted Combined plan.

Phase 6B.1 reconciles Qwen's proposals with the user's explicit statistical and catalogue evidence before asking the runtime for any observation. It distinguishes stated, inherited, defaulted, and derived values, and makes unresolved overrides persist separately from verified evidence. The semantic checker binds the accepted scope to the question and conversation before retrieval. The original source verifier still checks each operand, and an independent arithmetic replay checks the displayed calculation. The [architecture and diagnosis](architecture.md) describe the statistical contracts, aliases, edition policy, and division of responsibilities.

A failed override leaves verified evidence intact and prevents a dependent turn from silently borrowing the contradicted scope. In the actual local-model confirmation, “Urban instead” changed Assam rice CPI from Combined to Urban and the next-month request used Urban. In a separate conversation, “Suburban” and a dependent date request both produced no number. An explicit Rural correction reused the pending date and returned Gujarat Rural potato inflation, −4.10% YoY in September 2026. The [live transcript and failure analysis](evaluation.md) includes both conversations.

| Measure | Phase 6B | Phase 6B.1 exposed regression |
| --- | ---: | ---: |
| Supported correctness | 12/26 | 26/26 |
| Supported answer accuracy | 12/13 | 26/26 |
| Supported answer coverage | 13/26 | 26/26 |
| Wrong-scope or unreproducible numerical claims | 1 wrong scope, 0 unreproducible | 0 wrong scope, 0 unreproducible |
| Appropriate abstentions | 10/10 | 10/10 |
| Conversation continuity | 5/10 | 10/10 |
| Mean latency | 2.960 s | 2.269 s |
| Model calls | 36 | 36 |

All 53 offline tests passed. The installed Qwen ran the 15-turn development suite twice and the 36-case exposed regression once. The CLI chat and reset, six loopback UI routes, and cookie-scoped HTTP recovery and reset were exercised. The [raw regression capture](regression/traces.jsonl), [case-level scores](regression/scores.json), and [reproduction commands](reproduction.md) include the evaluation definitions, model configuration and cold/warm latency caveat. The prior evaluation inputs and records, 967 local data files, 7 protected historical artefacts, and private ledger and dependency identities passed [preservation checks](preservation.log).

The main limits for fresh evaluation are complex or missed constraints, comparison units and direction, and catalogue labels shared by multiple hierarchy levels. The installed model chose MoM for a development comparison without an explicit unit, which the system declined. One regression clarification asked for general scope when it could have named the missing month. The exposed set and those examples cannot establish generalization or quantify which failures a different model would avoid.

## Files and publication

- `src/axiom/factual_semantics.py` contains the constraint and catalogue contracts. `src/axiom/factual.py` contains reconciliation, session state and request/answer binding. Factual tests live in `tests/test_factual_phase6b.py` and `tests/test_factual_phase6b1.py`. The existing CLI, UI and source replay still provide the normal entry points.
- `6235666f6967d6992414041e252099700768e46d` implements the factual workflow. `a88c1e68c02ed9a395bafea9ee72f3fa5b34bf07` records the evaluation and evidence. Both were verified on `origin/main`. The documentation commit introducing this handover is identifiable with `git log -1 --format=%H -- artifacts/phase6b1/handover.md`.
- Authenticated GitHub access confirmed the repository started public. GitHub confirmed the authorized conversion to private, then a later check found it public again. The first milestone push was withheld. After the second correction, the unauthenticated API returned 404 and authenticated checks confirmed private before and after the milestone pushes. The cause of the transient reversion is unverified. See the [visibility record](github-visibility.log).
