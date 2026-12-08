# AXIOM — December 9 technical design review

- **Format:** 15-minute technical review
- **Purpose:** explain and examine the current design and evidence. This is not the December 15 pitch deck.
- **Code revision under review:** 5c7cc34a765791a9fc32ba50456edab5b147db9b.

## Proposed time allocation

| Time | Topic |
|---:|---|
| 0:00–1:30 | Problem, users and bounded objective |
| 1:30–4:30 | Current architecture: source, semantic, factual and investigation paths |
| 4:30–7:30 | Demonstration: confirmed Delhi housing comparator; saved Tamil Nadu and Kerala trace excerpts if time permits |
| 7:30–10:00 | Evidence and model-selection results |
| 10:00–12:00 | Failures, verification limits and design trade-offs |
| 12:00–15:00 | Reviewer decisions and next acceptance gate |

## Project objective

Axiom tests how an AI-first intelligence platform can use official statistical data without trusting a language model to choose a value, silently change the requested scope, or invent a calculation. Its primary job is to bind statistical claims to a native series, source, period, operation, units and replayable evidence.

Current operational language support is a bounded CPI factual route plus a separately scoped investigation route. Four official datasets can provide typed evidence to investigations. Axiom is not yet a general economic intelligence platform.

## Current architecture

1. Frozen source adapters preserve publisher identity, native units, scope, period, edition, source hash and row/page locators.
2. The factual path asks local Qwen for a structured proposal, resolves it against the original question and catalogue, retrieves CPI deterministically, verifies the evidence and calculation, and renders a checked answer.
3. The investigation path validates and previews a typed target, requires confirmation, and gives the model a menu of qualified typed actions. Deterministic orchestration handles retrieval, dependencies, concurrency, calculations, source replay, result handles and objective completeness.
4. The semantic graph organizes category structure, native measurements, curated mappings, candidate scope and evidence obligations. It does not contain the observations or grant causal authority.
5. Rule discovery and counterexample-guided applicability studies inform the governance design. Human approval remains required; discovery is not autonomous production learning.

See the [system architecture diagram](diagrams/01-system-architecture.svg) and the [master handover](MASTER_TECHNICAL_HANDOVER.md).

## Primary and supporting layers

The primary layer is frozen statistical evidence and deterministic verification. The semantic graph and bounded investigator help identify and qualify related observations. The local model proposes intent and selects among offered actions. The rule registry, experimental discovery code, evaluation harnesses and historical traces support governance and research.

This structure fits the current scope because official statistics need exact series identity, publication status, units and period alignment. A model can help choose a next evidence action, while a deterministic layer enforces which evidence may be used.

## Strongest implemented differentiators

- Typed native observations across CPI, WPI, PPAC and Kerala DES with source hashes and completeness metadata.
- A factual verifier that checks the original question scope, accepted plan, source bindings, operands, units and rendered calculation.
- An investigation graph that separates direct, contextual, rejected and hypothesized evidence.
- Run-scoped verified result handles and deterministic objective-completeness checks.
- Local-only Qwen inference and an append-only human-reviewed rule ledger.

These are implemented engineering controls, not proof of universal semantic correctness.

## Selected demonstration sequence

1. Ask the reviewer to inspect and confirm the exact Delhi Urban housing scope in the local investigation view.
2. Show the saved native result: published YoY movement −0.01 pp, with the separate mechanical decomposition +0.0594 pp and −0.0703 pp.
3. If time allows, show saved trace excerpts for Tamil Nadu transport (numerically verified, mechanism unresolved) and Kerala brinjal (descriptive CPI/DES divergence).
4. Show the unsupported Coastal request failure and corrected no-claim replay to explain why scope preservation matters.

The live confirmation commands and saved-trace fallbacks are in [DEMO_RUNBOOK.md](DEMO_RUNBOOK.md). Do not stage an unreviewed target, press Confirm and run only after reading back the exact scope.

## Most important evidence

- Phase 7A preserved 98/98 offline tests.
- Matched 48-turn baselines: Qwen 20/39 and Llama 14/39 supported correctness.
- Corrected saved-proposal replay: Qwen 39/39 and Llama 31/39; these are replay results, not new model accuracy.
- Corrected Qwen live regression: 17/17 on a targeted matched subset.
- Fresh targeted scope confirmation: 3/4, with one unavailable Rice PDS observation.
- Full independent factual acceptance remains outstanding; the fresh Llama test failed at 14/39 against a 34/39 threshold.

The [evaluation summary](EVALUATION_SUMMARY.md) keeps these denominators and run types separate.

## Failures and lessons

- A model-proposed Andhra Pradesh Coastal CPI request was reduced to Andhra Pradesh Combined and returned 120.24, a number valid only for the substituted scope. A verifier can replay the wrong request correctly; therefore original-intent verification matters.
- The correction catches the tested geography/population modifiers before retrieval, but shares catalogue and lexical assumptions with reconciliation. It does not establish general semantic independence.
- Llama’s fresh acceptance score was 14/39 and included a wrong-scope answer. Qwen remains the incumbent, but full fresh Qwen acceptance has not passed.
- Kerala price and national WPI comparisons preserve useful differences but do not identify causal mechanisms.
- A 3/4 scope confirmation showed correct catalogue resolution can still lead to missing data.

## Current design trade-offs

- A compact local model avoids hosted inference and billing but has limited coverage and occasional malformed outputs.
- Typed tools and narrow scope reduce arbitrary behavior but constrain natural-language flexibility.
- SQLite and an in-memory graph are simple to reproduce locally but are not a multi-user production backend.
- Fraction arithmetic and replay improve calculation auditability but do not make semantic interpretation independent.
- Bounded concurrent retrieval can overlap independent evidence reads; the project has not measured a matched serial speedup.

## Final submission exit criteria

1. Reviewers agree on the full independent factual acceptance set, scoring denominator, coverage target and zero-unsafe-answer gate.
2. The input set, ground truth, model digest and runtime settings are frozen before the acceptance run.
3. The full accepted protocol passes, or failures are preserved and the project’s claim is narrowed.
4. Final sources, local data access, commands, offline suite and preservation checks are reproducible from the exact source revision.
5. The final December 15 presentation, report and video use only claims supported by that evidence.

## Questions for reviewer decisions

1. What minimum coverage should a system meet before an otherwise-correct factual answer path is acceptable?
2. Should uncertain free-text scope always require a structured confirmation, even when the lexical resolver finds one plausible catalogue match?
3. Which supported CPI intents belong in the independent acceptance set: single facts, comparisons, conversations, provisional/final editions, missing data and unsupported domains?
4. Which evidence obligations make a transport or commodity mechanism investigation “complete” rather than merely descriptive?
5. What publication-status metadata is required before a contextual comparison can be called comparable?
6. Which source-parsing checks should be implemented independently from the runtime adapter?
7. Should model selection optimize supported correctness, coverage, abstention quality, response time or a preregistered combination?

## Study order

Before the review, read the [master handover](MASTER_TECHNICAL_HANDOVER.md) sections F–J, then the [five walkthroughs](WALKTHROUGHS.md), [evaluation summary](EVALUATION_SUMMARY.md), and [technical Q&A](TECHNICAL_QA.md). For the live session, keep the [demo runbook](DEMO_RUNBOOK.md) open and the saved traces available.
