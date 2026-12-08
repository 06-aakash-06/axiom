# Axiom technical defence questions and answers

Answers describe the code and evidence at application revision 5c7cc34. Where evidence is bounded or incomplete, the answer says so.

## Problem and statistical foundations

### 1. What problem does Axiom solve?

Axiom explores how an AI system can answer bounded questions about official economic data while preserving statistical scope, units, publication metadata, source identity and calculation evidence. Its current language path is focused on CPI facts and confirmed CPI investigations; it is not a general economics assistant.

### 2. Why are official data difficult for language models?

The user’s intent includes dimensions that are easy to conflate: statistical measure, category, geography, population, frequency, period, edition and comparison direction. Official datasets use different units and definitions, and missing or provisional data can change what is safe to say. A plausible number is insufficient unless it belongs to the requested statistical object.

### 3. Why not use ordinary RAG?

RAG can retrieve passages, but it does not inherently enforce native statistical identity, period completeness, exact arithmetic, source edition or percentage-point units. Axiom uses typed adapters and replay checks for those jobs. Retrieval text may still support a broader system, but it is not a substitute for the current deterministic evidence path.

### 4. Why not use a larger LLM?

No matched experiment shows that a larger model would pass the factual acceptance gate. Larger models may improve proposal quality, but they do not by themselves ensure correct scope, source binding or calculation. The current safeguards and acceptance protocol remain necessary at any model size.

### 5. Is Axiom actually agentic?

The investigation route is a bounded tool-using loop: after seeing verified results, the model can select another allowed action batch, report result handles or abstain. The orchestration decides what actions exist, validates them, schedules dependencies, verifies results and assesses objective completeness. It is agentic in bounded action selection, not autonomous in data authority or causal reasoning.

### 6. What is the primary layer?

The primary layer is frozen statistical evidence and deterministic source/calculation verification. The model proposes a request or chooses an offered evidence action. It does not supply accepted numeric values, approve mappings or decide that a mechanism is causal.

### 7. Which datasets are integrated?

The frozen adapters support MoSPI CPI, OEA/DPIIT WPI captures, PPAC metro petrol/diesel and Kerala DES monthly commodity prices. Natural-language factual execution is CPI-only. The investigator may qualify the three complementary datasets as context while preserving their native scope.

### 8. Does the catalogue imply every series exists?

No. The CPI catalogue describes 668 categories and 37 geographies, but the snapshot has 68,804 observed category/geography/population scopes. A supported category and geography do not guarantee a value for every period or measure. The adapter checks requested coverage.

### 9. What does the CPI base year mean?

The current CPI series uses base 2024, where the reference level is normalized according to the publisher’s methodology. An index is a relative measure of a basket, not a rupee price. A value of 110 is about 10 index points above 100, not a claim that all prices rose 10%.

### 10. How is annual inflation calculated?

The standard annual percent change is 100 × (I(t)/I(t−12) − 1). The factual system prefers the publisher’s reported annual rate when the user asks for published inflation. A derived rate from displayed index levels can differ because the source values have been rounded separately.

### 11. What is month-on-month change?

For adjacent monthly index values, it is 100 × (I(t)/I(t−1) − 1). Axiom only derives this when the request and native measure support it. The index-point difference and the relative percent change are separate outputs.

### 12. What is the difference between percent and percentage points?

If a rate rises from 4% to 6%, it rose by 2 percentage points and by 50% relative to its prior rate. Subtracting two annual rates produces percentage points. A relative change between levels divides by the baseline level and is measured in percent.

### 13. How does weighted aggregation work?

A weighted aggregate is Σ(wᵢIᵢ)/Σwᵢ. The example with weights 60 and 40 and indices 110 and 120 gives 114. Axiom checks official hierarchy and weight closure before contribution calculations; an unweighted average would not represent the same basket.

### 14. What is a statistical contribution?

It is a component’s accounting share of an aggregate movement under a specified decomposition. The project derives an effective comparison-period share from official weights and prior-year levels, then applies the component movement. It is not a causal effect.

### 15. What is a base effect?

Annual inflation compares the current index with the index twelve months earlier. If that year-earlier denominator changes, the annual rate can move even if the current month’s movement is modest. The Tamil Nadu transport trace’s prior-year index effect is a mechanical comparator effect, not a causal account.

### 16. How are provisional and final releases handled?

The CPI store retains provisional/final evidence when the source establishes it. October 2026 All India Combined is provisional in the frozen snapshot. If a query requires final status and the adapter cannot establish it, the system should not silently label the value final.

### 17. Why keep published and derived statistics separate?

The publisher’s reported annual rate is the proper answer to “published inflation.” Printed indices may be rounded to a different precision than the published rate, so recalculation can differ slightly. Axiom labels derived results and does not replace the published number.

### 18. How do WPI and CPI differ?

CPI tracks consumer prices for a specified population and basket, with current base 2024. WPI measures wholesale prices at another market stage and uses base 2022–23 in the captured data. A movement in WPI may be context for a CPI investigation but cannot be substituted as CPI evidence.

### 19. Why are Kerala retail prices not CPI?

Kerala DES values are monthly currency prices per kilogram, with unknown contributing-market weights. CPI is a weighted consumer basket index with a defined population design. A DES annual price change can be described alongside CPI, but it does not estimate Rural or Urban CPI.

### 20. Can an observed correlation establish causation?

No. Alignment, divergence and mechanical decomposition describe statistical relationships. Causal attribution requires exposure, timing, controls and an identification design that addresses alternative explanations. The current mechanism tool records evidence obligations and abstains from causal conclusions.

## Semantic layer and ontology

### 21. How is a semantic layer different from a database?

The database stores observations and source metadata. The semantic layer describes how statistical categories, concepts, native series, units, geography, rules and evidence relate. The graph helps discover and qualify candidates; it is not the value store.

### 22. Is an ontology the same as a knowledge graph?

No. The ontology defines types and permitted relation meanings. The graph is a set of typed nodes and edges built from that model, the official catalogue and reviewed configuration. A database remains the source of numeric observations.

### 23. What are examples of graph nodes and edges?

Nodes represent CPI categories, concepts such as onion, native series, measures, geographies, publishers, markets, grades and rules. Edges express hierarchy, containment, measurement, contextual evidence, statistical dependencies, source support, observed comparisons and hypotheses.

### 24. How does a graph traversal work?

CatalogueGraph creates a graph scoped to a validated target. SemanticGraph uses deterministic breadth-first traversal over allowed edge directions, caps the path length, and returns candidate paths plus obligations. DatasetQualification then checks native measure, unit, geography, frequency, dates, coverage and vintage.

### 25. Which mappings are generated and which are curated?

CPI category-parent relations are generated from the official SQLite catalogue. Cross-dataset concept mappings and some geography containment are explicit deployment configuration. Observed-comparison edges are created only after two verified movements exist. Mechanism edges are hypotheses with missing-evidence requirements.

### 26. How does the ontology evolve?

It is versioned and reviewed in source configuration. Runtime queries do not learn or write new mappings. A mapping proposal must pass endpoint and scope checks and receive the required review decision before being accepted. Rule approval uses a separate registry.

### 27. Does a contextual mapping allow substitution?

No. A contextual edge says a series may inform a specific investigation purpose. It keeps its native geography, population, measure and unit. For example, Chennai pump prices can be contextual to Tamil Nadu transport, but they do not become a statewide household exposure measure.

### 28. How is geography containment handled?

Containment is explicit typed metadata used during qualification. It can allow a city series to be considered in the containing state for bounded context. It does not change the candidate’s city scope or authorize it as a substitute aggregate.

## Rule discovery and governance

### 29. How does statistical rule discovery work?

Phase 2 uses a finite grammar of temporal and aggregation expressions. Candidate formulas are evaluated against labelled rows. The search can narrow candidate sets using counterexamples and source-derived precision constraints. It cannot invent arbitrary executable Python.

### 30. Does Axiom discover new economic laws?

No such claim is supported. The principal official formulas were already documented: annual percent change and weighted aggregation. The experiment recovered known forms on bounded data and also found planted synthetic formulas. That is not novel mathematical or economic law discovery.

### 31. How are rules approved?

The local append-only ledger stores versioned proposals and decision events. An owner-authorized human approves, rejects or restores a rule with a written reason. Runtime selects an active approved version; staging a proposal does not activate it.

### 32. How does rollback work?

Rollback is a new restore event referring to an earlier approved version. The ledger history remains append-only, so a current result and an as-issued historical result can be distinguished. It does not rewrite old review records.

## Factual intelligence and verification

### 33. What exactly does the model do in factual answering?

It returns a structured proposal for operation, measure, geography, sector, category, periods and edition. A deterministic parser checks the original wording, resolves catalogue entities, reconciles conversation state and creates a typed request. The model does not provide the value.

### 34. How does the system handle explicit, inherited and pending fields?

The accepted request records origins such as explicit, inherited, inherited_pending, defaulted, derived and absent. A clarification can preserve independently recognized scope as pending, but it is not accepted evidence. Conflicts stay unresolved until the user supplies a supported correction.

### 35. How was the Phase 7A scope failure corrected?

The original question named Andhra Pradesh Coastal. The old parser matched the supported state name, discarded Coastal and returned a Combined CPI number. Phase 7A checks the original scope text before retrieval and repeats that check in semantic verification. The correction safely rejects the tested phrase while keeping the original wrong result and corrected replay in history.

### 36. What happens to an unsupported geography or population restriction?

The intended behavior is clarification with no claim and no data retrieval. Phase 7A tests patch execute_plan and confirm the unsupported qualifier blocks execution even if the model omits or contradicts it. The guard covers tested patterns, not every possible free-form phrase.

### 37. What if the verifier shares a mistake with the model?

That remains a real risk. The verifier checks accepted scope and source-backed arithmetic, but the Phase 7 failure demonstrated that shared semantics can validate a substituted request. Phase 7A adds a second pass over the original text, but it shares the catalogue and lexicon. Independent structured confirmation and independent acceptance are still needed.

### 38. How are displayed answers checked?

The system binds a claim to exact operands and scope, replays source rows and rule identity, recomputes the numerical result and validates the rendered unit, comparison period and scope. This catches arithmetic, source, operation and display tampering when the relevant assumptions are correct.

### 39. How are fabricated or cross-run result IDs prevented?

Investigation reports can select only handles in the current tool history. The binder revalidates each handle, and run-scoped identifiers prevent a handle from another investigation from being treated as current evidence. Tests cover fabricated and cross-run cases.

### 40. Is source replay an independent implementation?

Not always. FrozenDatasets.verify reuses the same adapter and parser. Phase 6C also added independent SQL/CSV/JSON/PDF reads for overlapping observations, and Phase 2 used independent numerical expectations. Those checks strengthen specific cases but do not provide a second implementation for all sources.

## Model selection and evaluation

### 41. Why use Ollama and local models?

The current inference adapter calls Ollama on loopback and keeps prompts on the local machine. It avoids a hosted dependency and recorded API charges. Hardware, energy and setup costs are not free, and local model availability is a deployment dependency.

### 42. What does Q4_K_M mean?

It is a quantized model variant that stores weights at reduced precision to lower memory and run locally on available hardware. Quantization can affect output quality. Reproduction therefore pins the model digest and runtime settings as well as the human-readable tag.

### 43. Why did Qwen remain the baseline?

It was the incumbent and scored 20/39 supported correctness against Llama’s 14/39 in the matched Phase 7A baseline. The alternatives did not pass the fresh gate. This justifies not promoting Llama; it does not establish that Qwen itself is reliable enough for unrestricted use.

### 44. Why did the fresh benchmark fail?

Stage D tested Llama 3.2 once on 39 supported turns within a 48-turn factual set. It achieved 14/39, below the 34/39 threshold, and included a wrong-scope numerical answer. The failure indicates that Stage A/B development outcomes did not transfer to this fresh task mix.

### 45. How can you claim improvement without fresh acceptance?

Only narrowly. The Phase 7A fix blocked the exposed wrong-scope case; corrected Qwen live regression was 17/17 on a targeted subset; and offline tests passed 98/98. These are regression and engineering results. They do not support a claim that the full factual acceptance gate passed.

### 46. Does the 39/39 corrected Qwen replay mean the product is ready?

No. The replay reused saved Qwen proposals and fed them through corrected code. It measures deterministic handling of that fixed proposal sequence. It does not sample new model behavior or test an independent unseen benchmark.

### 47. Why not raise the output-token cap?

The paired eight-prompt experiment found Qwen returned valid JSON on 8/8 at both 180 and 320 tokens, with no observed gain at the larger cap. Llama remained valid on only 2/8 at either cap. The sample is small, but it did not justify changing the operational 180-token setting.

### 48. Is there a model router or hosted fallback?

No. The current operational path is a single local Qwen model. A model router or hosted fallback is proposed future work and has no matched evidence of quality or cost benefit. Phase 8A made no hosted calls.

## Agentic execution and scalability

### 49. Which decisions are model-selected in an investigation?

The model picks a first action and a bounded parallel batch from an offered menu, then can select verified handles or abstain. The orchestrator fixes the menu, mandatory ordering, dependencies, qualification, concurrency, evidence replay, objective completeness and output binding.

### 50. How does concurrency work?

The investigator can execute independent retrieval actions in a bounded ThreadPoolExecutor, defaults to four workers, deduplicates equivalent requests and waits for dependencies. Phase 6 traces show real overlaps, but no matched serial benchmark measured a speedup.

### 51. Can this architecture generalize to GDP or other datasets?

The typed adapter, source provenance and qualification patterns could be reused. But GDP/NAS, IIP and PLFS are not integrated operational datasets, and their dimensions, revisions and methods need their own catalogue, adapters, evidence policies and acceptance suite. Generalization is a future hypothesis.

### 52. How would you establish a genuine causal explanation?

First specify a causal estimand and exposure mechanism. Then obtain comparable unit-level or regional exposure, input costs, taxes, lag structure and relevant controls, check the data-generating process, and choose an identification design such as a natural experiment or justified panel strategy. The current graph can list missing evidence; it cannot perform that analysis.

### 53. What are the current deployment limits?

The review interface is a single-process loopback server. Sessions live in memory, are cookie-isolated and capped at 128; restart clears them. There is no production authentication, durable session store, multi-tenant authorization or high-availability design.

### 54. What is required for reproducibility?

Use the exact source revision, Python lock, frozen CPI database, original captured raw sources and hashes, model digest and inference settings when rerunning live tests. Saved traces support offline explanation without inference. Reacquiring newer data does not reproduce the original snapshot.

### 55. What is the project’s originality claim?

Axiom does not claim to invent CPI formulas, CEGIS or knowledge graphs. Its engineering contribution is a bounded integration of native statistical scope, source-backed replay, human-reviewed applicability rules, qualified semantic context and run-scoped claim verification. The empirical reliability and maintenance-effort benefits still require broader validation.

### 56. What must be settled before the final submission?

Reviewers should agree the independent factual acceptance population, ground truth, supported coverage metric, safe handling criteria and required scope confirmation. Then the accepted protocol must be frozen and run without tuning. Any remaining failures should narrow the final claim; they must not be hidden behind development replay scores.
