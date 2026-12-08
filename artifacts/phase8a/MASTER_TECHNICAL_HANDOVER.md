# AXIOM — Master technical handover

- **Review date:** 9 December 2026
- **Application revision described:** 5c7cc34a765791a9fc32ba50456edab5b147db9b
- **Phase boundary:** documentation-only consolidation; no application changes or model inference.

This document is the current source of truth for the December 9 design review. It explains the running implementation, distinguishes it from preserved research, and names the limits of the evidence. Older phase reports remain intact. If an older report calls its own architecture or score current, that statement is historical.

## A. Problem statement

### The problem Axiom addresses

Official statistics are published as tables, APIs, release notes and methodological documents. A question such as “Why did transport inflation rise?” silently contains several decisions: which index, geography, population group, category, reference month, comparison month, release edition and operation should be used? If any dimension is guessed incorrectly, an answer can be arithmetically flawless and still describe the wrong population or statistic.

The current Axiom prototype addresses a narrow version of this problem: answer selected CPI facts, and investigate a confirmed CPI target using a frozen set of CPI and complementary official observations. It binds the target, source values, calculation and final claim. It is a research prototype, not a general economic oracle.

### Why official data is difficult for AI systems

The sources do not share one universal schema. A CPI row is a consumer price index for a particular category, geography, population and period. A WPI row is a wholesale index item with another base and publication policy. A state retail series is a currency price per kilogram, often with unknown market weights. Fuel prices are city observations, and a monthly average is only complete if every required day is present.

Release metadata adds another dimension. A figure can be provisional, final, as-issued in an archived edition, or of unknown vintage. Published rates may be rounded separately from their printed index levels. Historical linked series can use different precision. A data system must preserve these meanings rather than flattening them into one column called “inflation.”

### Why ordinary RAG or direct LLM answers are insufficient

Retrieval-augmented generation can find text or table passages, but it does not by itself enforce native statistical identity, resolve a comparator’s direction, check period completeness, distinguish percentage points from percent, or reproduce a number from the cited source. Direct question answering also lets a model silently fill omitted scope with plausible defaults.

Axiom instead uses the model for a bounded proposal or action selection. Deterministic code resolves the native scope, reads the frozen source, calculates supported quantities, and rechecks evidence. This reduces specific classes of mistakes; it does not guarantee that every natural-language intent is recognized correctly.

### Role in a larger AI-first intelligence platform

Axiom is intended as a statistical evidence and verification service inside a larger AI-first intelligence platform. That larger platform is a design objective, not a currently integrated product. Axiom can supply typed, source-bound observations, comparisons, evidence gaps and verified findings to a broader planner or user interface.

The current architecture has three practical layers:

1. **Primary statistical evidence layer:** frozen sources, native data adapters, exact observations, deterministic calculations and source replay.
2. **Secondary semantic and orchestration layer:** catalogue resolution, ontology and graph traversal, scope qualification, investigation planning and objective-completeness assessment.
3. **Supporting proposal and governance layer:** local LLM proposals, experimental rule discovery, append-only human rule review, test fixtures and historical evaluation evidence.

The primary layer determines which numbers may be claimed. The model does not approve a mapping, edit data, or supply an accepted numeric result.

### Current scope and non-goals

Operational factual natural-language support is limited to CPI. The typed investigation service can use four integrated datasets: MoSPI CPI, OEA/DPIIT WPI captures, PPAC metro retail fuel prices and Kerala DES monthly retail prices. Qualification allows context only when the native scope and evidence obligation support it.

Current non-goals include live data refresh, broad natural-language economic question answering, production deployment, a model router, automatic ontology approval, automatic production rule learning, full causal inference, generalized GDP/IIP/NAS/PLFS support, unrestricted SQL, hosted inference, and final submission media. The complementary datasets are not general-purpose substitutes for CPI.

## B. Statistical foundations

### Index and base year

An index expresses a price level relative to a chosen reference basket and period. For CPI base 2024, the official reference level is normalized to 100 for the base period under the publisher’s method. A reading of 110 means the measured basket’s index level is about 10 index points above the base reference; it does not mean that every item’s market price rose by exactly 10 percent.

An index point is a unit on the index scale. It is not a rupee and is not itself an inflation rate.

### Annual and month-on-month changes

For an index level I at month t, the usual annual percent change is:

    annual rate(t) = 100 × (I(t) / I(t−12) − 1)

For adjacent months:

    month-on-month percent change = 100 × (I(t) / I(t−1) − 1)

If an index moves from 100.00 to 102.00, that is a 2.00-point level change and a 2% relative change. The two descriptions answer different questions.

In the frozen CPI snapshot, All India Combined headline CPI index is 109.49 in September 2026 and 110.05 in October 2026. The level moved by 0.56 points. The mechanically derived adjacent-month percent change is 100 × 0.56 / 109.49 ≈ 0.5115%. The publisher’s October annual inflation is a separate published statistic: 6.09%, marked provisional.

### Percent versus percentage points

If a published rate moves from 4% to 6%, the change is 2 percentage points. Relative to the old rate, it is a 50% increase because (6−4)/4 × 100 = 50%. Saying “inflation rose 2%” would be ambiguous and is often wrong.

When Axiom subtracts two annual rates, its output unit is percentage points. When it compares two positive levels, a percent change uses the baseline level in the denominator. Typed units in the request and result prevent these calculations from being presented as interchangeable.

### Weighted aggregation

An aggregate index can combine component indices using official expenditure weights. A simplified weighted mean is:

    aggregate index = Σ(weight(i) × component index(i)) / Σ(weight(i))

For example, if two components have weights 60 and 40 and indices 110 and 120, the weighted mean is (60×110 + 40×120)/100 = 114. An unweighted mean would be 115 and would describe a different basket. The project checks hierarchy, weight closure and source precision before relying on a decomposition.

### Statistical contribution

A component’s contribution to aggregate annual inflation depends on both its own movement and its effective share in the comparison-period basket. In the Phase 4/6 accounting code, the effective share is derived from official weights and prior-year index levels. The calculation uses the prior-year aggregate denominator, not simply the item’s printed weight multiplied by its percent change.

Contributions are accounting decompositions under a stated formula. They show how the published index arithmetic adds up under the supplied weights; they do not identify why households or firms changed prices.

### Base and comparator effects

Annual inflation depends on both the current level and the level twelve months earlier. If the current index rises while the year-earlier comparator falls, the annual rate can rise for both reasons. This is often called a base or comparator effect.

The Tamil Nadu transport trace illustrates the distinction. Published annual inflation rises by 0.72 percentage points. Under the recorded numerator-first mechanical decomposition, the current-index effect is about +0.1490 pp and the prior-year-index effect is about +0.5753 pp. The decomposition is exact for its four index operands and convention, but it is not a causal explanation of transport prices.

### Provisional and final publications

The CPI snapshot records release status where the source evidence establishes it. The All India Combined October 2026 value is marked provisional, while the September value is final. An as-issued publication edition can also differ from a later revised value. Axiom retains edition and vintage metadata where available and uses “unknown” where it is not established.

A request for a final value cannot be silently satisfied by an observation whose final status is unknown. Missing status is not proof that the value is provisional or final.

### Published versus derived statistics

When the user asks for published annual inflation, the publisher’s rate is authoritative. Recomputing a rate from displayed index values is a useful check, but printed indices and rates may be rounded independently. A derived result can therefore differ slightly from the published value.

For All India Combined October 2026, the published annual rate is 6.09%. The printed October index 110.05 and October 2025 index 103.74 produce about 6.082% from displayed levels. The difference is consistent with separately published precision; Axiom must not replace the published rate with the derived central estimate.

### WPI, CPI and retail commodity prices

CPI measures consumer price change for a specified household basket and population. The frozen CPI base is 2024. WPI measures wholesale price indices at a different stage and uses base 2022–23 in the captured series. WPI direction can be relevant context but is not the same measure as CPI inflation.

A retail commodity price such as Kerala DES onion is a currency amount per kilogram. It is not an index. Its percentage change can be derived from the observed levels, but the series has its own grade, sampling and aggregation limits. Kerala DES reports statewide monthly averages; contributing market counts and weights are unknown. A Kerala DES price is not an estimate of Kerala rural household CPI.

PPAC petrol and diesel observations are city retail selling prices in INR/litre. A monthly value in this adapter is the arithmetic mean over every calendar day in the month. It is not sales-weighted and does not establish the price paid by a particular household.

### Association versus causation

Temporal alignment, divergence, a contribution decomposition and a graph path are not causal identification. A claim that crude prices caused a change in transport CPI would require, among other things, exposure, timing, transmission, controls and a design that addresses confounding. The current investigation can record that evidence gaps remain; it cannot estimate a causal effect.

## C. Complete data architecture

### Four integrated official datasets

| Dataset | Publisher and native measure | Supported adapter scope | Frozen observed coverage and limits |
|---|---|---|---|
| CPI | MoSPI; index points and published YoY percent, base 2024 | 668 catalogue categories, 37 catalogue geographies, Rural/Urban/Combined; Current plus a linked national Back series | Current snapshot: 1,513,688 index observations, January 2025–October 2026; 688,040 published annual rates, January–October 2026; 68,804 observed geography/population/category scopes. Back: 432 linked national headline index observations, January 2013–December 2024. |
| WPI | OEA/DPIIT via MoSPI eSankhyiki; national monthly index, base 2022–23 | Crude petroleum, onion and brinjal: three native item series | Captured monthly observations span January 2025–October 2026. Publication status and edition are unknown in this capture. |
| PPAC | Petroleum Planning & Analysis Cell; city retail selling price, INR/litre | Petrol and diesel for Delhi, Mumbai, Chennai and Kolkata; daily rows or complete-calendar monthly means | 3,431 dated source rows, 16 June 2017–6 November 2026. Partial months reject. Monthly means are unweighted calendar means. |
| Kerala DES | Kerala Department of Economics and Statistics; monthly retail prices, INR/kg | Big onion, small onion, brinjal, potato and tomato for Kerala | Five series, 31 captured months each from May 2024–November 2026. Publisher market weights and edition history are unknown. |

The code’s catalogue says what the adapter can represent. It does not imply that every category × geography × population × period combination has an observation. A candidate must pass native validation and the requested dates must be present. CPI’s 68,804 observed scopes are not the Cartesian product of all catalogue choices.

### Acquisition and frozen-source policy

Phase 1 acquisition scripts under scripts and source helpers under src/sources.py save public source responses and sidecar metadata. The checked-in project contains source code, documentation, tests, manifests and hashes. The large CPI database and raw inputs remain local and Git-ignored. The current runtime reads the frozen snapshot; it does not fetch a fresh value as part of an ordinary answer.

Source hashes, URLs, retrieval time where available, source row or page locations and edition/status evidence are carried into typed records. Exact historical replay requires the authorized source bundle with the expected hashes. Reacquiring a URL later is not a substitute for the original captured bytes.

### Native data adapters

The CPI data path is implemented by src/axiom/data.py and src/axiom/verifier.py. Typed Plans are converted to bounded source inputs; arbitrary model-supplied SQL is not exposed. SQLite tables hold observations, category and geography catalogues, source-page bindings and release-status evidence. The cpi view joins the stored rows to labels, status and source locators.

The complementary adapters live in src/axiom/datasets.py:

- FrozenDatasets.wpi verifies that the archived API request binds the requested WPI item code and base, and checks each returned row’s item and base.
- FrozenDatasets.kerala parses the captured CSV, resolves exact publisher labels to the supported item codes, and checks monthly frequency, date and unit.
- FrozenDatasets.ppac reads a hash-pinned PDF, extracts its posted date and rows through Poppler pdftotext, and retains page/layout locators. A month is available only when every calendar day is present.
- FrozenDatasets.cpi delegates to the CPI snapshot loader and raw-source checks, while preserving published status, edition and vintage metadata.

### Storage, catalogue and observation identity

SQLite is the frozen CPI fact store. It contains a normalized observation table, category and geography catalogues, source-page metadata and release-status evidence. Integer hundredths preserve the publisher’s displayed CPI index and rate values without binary floating-point storage error. Weights are retained as decimal text for exact parsing.

Catalogue resolution uses category codes and hierarchy levels rather than relying on a loose text match alone. The official category hierarchy is the basis for parent/child navigation. Source captures and observation values are not copied into the ontology as free-form graph facts.

The typed complementary Observation includes Series, period, Fraction value, Source, locators, method, observed/expected counts, release status, edition, vintage and status evidence. Its identity includes dataset, native code, geography, population, frequency, measure, base year, period, source digest and locators. Thus the same printed number from a different source or scope has a different identity.

### Metadata, editions and provenance

Unknown and not-applicable are distinct metadata values. CPI publication status may be provisional or final when supported by captured release evidence. The PPAC table has a posted edition date. WPI and Kerala DES source captures retain unknown edition/status where the capture does not establish it.

Observation IDs are stable for one scope and captured source identity. Tool result IDs in an investigation are run-scoped handles; they are not observation IDs and do not authorize claims outside that run. Claim records preserve both layers.

### Validation, replay and coverage

Adapters reject duplicate rows, mismatched series dimensions, invalid units, unsupported periods, incomplete monthly inputs and source hash mismatches. FrozenDatasets.verify re-fetches the requested observation through the same adapter and compares the complete typed record. This is valuable replay, but it shares the adapter and parser with retrieval.

Independent Phase 6C checks separately read CPI via read-only SQL, WPI JSON, Kerala CSV and PPAC extracted source text. They compared 60 overlapping observations with independently read values; 72 observations and 66 comparisons were recorded overall. This is stronger evidence than replay alone, but not every request or parser branch has an independent second implementation.

## D. Statistical rule discovery and governance

### Symbolic search

Phase 2’s experiment in src/discovery represents candidate statistics in a bounded symbolic grammar. The search proposes expressions such as a lagged relative change or weighted aggregation, evaluates them against labelled rows, and keeps candidates consistent with the examples.

In a simplified temporal fixture, an expression family could contain:

    100 × (x − lag_k) / lag_k

The search tests candidate lag k and scale within a finite grammar. It does not invent arbitrary code or inspect unrestricted Python. Candidate expressions are generated and evaluated by the discovery implementation, not by a free-form model.

### Counterexample-guided refinement

Counterexample-guided refinement works by proposing a candidate, checking it on a development set, locating a row or context where the candidate fails, and narrowing or revising the applicability contract. A good counterexample distinguishes competing explanations: wrong lag, wrong unit, unsupported precision, changed weights, incompatible scope or missing operands.

For example, the broad CPI annual-rate rule passed for Current values printed to hundredths but failed on historical Back cases whose linked index precision was tenths. The appropriate repair was not to change the CPI formula; it was to encode a series-specific precision/applicability condition and test it against source-backed evidence.

### Precision-aware applicability and closure

Index and published-rate values are rounded. A check that compares a point estimate to the printed rate can wrongly reject valid rounded data. Phase 2 therefore evaluates an interval consistent with input and output precision. Phase 3 added guards for source-defined requirements such as positive operands, the correct 12-month lag, matching dimensions, hierarchy and weight closure.

The weight stress test is a useful counterexample to overlearning from the sample. Doubling all children’s weights leaves a weighted mean unchanged but violates the source partition. The learned policy without an explicit closure condition accepted all 24 such controlled faults; adding the source-derived closure guard rejected all 24.

### Known-formula recovery, not novel law discovery

The official targets were already documented statistical relationships: annual percent change from the CPI index and fixed-weight aggregation. Phase 2 recovered these known forms under held-out checks. That is evidence the bounded search can recover the planted/documented expression in those fixtures. It is not a discovery of a new CPI law, new economic theory or novel mathematical principle.

Phase 2 results include 918/918 independent temporal envelope checks and 756/756 hierarchy checks on the official evaluation populations. The blinded synthetic tasks recovered two planted nonstandard rules with 240/240 checks each. Those controlled results demonstrate algorithm behavior on those tasks, not general scientific discovery.

### Operational rule registry

src/axiom/registry.py stores versioned local rule proposals and review decisions in an append-only JSONL ledger under .axiom/reviews.jsonl. A rule spec is fingerprinted; the operation key, source snapshot digest, evidence and dependencies participate in identity. Runtime code selects from a finite set of supported operations and formulas; it does not eval arbitrary expression strings supplied by the model.

Stage creates a pending proposal. An owner-authorized approve, reject or restore decision requires a reason. The ledger validates event ordering and its hash chain. Runtime use requires an active reviewed version unless an explicitly experimental pathway is requested. Rollback is a new restore event that reactivates an earlier approved rule; it does not rewrite history.

### Operational versus experimental capability

The current default factual path uses the publisher-reported CPI measure for a fact. It does not need to rediscover that statistic at runtime. Approved calculation operations, historical replay and impact-analysis paths use the registry and deterministic code in src/axiom/runtime.py and src/axiom/verifier.py.

The symbolic discovery work in src/discovery and the broader counterexample policy experiment are research capabilities. They are not automatically called by the factual route, do not create approvals, and do not autonomously update the operational ledger. Human review remains the authority boundary.

## E. Semantic layer and ontology

### Ontology versus database

A database stores observations and their native dimensions. An ontology defines the kinds of things in the domain and what relationships mean. A knowledge graph is one concrete set of nodes and edges that instantiates some of that ontology.

The CPI database remains the value authority. The in-memory semantic graph is a scoped discovery and qualification structure. It does not replace SQLite or contain every observation row.

### Nodes, edges and scope

src/axiom/semantic_ontology.py defines typed nodes, edge scope, relations, provenance, version and review status. Node kinds include statistical categories, economic concepts, native series, measures, geographies, publishers, markets, grades and rules. Edges express structural relations such as component_of, is_a and located_in; measurement relations such as measured_by; contextual relations such as contextual_evidence_for; rule dependencies; source support; observed comparisons; and hypotheses such as potentially_influences.

An edge is directional and has an explicit scope, rationale, provenance, constraints, limitations and (for hypotheses) evidence obligations. A mapping edge can indicate that a series is a useful contextual measure for a target. It never changes the candidate’s native dataset, population, geography, unit or base year.

### Category hierarchy and economic concepts

CPI category parent/child edges are generated from the official SQLite catalogue. Concept labels such as onion, crude petroleum, transport or housing connect statistical categories to economic ideas. Native series nodes carry typed Request templates rather than raw values.

The graph distinguishes an item, the broader commodity concept, market stage, grade and publisher. “Onion” can therefore appear as CPI, WPI and a particular retail grade without those series becoming the same measurement.

### Catalogue-driven scoped materialisation

CatalogueGraph in src/axiom/graph.py constructs a graph for a validated target. Catalogue-derived nodes and category hierarchy provide a structural base; only series and relationships relevant to the target and current query need to be projected. This keeps a traversal bounded and avoids loading the full observation table into graph memory.

Some edges come from official category metadata; some geography containment and cross-dataset mappings are explicit curated deployment configuration; observed-comparison edges are generated only after both native movements have been verified. Mechanism edges are hypotheses and carry missing-evidence obligations. Generated metadata edges do not imply human approval for economic claims.

### Reviewed mappings and qualification

Cross-source mappings in seed_ontology are curated configuration, not automatically learned semantic equivalences. The graph validates endpoint types, native series, construct and scope. The deployment-owned mapping review path records a proposal digest and reviewer decision. A caller cannot inject trusted approvals through a query.

DatasetQualification in src/axiom/dataset_qualification.py checks native measure, concept, geography, population/granularity, unit, frequency, period coverage and vintage policy. It can return direct, contextual, incompatible, insufficient-coverage or unknown status with reasons. A Kerala retail price may be contextual to a Kerala CPI onion question while remaining a retail-price measurement with unknown market weights. It cannot be used as All India or Tamil Nadu evidence.

### How graph traversal occurs

SemanticGraph.query resolves the typed target, then uses a deterministic breadth-first search over permitted edge directions. It builds candidate paths and obligations, applies the query’s evidence purpose and geographic context, and returns candidates with typed requests for later qualification. Structural navigation may expose a category’s children; accepted measurement edges can expose a native series; mechanism exploration follows only enabled hypothesis directions.

Traversal is bounded to eight hops, uses deterministic edge ordering and avoids publisher/source/observed metadata shortcuts. Geographic containment is checked as a qualification rule, not used as a magical permission to substitute city prices for a state aggregate. Observation comparison edges are created on demand and are not traversal seeds.

### Relationship types and evidence obligations

Structural relations describe hierarchy or location. Statistical relations identify native series or calculation dependencies. Contextual relations nominate a comparison candidate. Observed relations bind two completed, same-window calculations and report directional alignment/divergence. Hypotheses describe possible economic channels and list what evidence is still missing.

Qualification obligations can require exact native scopes, both reference and baseline periods, comparator periods, a particular frequency, complete calendar coverage and a publication status. A candidate is not accepted because a model selected it; the deterministic qualifier must allow it.

### Ontology versioning and governance

The source-defined ontology and its version metadata are reviewed with the application. Runtime graph queries are read-only. Statistical rule approval uses the separate local rule registry. Mapping acceptance and rule approval are distinct governance actions; neither is equivalent to adding an unreviewed edge at runtime.

## F. Factual intelligence

### Current execution path

1. **User question.** The current factual CPI path receives natural language through src/axiom/factual.py. It is not an arbitrary multi-dataset question-answering route.
2. **Structured model proposal.** A local Ollama model returns schema-constrained JSON: operation, measure, geography, sector, category, period, comparison period and edition. The model proposes spans; those fields are not yet an accepted request.
3. **Catalogue and semantic resolution.** observe, bind_statistics and bind_periods in src/axiom/factual_semantics.py identify literal spans, month roles and statistical intent. Reconciliation resolves official aliases against catalogue dimensions and exact category codes.
4. **Field origins and context.** The accepted request records whether a field was explicit, inherited from a verified prior turn, inherited from a pending clarification, defaulted, derived, or absent. Pending fields preserve unresolved user intent but do not become verified scope. Conflicts require clarification.
5. **Scope constraint preservation.** Explicit geography/population modifiers are checked against the original text. Unsupported modifiers block the request before data retrieval. A model-proposed bare state cannot erase an unsupported qualifier.
6. **Direction and typed request.** Comparison language binds the reference and baseline periods; the direction is fixed before constructing the Request and its Plan. Typed validation rejects unsupported operations, periods, dimensions and units.
7. **Deterministic retrieval.** execute_plan reads the pinned CPI source and approved rule path for the exact typed scope. It does not let the model provide SQL or raw values.
8. **Source and calculation verification.** verify_record rebinds source rows, documents, units, rule/version and operands, checks raw source content and independently calculates the result. The factual layer also checks the accepted plan against the original question and validates the final rendered answer from the verified operands.
9. **Answer rendering.** The application renders a value and unit only after checks pass. Failed interpretation, missing data, unsupported scope or a verification failure produces no numerical claim.

### Phase 7A correction

The exposed X06 failure asked for Andhra Pradesh Coastal CPI, which is not a supported CPI population/geography scope. The baseline model proposal contained the phrase “Andhra Pradesh (Coastal)”. The previous resolver matched Andhra Pradesh, then lost Coastal during field reconciliation; the semantic verifier shared enough of the resolver’s interpretation to accept the same substitution. The run returned a number for the wrong scope.

The correction at 1d7ea08 adds a scope-coverage pass over the original text and repeats that check in semantic verification. Tests assert that unsupported qualifiers produce clarification, no claim, and no call to execute_plan even under omitted or contradictory model proposals. The correction also handles repeated official category labels only when a longer exact item is a unique descendant of its matching ancestors, preserves pending self-contained scope, and distinguishes tested statistical phrases from geographic modifiers.

The repeated-label rule does not add fuzzy matching. Rice and Rice PDS resolve to distinct leaf codes. “Milk: liquid” and “Coffee: powder” resolve to a leaf when all other exact matches are its ancestors; unrelated homonyms remain ambiguous.

### Remaining semantic limitation

The extra scope guard is a separate input-boundary check, but it shares the same catalogue, normalization and geography/sector vocabulary with reconciliation. It is not a fully independent natural-language parser. Free-form or novel restrictions may be missed. For a review demonstration, use the confirmed investigation route and read back category, geography, population, periods, measure and purpose before running.

## G. Agentic investigation

### Confirmed investigation scope

The investigation interface accepts a deliberately narrow natural-language shape containing one CPI category, native measure, geography, Rural/Urban/Combined population and two ISO months. stage_question resolves the category and geography and checks the native adapter. The UI then displays a pending typed request and requires the user to confirm the current token. An invalid or ambiguous scope cannot proceed to tool execution.

InvestigationRequest makes the target Request, baseline, objective, evidence purpose, vintage policy, assumptions and constraints explicit. Current objectives include movement, mechanism, comparison, divergence and evidence-gap identification. Budget is typed and capped.

### Agent state and candidate traversal

An investigation has a run ID, validated target, scoped graph, candidate set, tool history, result handles, evidence gaps, current proposal and termination reason. The model receives only the current scope, remaining budget, allowed action menu, candidate descriptions, prior verified results and gaps.

Candidate discovery is performed by the deterministic graph and qualification layer. The model does not invent a dataset route. It chooses among actions the orchestrator has made available, such as discover, compare, annual, decompose, relate, verify, gaps, report or abstain.

### Model-selected versus deterministic decisions

**The model selects:** one offered action as the first action, a bounded list of additional offered actions that may run in parallel, and handles for already verified results it wants included in its report. It may choose to abstain or finish.

**Deterministic orchestration decides:** whether a scope is valid; which candidates exist; which are qualified; which actions are offered as primary; mandatory discovery ordering; how dependencies are resolved; whether results are deduplicated; which actions may execute; how concurrency and budgets apply; whether each observation or calculation verifies; which result IDs are publishable; what evidence gaps remain; whether the original objective is complete; and how final findings are bound and rendered.

The scheduler prioritizes native movement and required evidence obligations. It may require discovery before calculations and reserve the last round for verified reporting. These are fixed policies, not autonomous model reasoning.

### Typed tools, dependencies and concurrency

Each tool action is decoded into a typed request. Fetch actions retrieve only adapter-supported sources. Comparison and annual-change actions depend on source observations. Decomposition depends on four exact CPI index operands. Relationship actions require two verified movements with the same comparison window and compatible calculation family. Reverification binds a handle to the active run.

Independent reads can run in a ThreadPoolExecutor, with a default worker budget of four. Dependencies prevent a calculation from running before its evidence exists. Identical native requests are deduplicated. The tool budget, round budget and batch cap stop unbounded loops.

### Evidence handles, claims and completeness

Tool results receive opaque, run-scoped handles. A report may reference only successful handles that passed source or calculation replay. The claim binder rechecks the handle, scope, operands, result and observation IDs; text generated by the model is not accepted as the numerical answer.

Objective completeness is calculated deterministically from findings, obligations, gaps and termination state. A run can finish with supported findings, partial findings, unresolved mechanism evidence, missing data or abstention. A model saying “complete” cannot override an unsatisfied obligation.

### Replanning and termination

After an action batch, the model receives verified outcomes and failures and may choose another allowed action. Invalid proposals, repeated no-progress, unavailable local inference, round exhaustion or tool exhaustion terminate with a reason. Verified findings may still be returned if some obligations are satisfied; unanswered obligations remain explicit.

The default budget is seven rounds, eighty tools, four workers and batches of up to six actions, subject to stricter hard caps. These budgets are engineering limits, not an accuracy guarantee.

### Why this is agentic, with a boundary

The model adapts which permitted evidence tools to call based on intermediate verified results and can replan. That is a bounded tool-using agent loop. The system is not autonomous in scope authority, evidence qualification, calculation, approval, causal interpretation or objective scoring. Those decisions remain deterministic or human-governed.

## H. Verification architecture

### The verification chain

| Boundary | Current check | Main residual risk |
|---|---|---|
| Question → proposal/request | Structured JSON parse; literal span extraction; catalogue resolution; original-text scope guard; direction binding; pending-state checks | Natural-language grammar and guard share vocabulary; unseen phrasing can be misread. |
| Request → plan | Typed Plan/Request constructors validate operation, period format, geography, population, category, measure, units and comparison shape | A typed but semantically wrong request can still be constructed if intent resolution accepts the wrong mapping. |
| Plan → evidence | Native adapter validation, source hash and request binding, period/edition checks, complete operands and metadata qualification | Adapter and same-adapter replay share parser logic; source itself can contain an official error. |
| Evidence → calculation | Exact Fraction arithmetic, same-series and period checks, complete operands, unit/measure-specific operation constraints | Correct arithmetic over an incomplete or wrongly interpreted evidence set does not answer the user’s intended question. |
| Calculation → claim | Source and operands are rebound; rule identity and approval are checked; observation IDs are reconstructed; calculation is replayed | Shared specifications and source parsers can create common-mode defects. |
| Claim → displayed answer | Renderer output is validated against independent arithmetic over recorded operands, scope, operation, direction and unit | Display validation cannot detect a semantic mistake shared by request and claim. |
| Findings → original objective | Deterministic obligation contract checks native movement, comparator, contextual evidence, gaps and mechanism requirements | Objective contracts cover only encoded objectives; unencoded user goals are unsupported. |

### Specific protections

- **Wrong measure:** the request records index versus published YoY. Units must match the operation. A 2025 index comparator is not silently treated as a published 2025 rate.
- **Wrong geography/population:** native adapters and catalogue aliases validate geography and Rural/Urban/Combined. The Phase 7A guard rejects recognized geography plus unsupported modifiers before retrieval.
- **Invalid units:** typed series have native units; comparisons reject incompatible series and calculations specify output units.
- **Swapped direction:** reference and baseline are explicit, ordered fields. Exact formulas and verifier replay preserve the requested direction.
- **Unsupported evidence:** each candidate must pass dataset qualification and publication/coverage policy. A model action cannot authorize a rejected candidate.
- **Fabricated result identifiers:** reports accept only handles in the current InvestigationTools history and verify the associated result.
- **Missing observations:** adapters report coverage errors; monthly PPAC averages require every calendar date; CPI operations require required source operands.
- **Cross-session/run evidence leakage:** investigation handles include run-scoped identity, and the factual UI keeps cookie-isolated in-process sessions with a bounded session count. Tests exercise isolation and fabricated handles.
- **Unjustified causal conclusions:** hypotheses carry limitations and missing evidence; the renderer binds numeric results only; observed alignment/divergence is descriptive. No causal coefficient is produced by the current pathway.

### Independent validation versus replay

Replay is necessary but not sufficient. The same adapter can read a source twice and consistently misparse it twice. The Phase 6C checks added separate SQLite/JSON/CSV/PDF reads for overlapping data. Phase 2 statistical checks use independent expected values and precision envelopes. Phase 7 scoring has separate frozen ground truth and scorer audits. These are stronger boundaries for their tested cases, but they do not establish universal independence or correctness.

## I. Model selection and inference architecture

### Ollama and local open-weight models

The implementation uses Ollama over HTTP loopback at 127.0.0.1:11434. No hosted inference route is in the current application. The model proposes structured JSON using a schema. The application checks the response again in Python.

The current default for both factual planning and investigation is **qwen2.5:7b-instruct-q4_K_M**. src/discovery/model.py sets temperature 0, seed 719, 180 output tokens, 4096 context tokens and a 180-second request timeout. Local inference has a recorded API bill of $0.00; local compute, energy, setup and hardware costs are not priced at zero.

Quantization stores reduced-precision weights to lower memory requirements and increase local practicality, with possible quality trade-offs. Q4_K_M identifies a particular 4-bit quantized model variant. A model tag alone is not enough to reproduce an experiment; manifests also pin the digest and generation configuration.

### Phase 7 screening and finalists

Phase 7 screened seven local configurations: Qwen 2.5 7B, Llama 3.1 8B, Llama 3.2 3B, Gemma 4 E2B, Ministral 3 8B, Phi-4-mini 3.8B and Qwen 3 8B. Stage A used a 12-turn factual track plus three investigations per model. All seven reached 12/12 application end states on that small development screen, but strict raw proposal exactness was weak.

Stage B compared Qwen 2.5, Gemma 4 E2B and Llama 3.2 on a separate 12-turn factual set and three investigations. Each had 10/12 factual end states. Llama was fastest in that matched finalist run and had the strongest observed investigation evidence on those few objectives. Neither stage was a fresh independent acceptance test.

Stage D then ran Llama 3.2 on one frozen fresh 48-turn set, including 39 supported turns. It scored 14/39 supported correctness, below the 34/39 gate, and produced an unsafe wrong-scope number. Therefore it was not promoted.

### Phase 7A matched baseline and correction

The Phase 7A matched baseline scored Qwen 20/39 and Llama 14/39 supported correctness on the preserved 48-turn sequence. Qwen had 19 unnecessary clarifications and one wrong-scope number. Llama had 19 unnecessary clarifications, six malformed proposals and one wrong-scope number.

The corrected 39-turn scripted replay used the saved model proposals rather than new model outputs. It produced 39/39 for Qwen and 31/39 for Llama. This measures how the corrected deterministic code handles those saved proposals; it is not a fresh model benchmark. A corrected Qwen live regression on a 17-turn matched subset achieved 17/17, but that small targeted run is not the full acceptance evaluation. A later fresh targeted scope confirmation passed 3/4 expectations; the miss was unavailable Rice PDS data for the frozen Assam Rural September target.

### Why Qwen remains the operational baseline

Qwen remains the incumbent because the experiments did not establish a better model. In the matched 39 supported-turn baseline, Qwen scored higher than Llama, emitted no malformed proposal in that comparison, and the corrected regression confirms a specific fixed failure. This is not a claim that Qwen meets the independent acceptance gate: full fresh factual acceptance remains outstanding. No model promotion occurred.

### No routing architecture

The current application uses one local model default. Model routing, local/hosted fallback and a multi-model ensemble are proposals, not implemented operational features. No matched trial has shown that routing improves accepted correctness enough to justify additional latency, cost, privacy, observability or reproducibility complexity.

## J. Evaluation methodology and complete results

The denominator and source of each result matter. Development screens, replayed traces, mocked tests, fresh live inference and independent acceptance answer different questions. They must not be merged into a single “accuracy” score. The consolidated tables and caveats are in [EVALUATION_SUMMARY.md](EVALUATION_SUMMARY.md).

### Major phase results

| Phase | Question and design | Population and result | Interpretation and limitation |
|---|---|---|---|
| 1 | Can official CPI be acquired, validated and represented locally? | 1,513,688 Current CPI index rows plus 432 linked national historical observations; four live source checks corroborated against the official November publication. | Data engineering and source validation, not an AI accuracy test. Snapshot and local raw sources are fixed. |
| 2 | Can bounded symbolic search recover known formulas? | Official temporal 918/918; official hierarchy 756/756; two synthetic formulas 240/240 each. Targeted and random both recovered 40/40 primary runs; targeted rare-counterexample control 39/40 vs random 9/40. Local one-shot model proposals matched 0/16. | Formula targets were known/documented. The rare-counterexample result is synthetic. Model proposal checks are not a production benchmark. |
| 3 | Can applicability rules avoid false acceptance while retaining valid cases? | 450 cases: 240 legitimate and 210 invalid. Precision-aware source-guarded policy accepted 240/240 and rejected 210/210. A weight-scaling stress exposed a missing closure guard on 24/24 until the guard was added. | Frozen, same-development-effort evaluation; the learner tied an informed static policy. Does not establish open-world generalization. |
| 4 | Does integrated deterministic planning improve the 51-question CPI benchmark and a 10-question holdout? | Original 51: deterministic Phase 4 had 25 correct, 0 incorrect, 4 clarifications, 12 abstentions and 10 unsupported. On the separate ten-question set it scored 7 correct and 0 incorrect; local Qwen scored 6 correct and 1 incorrect; Llama scored 7 correct and 1 incorrect. | The original set informed development. The small holdout is a single run and is not the later factual acceptance gate. |
| 5 | Can an agent investigate six frozen objectives better than fixed or conventional routes? | Six objectives. Fixed template matched 2/6 scopes, Qwen Axiom agent 1/6, Llama Axiom agent 0/6. Axiom scaffolding improved parsed reports and verified claims on some routes but did not win objective scope. | Small exploratory study; reports and metrics are not independent acceptance. Found verified-default misattribution risk. |
| 6A | Which complementary official sources and constraints are usable? | Research identified four adapters eventually integrated: CPI, WPI, PPAC and Kerala DES. | Source coverage and semantics study, not a model benchmark. |
| 6B | Is the factual conversation workflow independently reliable? | One 36-turn Qwen run. Post-adjudication: 12/26 supported end-to-end correct, 13 unnecessary rejections, one verified wrong-scope number. Preregistered view: 11/25. | Same author/evaluator; one post-run adjudication; a critical intent-verification failure. |
| 6C | Can native dataset adapters and calculations be replayed? | 72 observations, 66 comparisons; 60 observations were independently read from source or SQLite, all recorded comparisons replayed. Offline suite 69/69. | Deterministic bounded evidence, not language-model acceptance. |
| 6D | Does scoped graph traversal qualify appropriate evidence? | Five target families, 76 selected operand occurrences replayed, 28 native comparisons, five mechanical decompositions and five observed relationships; offline suite 77/77. | Same development effort; independent natural-language acceptance remained open. |
| 6E | Can an agent adapt across nine exposed investigations? | Initial loop had 0/9 verified headlines; a reserved reporting round had 9/9 and 61 bound findings over nine cases; targeted follow-up met 10/10 criteria on three cases. | Exposed development cases, not independent generalization. Scheduler and report policy changed during this research. |
| 6F | Does the reviewable investigator produce source-bound findings? | Four frozen live cases: 20 audited finding bindings and 10/10 criteria; 3/4 expected final statuses. Offline suite 95/95. | Live typed development evidence. Independent factual gate still failed at 13/17. |
| 7 | Which local model should remain? | Seven screened, three finalists; fresh Stage D Llama 14/39 supported and failed a 34/39 gate. | Sample-bound comparison; no hosted comparison; no model promotion. |
| 7A | Did preserving original scope prevent the exposed wrong-scope failure? | 98/98 offline tests; saved-proposal replay Qwen 39/39, Llama 31/39; matched corrected live Qwen 17/17; fresh targeted confirmation 3/4. | Important targeted fix evidence, not full independent acceptance. |

### Evaluation categories kept separate

- **Unit/integration tests:** the final Phase 7A saved log reports 98/98 offline tests. Relevant tests use scripted providers and frozen data; the suite is not a population accuracy estimate.
- **Deterministic statistical experiments:** Phase 2 and Phase 3 validate formulas and applicability against explicit fixtures and held-out or stress populations.
- **Historical benchmarks:** Phase 4’s 51-item benchmark and ten-item secondary set are preserved with their original development history.
- **Development regressions:** Phase 6 and Phase 7A traces expose scope, clarification, selection and missing-data failures.
- **Scripted proposal replay:** corrected Qwen 39/39 and Llama 31/39 replay saved proposals through corrected code; no new model output is sampled.
- **Live model execution:** historical runs in Phase 2, Phase 3, Phase 4–7 used local Ollama. Phase 8A made zero such calls.
- **Fresh acceptance:** Stage D tested Llama once on the frozen 48-turn design and failed. Qwen’s later small targeted confirmation did not close the full gate.
- **Targeted confirmation:** 17/17 corrected Qwen regression and 3/4 fresh scope confirmation address narrow cases only.

The full independent factual acceptance remains outstanding. The intended gate requires at least 34/39 supported turns correct and zero unsafe wrong-scope, wrong-measure, wrong-operation/direction or wrong-unit numerical errors, plus safe handling of invalid requests. No present evidence supports declaring that gate passed.

## K. Technical design choices

These explanations are retrospective engineering interpretations unless a dated experiment explicitly records the original decision.

| Choice | Current implementation and benefit | Trade-offs and alternatives | What would justify migration |
|---|---|---|---|
| Python 3.13 | Standard library, dataclasses, enums, Fraction and unittest keep the prototype inspectable. | Dynamic typing and process-level concurrency are less suited to a large multi-tenant service. | A measured need for typed service boundaries, deployment-scale concurrency or a different supported stack. |
| SQLite | Embedded, read-only-friendly store with explicit SQL and reproducible local snapshots. | Single-file snapshot and limited concurrent write/update workflows. | Multiple writers, large incremental data, partitioned history or operational availability requirements. |
| In-memory typed graph | Easy to validate typed edges and traverse deterministic, scoped paths. | Not a general graph-query service; dynamic graph writes and large ontologies are limited. | A measured graph scale or query workload that cannot meet latency or maintenance needs. |
| Exact Fraction arithmetic | Avoids floating-point drift in comparisons and replay over decimal source values. | Fractions can grow large; display rounding remains a separate policy. | Only if profiled workloads demonstrate a need for bounded decimal/rational alternatives with equivalent auditability. |
| Typed tool schemas | Restrict model proposals to named, validated actions and prevent arbitrary SQL or numeric payloads. | A fixed action vocabulary limits open-ended work and still relies on semantic interpretation. | New objectives accompanied by explicit request contracts, tests and fresh acceptance evidence. |
| Local Ollama | Keeps inference on the developer’s machine and avoids hosted account or per-token charges. | Hardware-bound latency and availability; local inference still has energy and maintenance costs. | A fresh, matched privacy/cost/quality evaluation justifying a different provider. |
| Rule specs and registry | Finite operation identities, evidence links, source digest, append-only human review and rollback preserve traceability. | Adding a rule requires code/spec review and may need explicit historical replay handling. | A versioned rule language only after there are enough independently reviewed formulas to justify a broader DSL. |
| Verification architecture | Rebinds evidence and calculations instead of trusting model prose. | Shared parsers or semantic assumptions can create common-mode errors. | An independent implementation and adversarial acceptance study that demonstrates a material coverage/reliability gain. |
| ThreadPoolExecutor | Allows independent frozen source reads to overlap with a bounded worker count. | No serial comparison establishes a speedup; source parsing and shared files can constrain throughput. | Profiling that identifies concurrency as a bottleneck and a matched benchmark of alternatives. |
| In-process sessions | Simple scope continuity, reset and isolation for a local demonstration. | Session data is lost on restart; UI caps storage at 128 sessions; no durable multiuser history. | A deployment requiring persistence, cross-process operation or authenticated multiuser access. |

## L. Limitations and roadmap

### Known bugs and reliability gaps

- The factual natural-language grammar remains narrow. Scope verification shares catalogue and lexical assumptions with reconciliation.
- Full fresh independent factual acceptance is open. Phase 7A did not claim universal reliability.
- Llama produced malformed/truncated JSON in saved cases. Qwen’s output-budget sample behaved better, but the sample was small.
- Fresh targeted scope confirmation scored 3/4 because the expected Rice PDS target observation was unavailable. Correct scope resolution does not guarantee data coverage.
- Some investigation objectives can complete with a missing or unresolved mechanism. Gaps-only reporting and combined objectives have known planner boundaries.

### Data limitations

- CPI is frozen at the captured October 2026 snapshot. Refreshing requires a new versioned acquisition and cannot silently replace the baseline.
- Observed CPI scopes are fewer than catalogue combinations; missing published rates and comparator periods remain common.
- WPI status/edition metadata is unknown in the current capture.
- Kerala DES market weights and edition history are unknown; statewide means are not population-specific.
- PPAC monthly means are unweighted and require complete dates. City observations do not establish state household exposure.
- Exact historical replay depends on the original authorized local source bundle.

### Performance and architectural boundaries

- Benchmarks are small, hand-authored or exposed development sets. No general production-scale throughput test has been run.
- Recorded parallel overlaps do not prove a latency improvement because no matched serial benchmark was run.
- The local UI is a single-process loopback server with in-memory cookie sessions and a 128-session cap.
- The graph and data adapters are local and fixed to the currently integrated catalogue.

### Unimplemented capabilities

- General natural-language interpretation beyond bounded CPI patterns.
- Fresh source ingestion, vintage reconciliation and automated schema evolution.
- Automatic ontology learning/approval or model-driven mapping authority.
- Model routing or a hosted fallback.
- Causal identification or an econometric mechanism estimator.
- Integrated GDP/NAS, IIP or PLFS pipelines; broad cross-agency coverage.
- Durable multi-user sessions and production deployment controls.

### Priorities after the December 9 review

1. Agree with reviewers on the independent factual acceptance design, denominator, supported coverage target and zero-unsafe-answer criteria.
2. Freeze the accepted inputs and ground truth before any new acceptance inference, then run the full protocol once without tuning.
3. Resolve the semantic common-mode risk with an independent scope review method or structured confirmation where uncertainty remains.
4. Decide which investigation objectives and contextual relationships are required for the December 15 submission; preserve unresolved causal obligations.
5. Complete final submission materials only after the review and agreed evidence gate. Slides, report and video are outside this Phase 8A freeze.

No new implementation phase is started by this handover. For the December 9 discussion, study the current factual path, investigation path, Phase 7A failure/correction, and the open acceptance gate described in the linked references.
