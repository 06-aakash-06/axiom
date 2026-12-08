# Canonical Axiom diagrams

The six Graphviz DOT files in this folder describe the frozen application revision 5c7cc34. Solid lines and nodes represent implemented paths. Dashed nodes and lines represent research-only or proposed work. Muted green edges in the semantic diagram identify curated contextual mappings; they do not authorize native-series substitution.

The SVG files are rendered from the corresponding DOT sources with Graphviz. Re-render from the repository root after changing a source:

    dot -Tsvg artifacts/phase8a/diagrams/01-system-architecture.dot -o artifacts/phase8a/diagrams/01-system-architecture.svg

| Diagram | Source | Render | What it shows |
|---|---|---|---|
| System architecture | [DOT](01-system-architecture.dot) | [SVG](01-system-architecture.svg) | The factual and investigation paths, shared frozen data, local proposals, human rule governance and research boundary |
| Factual request execution | [DOT](02-factual-request.dot) | [SVG](02-factual-request.svg) | Proposal, reconciliation, early rejection, source replay and answer verification |
| Agentic investigation execution | [DOT](03-agentic-investigation.dot) | [SVG](03-agentic-investigation.svg) | Confirmed scope, offered actions, model selection, deterministic scheduling and objective assessment |
| Semantic graph and evidence qualification | [DOT](04-semantic-graph.dot) | [SVG](04-semantic-graph.svg) | Native concepts, typed relationships, candidate qualification and source-backed findings |
| Rule discovery and governance | [DOT](05-rule-governance.dot) | [SVG](05-rule-governance.svg) | Bounded formula search, counterexamples, human review and versioned runtime use |
| Verification boundaries | [DOT](06-verification-boundaries.dot) | [SVG](06-verification-boundaries.svg) | Checks from user intent through displayed claim and investigation completeness |

SVGs are provided for all six source files. The diagram sources use relative labels and do not include dataset values or private review records.
