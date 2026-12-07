# 06 Architecture and feasibility

| Component | Implemented in Phase 2 | Final assessment slice |
|---|---|---|
| Data access | Read-only SQLite adapter, provenance IDs and frozen fixtures. | Expose contextual lookup over the existing fact store. |
| Discovery | Small grammar, counterexamples, optional model proposals, blocked tests and replayable trace. | Show one failed hypothesis and one repaired scope. |
| Ontology | Versioned JSON proposals, method spans, approval gate and optional RDF projection. | Review versions explicitly before routing factual operations to them. |
| Query and investigation | Integration design. | Resolve measure, geography, sector, period, series, base and vintage for a bounded set of CPI questions. Ask for clarification when context changes the interpretation. |
| Numerical verification | Deterministic arithmetic, rounding, scope and comparison tests. | Replay every computed claim from operands and the rule version. Link publisher provenance and method evidence. |

The strongest near-term feature is an **applicability and mapping validator with counterexample replay**. Formula search remains a bounded demonstration with a controlled unfamiliar-case test. The random and exhaustive baselines solved all four primary tasks, so further selector or LLM complexity needs evidence of benefit under a realistic operating bottleneck.

An approved planning rule would route a typed statistical request from lookup to calculation and evidence attachment. Contribution uses a separate formula with lag-period weights and a common denominator. As-issued revision questions select publication editions. An association or a mechanism citation can inform an investigation, while a causal estimate requires an identified design. The oil transmission pathway remains secondary.

For December 14, deliver one local executable workflow with factual CPI retrieval, a weight-checked contribution, an as-issued comparison, explicit abstention and counterexample replay. Reuse Phase 1 safeguards and benchmark. Keep open-ended synthesis, automatic rule approval, frontend, vector infrastructure, full OWL inference and national freight or event-level causal estimation outside this delivery.
