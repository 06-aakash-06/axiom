# Phase 9C.4 — Implementation Handoff

## Implemented contracts

### Pairwise semantic path

`src/axiom/semantic_agent.py` adds an opt-in `strategy="pairwise"`; the existing `standard` path remains the default. The pairwise path:

1. Searches the pinned projection and shows the model a bounded official-term page.
2. Lets the Explorer select two distinct `T#` handles from visible cards or finish. The schema does not accept hierarchy-only handles.
3. Calls `compare_terms`, which loads exact metadata and immutable evidence for each model-selected term.
4. Presents a compact comparison action: propose a typed relation, abstain, or request one targeted counterexample. Proposed subject and object must be the two selected terms; evidence citations must come from the selected-pair packet; obligation names must fit the chosen relation.
5. If requested, retrieves the counterexample and makes one reconsideration call. The second schema excludes further counterexample requests. The model must then propose or abstain.
6. Compiles the model decision through the existing compact claim/tool path. The coordinator supplies claim IDs and all relation-specific obligations, while the model supplies the endpoints/orientation, relationship, interpretation, evidence citations, distinctions, alternatives, and missing-evidence judgments.
7. Reserves two calls for adjudication and a possible adjudicator counterexample/reconsideration. Adjudication never grants human publication authority.

The first pairwise prompt/schema and both adaptive comparison templates are frozen before inference. `scripts/phase9c4/run_trial.py` verifies the projection, installed model digest, source-code hashes, packet, and prompt/schema before it will make calls. It refuses to overwrite existing traces and tallies prior calls against the phase limit.

### Evidence and governance boundaries

The model may only cite returned `E#` handles. The compiler turns model obligation support into unverified model assertions; it does not infer that a cited digest proves semantic sufficiency. Required obligations omitted by the model remain missing. A rejected claim remains rejected and is excluded from candidate export. A draft or unresolved proposal can be explored without being authoritative; trusted publication remains a separate human governance operation.

The phase produced one rejected draft claim and one explicit abstention. It produced no accepted, reviewed, or published claim and no live relationship candidate. Fixture tests that exercise candidate export remain fixture evidence only.

## Native identity and graph integration

- `src/axiom/semantic_tools.py` adds `compare_terms` and generic geographic-level counterexample ranking. It preserves projection term identity, publisher namespace, metadata, and evidence references.
- `src/axiom/semantic_graph.py` retains the shared `NativeSemanticGraph` and `RelationshipCandidate` contracts. It now decodes stored alternative arrays before constructing graph-edge limitations; otherwise strings containing spaces could invalidate graph reconstruction.
- `src/axiom/semantic_cli.py` exposes `--strategy {standard,pairwise}`. Existing exact binding, claim, graph, review, and candidate commands remain available.
- `scripts/phase9c4/freeze_pairwise_trial.py` freezes model identity, runtime metadata, source packet, schemas, prompts, provider options, and code hashes without inference.

For the rejected Qwen3 pair, both terms resolved through the exact pinned Kerala agriculture capture `4910c92dc35b6bab724eb381b50c43e35e986135130652187231d676ab567d26`. State-level T0 has three annual Kerala bindings (area, production, yield). District T1 exposes a paged binding set: 12 returned at offset 0 and `next_offset=12`; the first page contains district-specific annual series. The WPI Coconut Oil term selected by Qwen2.5 binds to monthly index series `9c242725a676eb7517391d70b6386e91a44fe7a0c7c8602df8fdbd2de605804c`, capture `507e6297cefc5091d6e2aeee13a92574f58a44bb879498fd25953d6c5740e2f7`. These checks demonstrate exact native identity and capture handling. They are not relationship candidates, and the rejected claim was not used as analytical authority.

## Phase 9D candidate interface

The downstream programmatic contract is `RelationshipCandidate` in `src/axiom/semantic_graph.py`:

```text
id, claim_id, run_id, projection_id, relation,
left: NativeBinding, right: NativeBinding,
qualification, alternatives, evidence_gaps, status
```

Each `NativeBinding` retains `dataset`, exact `series_id`, exact `capture_id`, selector, and descriptor digest. `NativeSemanticGraph.candidates(run_id=..., statuses=..., max_bindings=...)` binds claim endpoints to native histories and returns qualification separately from semantic identity. The qualification profile and alternatives/evidence gaps remain attached to the originating claim/run/projection. The implementation does not merge series on lexical similarity and does not require an authoritative equivalence claim before a qualified exploratory candidate can exist.

The live candidate export returned zero because the only claim was rejected and the other model abstained. The existing scripted candidate fixture verifies the typed export shape, exact capture bindings, separate qualification dimensions, and source evidence gaps; it is not evidence of a live-generated candidate. No descriptive association profile was executed in this phase.

Example query for downstream callers:

```python
from src.axiom.semantic_graph import NativeSemanticGraph
from src.axiom.semantic_store import STORE

graph = NativeSemanticGraph(projection_id, path=STORE)
claims = graph.claims(run_id=run_id)
claim = graph.claim(claim_id)
evidence = graph.evidence(claim_id)
bindings, next_offset = graph.bindings(term_id, limit=12, offset=0)
candidates = graph.candidates(
    run_id=run_id,
    statuses=("draft", "unresolved", "adjudicated", "published", "reviewed"),
    max_bindings=6,
)
```

## Readiness and next experiment

**Phase 9D readiness gate: NOT MET.** Live selected exploration and counterexample retrieval work; one proposal was compiled and adjudicated, and another model abstained for a source-grounded reason. No proposal survived review and no live candidate was generated. No unrelated economic family was tested because the coconut flagship gate failed. No independent human acceptance or annotation occurred.

The smallest justified escalation is a separately approved, single-hosted-model semantic quality experiment on the two frozen pair packets from Qwen3 and Qwen2.5. Use the same typed pairwise schemas, make one Explorer assessment per pair, and call the Adjudicator only for a proposal (four calls maximum, no retries). Compare decisions against these exact local traces. Do not transmit source packets or incur hosted charges until explicitly approved; do not change Axiom's runtime defaults based on this experiment alone.

## Reproduction commands

```sh
# Targeted contracts (four final pairwise tests)
PYTHONPATH=tests .venv-phase9c2/bin/python -m unittest \
  test_semantic_induction.SemanticInductionTests.test_pairwise_contract_scopes_endpoints_and_evidence_to_selected_pair \
  test_semantic_induction.SemanticInductionTests.test_compare_terms_retrieves_exact_selected_metadata \
  test_semantic_induction.SemanticInductionTests.test_geography_counterexample_retrieves_different_native_levels \
  test_semantic_induction.SemanticInductionTests.test_pairwise_orchestration_compiles_claim_and_runs_adjudicator -v

# Full offline regression (executed once; saved output is in this directory)
.venv-phase9c2/bin/python -m unittest discover -s tests -v

# Review the CLI strategy surface
.venv-phase9c2/bin/python -m src.axiom.semantic_cli run --help

# Example bounded local run; choose an installed model and a fresh run
.venv-phase9c2/bin/python -m src.axiom.semantic_cli run \
  --strategy pairwise --mode targeted --query 'coconut' \
  --explorer-model 'qwen3:8b-q4_K_M' --adjudicator-model 'qwen3:8b-q4_K_M' \
  --context-tokens 8192 --output-tokens 1024 --max-calls 6 --max-tools 16 --batches 1

# Frozen trials already have traces; the runner refuses to overwrite them.
# For a new trial, use a new --trial-id and --output path, inspect the freeze,
# then run --preflight before omitting that flag for inference.
```

Stop here. Phase 9D statistical discovery and Phase 9E investigation-pipeline integration have not started.
