# Models, tools and investigation orchestration

## The model's job

In Axiom, a model helps interpret a question or choose among available investigation actions. The product constrains those choices with typed schemas and named candidate handles. It does not ask the model to invent a database query or calculate a trusted result in prose.

`src/axiom/semantic_agent.py` defines strict request and response schemas and validates proposed actions. The factual path in `src/axiom/factual.py` separates the proposed intent from deterministic scope reconciliation, planning, retrieval, verification and rendering. A model may propose a value or relationship; the tool and verifier decide what the source supports.

## Tools and receipts

`src/axiom/investigation_tools.py` exposes typed source and operand operations. The tool returns source-bound results with exact scope. The controller checks whether a result discharges an obligation before it can support completion. In the economic investigation, graph reading, official-document verification, correlation replay and Transport decomposition were performed through existing tools.

`scripts/complete_agentic_slice.py` records the controller's assessment. `assess()` checks verified evidence against the plan; `execute_follow_up()` runs an admissible action and rechecks; `gate()` enforces the completion boundary. The model can ask to finish, but the controller may reject that request when required accounting remains outstanding.

## Follow-up memory

`src/axiom/investigation_memory.py` persists verified findings separately from user statements. `resolve_follow_up()` supports deterministic references such as “previous month” when the active scope makes them unambiguous. A conflicting geography triggers clarification. Memory carries source-backed results forward; it does not let a later answer inherit unsupported assumptions.

## Concurrent task execution

`src/axiom/investigation_orchestration.py` executes independent, typed, read-only tasks concurrently and preserves task-level receipts. In the saved production run, serial and concurrent outputs matched, independent reads overlapped, and an unavailable 2027 task remained failed while valid results were retained. This is deterministic task concurrency. It is not a swarm of parallel reasoning models and no speedup claim was measured.

## Model selection and comparative evidence

The final fresh investigation used a pinned local Ministral 3 8B Instruct 2512 model through Ollama. The choice supported a local, zero-cost, bounded call budget and saved request/response receipts. It was not selected because a benchmark established superiority.

The earlier matched graph-utility study found a one-case improvement in publisher attribution: the graph-available model selected the reviewed publisher route, while the public-evidence model failed that attribution. Both retrieved the same Chennai quote, both misread the sign change and both stopped before Transport accounting. The later complete slice is a separate targeted repeated case with no matched comparator. Do not merge these into a new comparative claim.

## Exercise

Run the recorded controller regression. Find the two arms that requested `finish`, and list the obligation the controller kept open. Then inspect the saved live trace and identify which action the model chose after receiving the verified sensitivity result.

Expected: the earlier recorded finish requests were rejected while Transport accounting remained open. In the later run, the model selected the accounting follow-up. Self-check: Which parts were model-owned, tool-owned, controller-owned and human-owned?
