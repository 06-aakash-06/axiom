# 05 Ontology evolution

The [ontology overlay](../../artifacts/phase2/ontology_overlay.json) appends two official rule proposals and keeps the prior broad rule. Proposals record ID, version, expression, required inputs, statistical dimensions, exclusions, dataset hash, discovery and validation metrics, evidence and pending review. The [discovered rule set](../../artifacts/phase2/discovered_rules.json) also contains the synthetic controls in a namespace ineligible for operational promotion.

1. **Retrieve v1.** A simulated, approved-looking version assumes 0.01 printed precision across all 2024-labelled CPI history. This is a demonstration version outside the operational namespace.
2. **Detect contradiction.** Back and Current share the displayed 2024 base. Back produced 213 violations in 288 discovery observations and 74 in 108 independent Back observations when checked under the v1 precision assumption.
3. **Analyse alternatives.** A base-year guard cannot separate the series. Violations cross sectors. Using the Back series' observed 0.1 index precision clears both Back subsets' envelope failures. The proposal preserves the existing 0.01 precision contract for Current. A separate legacy contract can be reviewed independently.
4. **Propose v2.** Require Current, compatible dimensions and publication basis, a published target and an available 12-month comparator. The version passes 918 Current cases and returns inapplicable for all 108 Back holdout cases. The aggregation proposal also requires a closed immediate-child partition.
5. **Request review.** The overlay records the supersession as conditional on approval. It retains the demonstration version and exposes zero trusted operational versions. A future authenticated review should append a separate decision event.

Empirical support, methodological confirmation and approval are distinct statuses. Contradicted, insufficient and superseded versions retain history. The Phase 1 ontology remains intact.

The optional [RDFLib check](../../artifacts/phase2/rdf_projection_check.json) round-trips 15 triples and finds the pending lineage relation via SPARQL. RDF serves evidence and lineage lookup. The typed interpreter and read-only SQLite store support replay of the quantities. [RDFLib documentation](https://rdflib.readthedocs.io/en/stable/)
