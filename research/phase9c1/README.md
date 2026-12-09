# Axiom Phase 9C.1 architecture decision

**Recommendation.** Build a metadata-led semantic exploration loop over the existing economic catalogue. Deterministically project publisher structure and exact series bindings. Give a model responsibility for deciding where to look next, proposing interpretations, distinguishing plausible alternatives, and revising them when evidence changes. Use a second, bounded semantic adjudication role to challenge the proposals. Commit semantic knowledge through explicit human review and expose it through the existing graph. Phase 9C.2 begins after architecture approval.

## Handover

| Read | Contents |
| --- | --- |
| [System design](SYSTEM_DESIGN.md) | Agent roles, typed tools, graph and evidence contracts, identity migration, lifecycle, scaling and Phase 9D interface |
| [Evaluation and demonstration](EVALUATION.md) | Independent annotation, safety gates, comparisons, runtime model selection and December 14 demo |
| [Phase 9C.2 implementation blueprint](IMPLEMENTATION.md) | Build order, module ownership, migration, checkpoints, contracts to preserve and stop conditions |

## What exists today

The verified origin is `06-aakash-06/axiom`. The starting checkout was clean on `codex/phase9b-economic-data` at `0d92bb62ae6c51921a040999ec45e2310a9e9bbf`. Fetched `origin/main` at `4bc67d80d8bec44a3277a7811342759f06911589` contains that handover and implementation commit `66be5a9166ac77d5e007f9ef20c29a25f594208e` by ancestry. The two trees were identical. The design branch starts at the merged revision. The December 9 design check-in was located and relevant text inspected from its local PDF export. The original internship assignment was not located in the checkout or among the identified local candidates. The rubric, December 14 demo and December 15 pitch are taken from the supplied brief and cross-checked where possible against the repository handover.

| Realised capability | Reuse and extension |
| --- | --- |
| `EconomicCatalogue` pins captures, pages typed descriptors, resolves exact selectors, reads observations and reports native coverage and exact intersections. | Keep it authoritative. Add a narrow read projection for source terms and exact lookup by ID and capture. CPI paging currently groups observation rows and reads category metadata on each page. Avoid a full offset crawl. |
| `EconomicSeries.id` includes dataset, exact code and full path, population, unit, frequency, measure, base, native edition, calendar, aggregation and derived flag. `EconomicObservation.id` also binds capture, period, artifact digest and locator. | Use native IDs in the shared graph and pin evidence independently. Compare complete identity fields on bridge lookups. Legacy market-centre label matching cannot resolve a district. |
| `economic_store` retains observations by capture and shares one descriptor per series ID. `insert_capture` rejects changed descriptor metadata under the same ID. | Preserve rejected-ingest atomicity. Phase 9C.2 handles new series, compatible refreshes and corrections to semantic interpretations. Future support for same-ID publisher metadata changes needs capture-specific descriptor storage or verified metadata sidecars. |
| `Ontology` validates typed endpoints and legacy series requests. `Edge.id` hashes the endpoint/predicate triple. `review_mappings` stages a restricted set of legacy mappings and replays trusted decisions. | Extend the graph and its endpoint validation. Store scoped competing claims alongside graph projections. Reuse append-only review concepts and preserve the existing mapping review API. |
| `SemanticGraph` and `CatalogueGraph` use bounded directional traversal with legacy qualification and allowlisted evidence uses. `InvestigationTools` retrieves and verifies through legacy source adapters. | Add a native semantic graph query profile and an explicit legacy bridge. Existing investigator authority and factual execution stay on their existing routes. Catalogue-backed analytical obligations are a later integration. |
| `Registry` stages rule revisions and replays reviewer decisions. Discovery and verifier code check numeric rules independently and have prior counterexample experiments. | Reuse the governance pattern and separation of search from verification. Preserve the rule ledger and its approval semantics. |
| Both model-driven routes use the `ProposalProvider` protocol. The default loopback `Ollama` adapter currently sets 4,096 context tokens and 180 generation tokens. | Reuse the provider boundary with backward-compatible per-instance budgets for ontology calls. Keep factual and investigation defaults. |

The Phase 9B audit records 1,514,120 CPI source rows and 68,807 each of index and YoY series, 28,126 DES #85 observations across 662 series, 2,215 DES #86 observations across 72 series, 24,934 WPI available values across 1,137 official codes, 968 agricultural available values across 495 series, and 27,448 published PPAC city/fuel values. Counts have different grains and denominators. The recorded offline run passed 109 tests. The current design review made no data rebuild or inference calls.

Sources: [9B architecture](../../artifacts/phase9b/ARCHITECTURE.md), [9B acceptance](../../artifacts/phase9b/README.md), [data audit](../../artifacts/phase9b/data-audit.json), [reproduction](../../artifacts/phase9b/REPRODUCE.md), [8A master handover](../../artifacts/phase8a/MASTER_TECHNICAL_HANDOVER.md), [8A evaluation](../../artifacts/phase8a/EVALUATION_SUMMARY.md), [8A evidence index](../../artifacts/phase8a/EVIDENCE_INDEX.md), [9A feasibility](../phase9a/FINAL_ANALYSIS.md), [assignment audit](../../docs/phase5/03_assignment_requirement_audit.md).

## Three architecture alternatives

1. **Publisher-first schema induction.** Build separate source taxonomies, align their fields through typed source adapters, and run model-assisted bulk classification within each taxonomy. This reliably establishes published structure and makes a strong baseline. Publisher taxonomies encode statistical purposes that differ between CPI, WPI and market sources. Bulk classification leaves less room to look outside those taxonomies, request missing definitions, or compare a mapping against a counterexample.
2. **Entity-first retrieval and adjudication.** Build a source-term index, retrieve neighbours and ask the model to classify or abstain on each proposed pair. This handles unfamiliar vocabularies and scales well. Neighbour retrieval can miss nonlexical relationships and semantic dependencies, and fixed pair packets give limited agency to seek the specific evidence needed to resolve an ambiguity.
3. **Metadata-led exploration with evidence obligations.** Use the source projection and indexed candidates from the first two alternatives. A bounded explorer can change search channel, compare competing explanations or look beyond the seed cluster. A reviewer call receives evidence and obligations, with an independent human owning promotion. This adds orchestration and evaluation work. Its additional capability is testable against one-shot and fixed-retrieval variants.

Scores are design judgements on a 1–5 scale, where 5 is strongest and cost and effort favour cheaper approaches. Use equal weights within each row. The scorecard exposes the trade-offs, with selection driven by the assignment's emphasis on agentic construction and verification.

| Criterion | Publisher-first | Entity-first | Bounded exploration |
| --- | ---: | ---: | ---: |
| Model-owned discovery decisions | 2 | 3 | 5 |
| Semantic accuracy under ambiguity | 3 | 4 | 5 |
| Catalogue-scale operation | 5 | 5 | 4 |
| Economic usefulness across constructs | 2 | 3 | 5 |
| Unfamiliar data and vocabulary | 3 | 4 | 5 |
| Provenance and governance | 5 | 4 | 5 |
| Compute and inference cost | 5 | 4 | 3 |
| Compatibility with Axiom | 4 | 4 | 5 |
| Implementation effort | 5 | 4 | 3 |
| Evaluation feasibility | 5 | 4 | 4 |
| December 14 delivery feasibility | 5 | 4 | 3 |
| **Total out of 55** | **44** | **43** | **47** |

Use a single deterministic coordinator and two model roles sharing the provider. A local relational index and graph projections are sufficient for the first delivery. A vector index can earn inclusion through improved held-out candidate recall per unit of cost. An external graph database would need evidence of traversal or operational limits beyond the scoped projection.

## Intellectual contribution and risks

- **Counterexample-directed semantic refinement.** Treat a mapping as a claim with evidence obligations and alternatives. Look for an official scope or sibling that would change the result, then revise, narrow or abstain. This carries a proven engineering pattern from Axiom's rule work into a different task. Measure unsafe merge errors and supported coverage with and without directed counterexample retrieval.
- **Capture-aware semantic claims.** Keep the underlying source identities intact while recording versioned interpretations and their dependencies. A refresh queues only affected obligations and retains the historical interpretation and decisions. Measure refresh work, stale-claim detection and false invalidation with injected changes.
- **Separate semantic and statistical permissions.** Related products can justify an exploratory question while remaining incompatible as price levels. Use explicit qualification records and mechanism gaps to measure safe downstream routing. Causal wording requires a separate causal-evidence process.

The main risks are runtime model quality on ambiguous data, local latency, evidence gaps around market stage and publisher taxonomy, and scope expansion into investigation routes. The recommended December 14 slice is a live local CLI-to-graph workflow with a minimal browser view, coconut plus a held-out family, and one analysis candidate derived from the run. Estimate 3–4 focused engineer-days for the slice with independent annotation in parallel, with uncertainty of at least one day. Full cross-capture metadata ingestion, broad live acceptance, and general investigation execution may need further time. A safe partial graph and its rough edges should remain visible if a gate fails.

## Approval for Phase 9C.2

- Approve the shared graph and native identity bridge, the evidence-obligation workflow, and explicit human promotion of model-suggested identities. Recommend local review through a trusted deployment route.
- Approve the independent evaluator, proposed acceptance thresholds, and the separation of December 14 demo readiness from independent product acceptance.
- Approve the local-only model trial and the demo's bounded descriptive calculation as a read-only verification slice. Any hosted model or broader analysis has a separate approval decision.
- Confirm the working demo scope and reviewer access to pinned permitted source captures. Missing artifacts should produce an explicit gap.

The supplied criteria map to the architecture choice and reuse boundaries (ground-up, 20), model-led exploration and orchestration (agentic, 25), task-specific live comparison (model selection, 15), verifier and held-out evaluation (guardrails, 25), and the two-family graph demo and Phase 9D contract (platform, 15).
