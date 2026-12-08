# AXIOM Phase 6D executive handover

**Phase 6D is complete.** The operational semantic graph connects economic concepts and official CPI hierarchy to scoped CPI, WPI, PPAC and Kerala DES series. It returns the graph path, executable native requests, permitted evidence use, rejection reasons and unresolved evidence requirements. The same query service handled all five demonstrations. A Phase 6E caller can use it as the deterministic evidence-selection layer for this frozen dataset slice. [Architecture and design-review diagram](architecture.md) · [Ontology export](ontology.json) · [Phase 6E tool contracts](tools.md)

## Design review

- **Representation and discovery.** The graph contains 131 nodes and 491 edges, including 74 native series and 16 official CPI categories. Onion identifies a shared economic concept, while CPI onion, WPI onion, DES big onion and DES small onion retain separate statistical identities. Discovery follows typed relationships and checks each candidate against a specific evidence obligation. Each result explains whether the request supports a direct calculation, a contextual comparison within the native series, or neither.
- **Authority.** The accepted base contains official CPI structure, native measurement bindings and metadata. Potential crude-to-pump, pump-to-transport and onion supply pathways are proposed hypotheses with named evidence gaps. Reviewed statistical reconciliation keeps its existing rule-registry authority. The numerator-first decomposition is a separately identified diagnostic.
- **Evidence boundaries.** Kerala is the same entity in the CPI and DES catalogues while their populations, sampling, grade coverage and aggregation remain distinct. Chennai pump prices retain city scope. National WPI retains wholesale and national scope. Qualification uses exact obligation periods. Unknown publication metadata remains explicit, including when policy permits its use.
- **Conflicting records.** National onion CPI rose while WPI fell in the same monthly window. Kerala brinjal's published CPI annual rate rose while annual DES price growth fell. Kerala CPI and national WPI brinjal moved in the same direction over the monthly window. Each evidence edge binds its source observations, scope and period, and carries the actual directional finding.
- **Extension.** Digest-bound review records separate proposed, reviewed, accepted and rejected changes. The simulated exercise added the existing daily Chennai petrol series and rejected a petrol-to-diesel mapping. The base ontology and operational rule ledger were preserved. [Relationship policy](architecture.md#relationship-semantics) · [Observed evidence](observed-relationships.json) · [Mapping review](mapping-review.json)

## Validation and Phase 6E readiness

**77/77 offline tests passed.** Five typed queries covered Tamil Nadu transport, Kerala onion, Kerala brinjal, All India onion and the additional Tamil Nadu Urban onion scope. Results include 76 successful operand replays, 60 matches against the independent Phase 6C extraction, 28 comparison replays, five verified comparator decompositions and five scoped observed relationships. The six JSON exports reproduced byte for byte. Preservation checks passed for the frozen databases, evidence and ledgers, Phase 6A captures and sidecars, and the Phase 6C source hashes. [Detailed evaluation and reproduction commands](evaluation.md) · [Preservation log](preservation.log)

The Phase 6E entry point is `SemanticGraph.query(GraphQuery(...))`. Use `resolve` to bind the target, qualification findings and `permitted_use` to select evidence, the attached `Request` records to retrieve and verify native observations, and the rule paths and operand roles to call the applicable calculation. The contracts document typed calls for source replay, exact comparisons, published and derived rate changes, and the diagnostic decomposition. The graph currently covers curated scopes on a frozen snapshot, reports one shortest path per candidate, and requires deployment-owned review for ontology changes. It has no new data refresh, natural-language acceptance, causal estimate or iterative agent. The latest independent factual confirmation remains **13/17 supported correctness**, as recorded by Phase 6C. [Exact tool contracts](tools.md) · [Phase 6C factual status](../phase6c/README.md)

## Files and Git publication

| Milestone | Commit | Changed files |
| --- | --- | --- |
| Qualification | `281be4b627d322433ec54e9507c2890c14eb88ca` | `src/axiom/dataset_qualification.py` |
| Ontology and mapping review | `7f0dedc18ae8d43e1e7c1f270829a3437255ffe8` | `src/axiom/semantic_ontology.py`, `src/axiom/semantic_review.py` |
| Traversal, evidence and contract tests | `cf0cf52fa20e05e795233df1b3c6254624e8d22d` | `src/axiom/graph.py`, `src/axiom/semantic_evidence.py`, `tests/test_semantic_phase6d.py` |
| Evaluation and design-review package | `65d0e9205d002b99c28d75c4abe3772008f43bc1` | `artifacts/phase6d/` |
| Executive handover | `git log -1 --format=%H -- artifacts/phase6d/README.md` | This file |

The observed local and remote starting revision was `b298f27`, one documentation commit beyond the expected `82c1e5f`. The public authorization and Phase 6B.2 formatting fix were already committed and published there. Phase 6D kept both intact.

GitHub's public `main` was verified at `65d0e9205d002b99c28d75c4abe3772008f43bc1` after the normal fast-forward push of the four implementation and evaluation commits. The publication review covered every changed path and blob version in that outgoing range and separately reviewed the preceding Phase 6B.2 confirmation and Phase 6C range already on GitHub. The historical instructions’ confidentiality wording is a policy and the older reproduction instructions name the local checkout. Phase 6D adds no raw captures, restricted documents, local credentials, model weights or private ledger files. Exact replay uses the original locally preserved bundle. [Public Phase 6D milestone](https://github.com/06-aakash-06/axiom/commit/65d0e9205d002b99c28d75c4abe3772008f43bc1) · [Data policy](../../docs/repository-data.md)
