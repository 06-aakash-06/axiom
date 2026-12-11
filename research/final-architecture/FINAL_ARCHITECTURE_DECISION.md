# Final architecture decision

**Build a hybrid semantic compiler on the existing graph.** The Explorer owns which economic comparison is worth investigating, which evidence would discriminate between interpretations, and what relationship or abstention the evidence warrants. A bounded tool loop obtains that evidence. Python assembles the graph claim and its relation-specific obligations. A human decides publication. A separate reader chooses how to use the newly published path for a fresh question.

## Ranked choices

Ratings are engineering judgments for this deadline. H/M/L indicate expected strength or, for effort and risk, expected cost.

| Rank | Approach | Assignment fit | Usefulness | Feasibility | Reliability / verification | Agency | Effort | Risk | Demo |
|---|---|---|---|---|---|---|---|---|---|
| 1 | **B** Hybrid compiler | H | H | H | H | H | M | M | H |
| 2 | **C** Tool-driven investigation | H | H | M | H if bounded | H | M | M | H |
| 3 | **D** Layered graph | H | H | H as a read policy | H | M | L–M | L | H |
| 4 | **A** Refine current multi-agent sequence | H | M | H | M | M | M | M–H | M |
| 5 | **E** Role-specific models | M | M | M | L before matched evidence | M | M | H | M |

Use C as the interaction pattern inside B and D as the authority policy. Reuse A's tools, stores, validators and versioning. Abandon the large proposal as a model-facing interface, relation-agnostic obligation guessing, and a qualification gate that requires one model to demonstrate every role. Also defer open-world concept generation and generic `related_to` as an escape hatch. Split responsibilities by role now. Pin a provider per tested role after evidence, with zero-call operation as the configured fallback. Existing split Qwen scores do not qualify a mixed stack.

## Data and authority boundaries

| Surface | Authoring and permitted use |
|---|---|
| Publisher-native identity | Projection owns source term, parent, descriptor, unit, geography level/value, measure, grain, capture and digest. Preserve unknowns. Use exact native bindings for calculation. |
| Candidate terms and claims | Run-scoped Explorer decisions, source excerpts, blocker reasons, counterexamples and optional concept drafts. Visible for review and exploration. Excluded from current authoritative retrieval. |
| Reviewed semantic assertions | Human-reviewed, scoped navigation or exclusion across native terms. Each records typed relation, publisher evidence, alternatives, limitations, authoring run and effective graph version. Even a published edge grants no permission to combine series or infer causal effects. |
| Exploratory statistical knowledge | Replayed plans, exact inputs, profile/window, signed effect, stability and gaps. Link to an investigation and its endpoints. It may prioritize next metadata retrieval or a falsification check. It cannot satisfy semantic or causal evidence obligations. |

The first release should allow two reviewable decisions. `distinct_from` requires an applicable material contrast that changes an analyst's choice. `related_to` requires a positive domain basis supported by applicable publisher evidence plus an explicit non-equivalence check. Use publisher hierarchy for a check when it applies. Leave generic hierarchy invention, equivalence, variants and causal/influence publication outside the new loop. An association among CPI, retail prices, market quotes or crop production can motivate checking grade, geography, and timing. It cannot bridge annual crop-year production to monthly price movement. The verified CPI decomposition explains measured movement through arithmetic and named operands. The graph can surface contextual hypotheses and identify missing causal evidence.

Carry `run, projection, graph version, visible handles, evidence slots and applicability reasons` in a versioned run contract. Evidence-slot status should distinguish available/applicable, missing and conflicting. The compiler constructs a draft only when required slots are applicable. Store the original model decision, gap and rationale with evidence IDs and source locators. Accept human review against the claim/evidence digest and expected current graph version, with approval, rejection and unresolved outcomes. Use existing immutable snapshot and dependency records. Show pre/post graph reads, plus an old snapshot read after an isolated invalidation if the dependency gate passes. A source revision can trigger a new investigation while historical replay remains tied to its original inputs.

## Research that changes the design

- **ReAct.** Use one discriminating evidence action and one revision in the existing tool runner. That tests whether new evidence changes an analyst decision within a fixed request budget. An open-ended planner or chain-of-thought transcript would add calls without helping this proof. [Yao et al., ICLR](https://arxiv.org/abs/2210.03629)
- **W3C SKOS, SHACL and PROV.** Preserve publisher concept schemes and avoid transitive equivalence. Adopt relation-local evidence constraints and explicit derivation/review/version provenance using existing Python and SQLite. Shape conformance establishes structural validity. Human review is still required for meaning. An RDF store, SHACL runtime or OWL reasoner would add installation and migration work. [SKOS](https://www.w3.org/TR/skos-reference/) · [SHACL](https://www.w3.org/TR/shacl/) · [PROV-O](https://www.w3.org/TR/prov-o/)
- **Cited retrieval evaluation.** Separate citation binding from support and completeness. Rank intact graph paths under budget, require evidence per selected path, and score what the path actually justifies. A corpus-wide GraphRAG indexing job adds little to versioned neighborhood traversal. [Gao et al., ALCE](https://arxiv.org/abs/2305.14627)
- **Structured outputs.** Start the new hosted condition with a small closed JSON object and independent local action validation. Use the observed working JSON Object Mode path only after authorization and a preflight clear of inference. JSON syntax alone provides no semantic assurance. Check request reservations and owner-confirmed Free/ZDR before any inference. Leave provider tool calls off and keep retrieval in Axiom. [Groq structured outputs](https://console.groq.com/docs/structured-outputs) · [Rate limits](https://console.groq.com/docs/rate-limits) · [Data controls](https://console.groq.com/docs/your-data)

**Fallback.** Ship bounded model-free discovery, verified CPI retrieval and decomposition, a source-backed graph and an inspectable candidate/review workspace. Show a labelled engineering fixture for graph handoff, or a real independently reviewed human-authored relation if available. Attribute authorship and demo mode visibly. Include the reason live semantic acceptance failed. [Overnight gates](OVERNIGHT_EXECUTION_BLUEPRINT.md)
