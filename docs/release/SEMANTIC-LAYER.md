# Semantic layer, ontology and knowledge graph

## Why semantics sit between native datasets

Suppose two tables both contain “Petrol.” One may be a wholesale monthly index; another may be a daily retail city price. A semantic layer records what each native term means and which relationships, if any, a reviewer considers useful. The model can propose or use a relationship, but the proposal does not become authoritative merely because its label sounds plausible.

## Ontology and graph

An **ontology** defines the available kinds of things and relation meanings. Axiom's ontology includes native statistical series and categories, measurement concepts, typed relation kinds and relation-specific scope. A **knowledge graph** contains particular nodes and edges that follow those definitions.

For Axiom, nodes retain native identities and attributes such as dataset, category code, geography, unit and measurement. Edges carry a relation, scope, rationale, provenance, preconditions, limits and evidence requirements. Scope can bound geography, population, commodity and time. Structural edges such as `component_of` encode official hierarchy; they do not establish that observed child values can numerically reconstruct a parent.

The actual definitions are in `src/axiom/semantic_ontology.py` (`Node`, `EdgeScope`, `Edge`, `Ontology`). Evidence and claim structures are in `src/axiom/semantic_contracts.py` (`EvidenceRef`, `Obligation`, `Claim`, `NativeBinding`, `ProjectionReceipt`). Graph composition and traversal live in `src/axiom/semantic_graph.py`.

## Human governance and graph versions

The system validates a proposed claim against its evidence frame, exact endpoints and typed requirements. A separate human review controls whether the claim enters the active projection. `review_claim()` in `src/axiom/semantic_governance.py` requires the expected graph version. This guards against accepting a decision against a stale graph snapshot. Accepted versions and content identities allow later readers to identify which knowledge was used.

The historically approved CPI Petrol to PPAC Petrol edge means that PPAC is a publisher to consult for fuel price sourcing. In the saved investigation, the model selected the optional reviewed path and the typed Reader used it to obtain a contextual Chennai observation. This does not prove the observation or table row entered the CPI calculation. The exact observation-level lineage remains unknown.

## What the checks establish

Typed evidence obligations can check whether required evidence classes and exact native bindings exist. Graph governance can protect review state and graph version. Those checks improve traceability and stop missing or mismatched evidence. They do not prove that a free-text explanation follows from a citation, and they do not discover a causal law.

The separate semantic construction experiment passed zero of three gate-scored model verdicts. Its negative results remain in [the phase history](../history/PHASE-COMPENDIUM.md) and [the original result record](../../artifacts/semantic-completion/RESULTS.md). Autonomous semantic construction remains unreliable.

## Exercise

Inspect `src/axiom/semantic_ontology.py` and locate `EdgeScope`. Identify which native scope fields belong on a relationship. Then inspect `artifacts/complete-agentic-slice/live-receipt.json` and find the saved graph version before and after the investigation.

Expected: the graph version is unchanged because the workflow only read an existing approved path. It created no claim, review decision or publication. Self-check: Why does a graph edge between CPI Petrol and PPAC Petrol fail to establish exact observation lineage?
