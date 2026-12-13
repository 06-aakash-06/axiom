# Platform architecture and implementation

## Mental model

Think of Axiom as a research desk with four responsibilities: preserve source records, resolve the question into exact statistical scope, verify the calculation or relationship, and present enough evidence for a reviewer to judge the result. The model can help choose a question interpretation or next investigation action. It does not own the source record, arithmetic, graph publication or completion decision.

## Data path

```text
Official captures and source pins
          ↓
Parsers, catalogue and SQLite stores
          ↓
Typed request → exact series/period binding → source operands
          ↓
Independent verification and evidence receipt
          ↓
Research UI, CLI explanation or saved investigation
```

`src/axiom/data.py` defines CPI request interpretation, catalogue access, period movement, input selection and provenance references. `src/axiom/economic_store.py` ingests public document captures and exposes verified read access. `src/axiom/factual.py` contains `Intent`, `Request`, `Plan` resolution, semantic reconciliation, operand planning, binding verification, deterministic rendering and answer validation. `src/axiom/verifier.py` reselects records and replays supported calculations against the registered source rather than trusting the model's answer.

Release identity and source provenance are distinct: a captured row has a source location and content identity; a released statistic may also have an issue or retrieval vintage. The release record stays attached to its observation. Repository data exclusions are listed in [repository-data.md](../repository-data.md).

## Semantic path

`src/axiom/semantic_ontology.py` defines node kinds, relation types, edge scope and an `Ontology`. `src/axiom/semantic_contracts.py` defines source terms, evidence references, obligations, claims, native bindings and projection receipts. `src/axiom/semantic_graph.py` composes native catalogue structure with semantic edges and exposes graph queries and traversal. `src/axiom/semantic_governance.py` validates claims and review transitions against a graph version. These types form a knowledge layer over the underlying measurements; they do not change the stored source facts.

## Investigation and product path

`src/axiom/economic_mechanisms.py` checks typed mechanism paths and creates evidence for associations, abnormal-movement diagnostics and causal-refusal controls. `src/axiom/investigation_memory.py` stores verified findings and resolves supported follow-ups while asking for clarification when the scope changes. `src/axiom/investigation_orchestration.py` runs typed read-only independent tasks, attaches receipts, preserves failures and reports overlap. The workers are deterministic tasks, not parallel reasoning language models.

`src/axiom/local_ui.py` serves the local interface and its existing routes, including factual lookup, investigation, discovery, graph and knowledge review. The workstation styles reuse these Python server-rendered contracts; the UI redesign did not introduce a frontend framework.

## Responsibility boundaries

| Work | Owner |
| --- | --- |
| Suggest an intent or choose an available investigation action | Local model, under a typed schema |
| Select official rows, compute statistics and replay numeric identities | Deterministic code and source adapters |
| Admit evidence, reject missing obligations and refuse unsupported inference | Controller and verifiers |
| Approve, reject or leave a semantic claim unresolved | Human reviewer |
| Render an explanation from admitted evidence | Product code, using model-selected emphasis where permitted |

See [models and tools](AGENTS-AND-TOOLS.md) for the exact agent/tool contracts and [the walkthrough](WALKTHROUGH.md) for a recorded end-to-end trace.
