# Proposed semantic system

All diagrams describe Phase 9C.2 and later extensions identified in context. Phase 9B supplies the source authority and Phase 6D–8A supply the current graph and application paths.

## From Layer A to Layer B

```mermaid
flowchart LR
  A["Layer A · existing catalogue and pinned captures"] --> P["Deterministic source projection"]
  P --> I["Term index, metadata and exact native bindings"]
  I --> X["Bounded semantic exploration"]
  X --> L["Proposal and decision ledger"]
  P --> G["Shared Axiom ontology and graph"]
  L -->|"Reviewed semantic projection"| G
  L -->|"Explicit draft view"| G
  G --> C["Native graph read view · 9C.2"]
  G --> D["Typed relationship candidates · 9D"]
  A --> F["Existing factual and investigation evidence paths"]
```

### Identities and projection

- A source term represents the publisher's category, table row, fuel kind or product code. Use `term:<hash(dataset, code_namespace, native_code)>` with adapter-supplied code namespaces. Verify CPI and WPI taxonomy/base namespace, agricultural table and panel namespaces, and DES exact code semantics in fixtures. Never infer a shared namespace across distinct classifications. Group repeated centre, geography and population scopes under the source term for model work. Retain each grade, brand and variety as encoded and track descriptor variants using capture-bound fields. A missing official parent becomes a code-only placeholder with a gap. Source taxonomies use their own declared semantics.
- A series node uses `economic-series:<EconomicSeries.id>`. Catalogue discovery pins a manifest of `dataset → capture_id`. The same series ID across captures supports history of evidence, while the pinned descriptor and observation IDs distinguish captures. Native edition belongs to series identity. As-issued publication edition, when selectable, is an evidence selector. Same-name centres in different districts are different geographies. Exact `Geography.key` keys geography nodes and known path prefixes. Containment does not authorize geographic aggregation.
- A capture-specific link joins term to series. The exact descriptor and coverage are fetched lazily by `(dataset, series_id, capture_id)`. `EconomicCatalogue.series` has no ID filter today, and `resolve` can be ambiguous. Add an exact reader with post-decode ID and capture-membership verification. CPI and PPAC may initially derive descriptors from verified adapter selectors registered by projection and recheck computed IDs. Catalogue, rather than any graph node, supplies measurements.
- A semantic concept has an immutable opaque ID and versioned definition, facet and scope. Mint deterministically from its first accepted creation claim, with run-local handles for draft concepts. Canonical semantic IDs survive relabeling. Equivalent-to decisions link concepts or map a source term to a concept within scope. They never coalesce native identity or auto-join observations.
- Preserve old `series_id(Request)`, `GraphQuery`, `CatalogueGraph` and legacy validation through their existing profile. Add typed native references to `Ontology` and a native query profile to `SemanticGraph`. A bridge record maps a legacy request descriptor to an exact native series for a specified capture and purpose. Check dataset, code, type of measurement, base, edition, full geography, unit, population, frequency, calendar and derivation, with any legacy-implicit choices declared and tested. Reverse legacy evidence bindings require successful round-trip resolution for the relevant period and source alignment. Preserve the request period and edition in evidence references, outside the legacy graph key. WPI or DES legacy evidence drawn from different captures stays capture-specific even when descriptors match. When scope or capture is ambiguous, coexist with an unresolved bridge and withhold substitution. CPI Current/Back and PPAC daily/derived monthly are explicit test cases.
- Import curated legacy nodes and edges with provenance under their existing IDs. Keep their current behavior in the default traversal. Native query opens the same graph vocabulary and projection service with a versioned catalogue view, including explicitly bridged legacy graph edges. A separate SQLite ledger is a build substrate for this view. It does not serve a second semantic query API.

### Graph data model

```mermaid
erDiagram
  SOURCE_TERM ||--o{ SERIES_BINDING : identifies
  NATIVE_SERIES ||--o{ SERIES_BINDING : retains
  SOURCE_CAPTURE ||--o{ SERIES_BINDING : pins
  NATIVE_SERIES }o--|| GEOGRAPHY : locates
  NATIVE_SERIES }o--|| MEASURE : defines
  NATIVE_SERIES }o--|| UNIT : expresses
  CLAIM ||--o{ CLAIM_EVIDENCE : cites
  EVIDENCE ||--o{ CLAIM_EVIDENCE : supports
  SOURCE_CAPTURE ||--o{ EVIDENCE : anchors
  CLAIM ||--o{ DECISION : receives
  CLAIM ||--o{ OBLIGATION : carries
  GRAPH_VERSION ||--o{ GRAPH_EDGE : projects
  CLAIM |o--o{ GRAPH_EDGE : justifies
  GRAPH_NODE ||--o{ GRAPH_EDGE : from
  GRAPH_NODE ||--o{ GRAPH_EDGE : to
```

Datasets and publishers remain graph nodes. A series also carries statistical facet references for population, calendar, aggregation, units and their bases. `GRAPH_NODE` covers term, concept, dataset, series, geography, unit, measure and existing node kinds. An observation or verified statistic is an evidence handle or specialised result node, loaded on demand. A gap is a structured obligation finding with a reason and affected claims. Source metadata cards and structural edges are versioned with the capture manifest.

| Predicate or record | Endpoints and semantics |
| --- | --- |
| `CLASSIFIED_UNDER`, existing `COMPONENT_OF` | Child → parent inside a publisher scheme. Keep CPI component semantics. Publisher path closure is for browsing. Weights and composition rules require their own provenance. Reject hierarchy cycles. |
| Existing `LOCATED_IN` | Series → geography or child geography → parent; directed. Geographic ancestor closure is allowed only for geography containment. Scope equality still requires the exact native path. |
| `HAS_NATIVE_SERIES`, `HAS_UNIT`, existing `HAS_MEASURE`, `AVAILABLE_FROM`, `HAS_COVERAGE`, `MARKET_STAGE` | Directed, non-transitive descriptive edges. Add stage only if sourced. Available-from pairs retain allowed series/dataset/publisher types. Publisher metadata defines a structural qualifier before a model can reason over it. |
| Existing `IS_A`, plus proposed `VARIANT_OF`, `BRANDED_VARIANT_OF` | Concept or source-term facet → broader concept, directed and acyclic within applicable scope. Only reviewed semantic `IS_A` supports scoped ancestor closure. Variants grant no automatic equivalence, measure inheritance or substitutability. |
| `DENOTES`, `ALTERNATE_LABEL_FOR` | Source term → concept and source-attributed label → concept respectively. Directed, scoped and non-transitive. One active exact denotation per term and overlapping scope unless an explicit ambiguity record withholds all exact denotations. Keep legacy `MEASURED_BY` and `CONTEXTUAL_EVIDENCE_FOR` as separately qualified directed mappings. |
| `SEMANTIC_EQUIVALENT`, `RELATED_TO`, `DISTINCT_FROM` | Symmetric, non-transitive in traversal, canonical ordering of endpoints. Scope-compatible reviewed equivalence supports semantic lookup only. An accepted distinctness constraint prevents contradictory equivalence for the same overlapping scope, including indirect equivalence paths. No propagation from relatedness. |
| Existing `POTENTIALLY_INFLUENCES` and mechanism claim | Directional economic hypothesis with prerequisites, rival explanation, gaps and falsifier. Non-transitive. Reviewed plausibility stays a hypothesis. Paths are candidate pathways, each hop retains its own obligations, and any cycles are traversal-bounded. |
| Association result | 9D or demo verifier record pointing to exact operands, alignment, window, transformation, result and result digest. Contemporaneous association is symmetric, lagged comparison has ordered operands and a signed lag. Both are non-transitive. A separate verified result can support or contradict a hypothesis without promoting it to cause. |
| `CONTRADICTS`, `SUPERSEDES` | Relationships between claims or evidence assessments. Contradiction is symmetric and scoped. Supersession points new → old within a claim lineage, is version-monotonic and acyclic. Neither implies a native-series rewrite. |

Reject unknown endpoints, self-links, invalid scope intersections, duplicates within a projection, incompatible accepted mappings, ungrounded relations and cycles in hierarchies. Validate scope intersections conservatively when dimensions are unknown. Preserve conflicting model proposals in the ledger and keep incompatible active assertions out of the graph. Legacy `Edge.id` collapses equal triples. Keep it for existing views. Native projected edge IDs include canonical triple, scope digest and projection class. Multiple supporting or competing claims link by ID. Draft exploration can display alternatives as claim records behind a status filter. Default native traversal follows sourced structure and reviewed semantic edges, with explicit hypothesis and draft controls. Bound depth to 8 and require a node and edge cap, returning truncation and continuation. Never inherit measurement mappings or mechanism authority through a publisher aggregate.

## Orchestration and agent contracts

```mermaid
flowchart LR
  S["Explicit run spec"] --> Q["Coordinator · frontier and budget"]
  Q --> X["Explorer · choose action and draft"]
  X --> V["Typed action and evidence checks"]
  V --> T["Catalogue and graph reads"]
  T --> Q
  V --> J["Adjudicator · challenge or abstain"]
  J -->|"Targeted evidence request"| Q
  J --> H["Deterministic validation and review queue"]
  H --> U["Trusted human decision"]
```

| Contract | Semantic Explorer | Semantic Adjudicator |
| --- | --- | --- |
| Purpose and dependencies | Expand a pinned structural neighbourhood and propose concepts, mappings and mechanisms. Needs a run manifest, initial frontier and typed catalogue tools. | Challenge the proposal after static validation. Needs proposal scope, deterministically assembled evidence packet, missing obligations and access to the same bounded read tools. |
| Input context | Seed term or chosen worklist, cards and short tool history, scoped graph summary, known gaps and remaining budget. | Blinded packet without proposer identity/confidence, comprising the typed claim, evidence, rival context and policy. Use a fresh call even with the same model. |
| Model decisions | Select search channel and evidence to inspect, alternate concept or explanatory mechanism, claim specificity, revision, abstention and next useful question. May suggest a different family or a bridge term. | Identify ambiguity, an incompatible sibling, missing definitions, or best next counterexample. Suggest content changes through a returned verdict and concrete obligation. Semantic validation is advisory. |
| Deterministic responsibilities | Coordinator selects initial fair frontier, enforces argument schema, access, permissions, deduplication and budgets, checks all evidence and derives scope and source grain. | Coordinator checks verdict references and typed obligation outcomes, enforces graph rules and routes to human review. Model verdict never overrides a blocked obligation. |
| Tools and outputs | `discover_terms`, `inspect_term`, `find_counterexample`, `read_neighbourhood`, `list_bindings`, `qualify_scope`. Outputs tagged actions, draft claims, revised claims, abstention with reason, and unresolved questions. | Same read tool union with smaller per-claim budget. Outputs `supported | revise | unresolved | reject` recommendation with evidence handles, rival, obligation outcomes and one optional tool request. |
| State and authority | Run-scoped handles, append-only checkpoints, bounded context. Proposes new concepts and edges using staged handles only. | Separate transient prompt context. Decisions and evidence references persist. Can judge treatment of evidence, with no publication, source writes, human powers or numeric claims. |
| Termination and recovery | Per batch stop on explicit completion, repeated action, no new evidence, missing capture, or call/tool/time cap. Retry one schema/transport failure if budget allows. Persist partial outcomes and remaining frontier. | One adjudication call per group, an optional targeted evidence request, and one reconsideration within budget. Never auto-close a dispute. Send unresolved claims with evidence gaps to review. |
| Evaluation | Measure supported discovery, exploration recovery, action validity, new evidence use and yield on unseen families. | Blindly compare correct abstention, unsafe merge prevention and supported recall versus no adjudication and fixed retrieval. Report shared-model correlated failures. |

### Typed interfaces

Use immutable Python records and strict schema-validated tagged JSON. Reject unknown object keys, cross-run handles, excess sizes, unoffered actions and invalid enums. Use string IDs and immutable versions. Status and authority come from the application. A model cannot supply its own evidence digest, source URL, series ID or review status.

| Tool signature | Deterministic result and limits |
| --- | --- |
| `discover_terms(seed_or_query, channels, cursor?, limit)` | At most 12 cards per call with ranked source-term handles, channels tried and stable continuation; normalize for retrieval only. |
| `inspect_term(term_handles[1..4], fields[1..8])` | Pinned metadata fields, literal vs inferred tags and evidence handles. For unverified snippets expose a gap. Bound source field length, with digest and locator of the full literal. |
| `find_counterexample(term_handles[2..4], facet, cursor?)` | Up to six sibling/namespace/grade/scope contrasts, ranked deterministically. No returned examples means searched-and-empty under logged bounds. |
| `read_neighbourhood(root, edge_classes, depth, limit)` | Scoped graph slice, accepted/structural by default. Depth ≤ 2 and ≤ 30 nodes per tool call. |
| `list_bindings(term, typed_scope, cursor?)` | Up to 12 exact native series handles and full grain. Scoped summary first. No value lookup. |
| `qualify_scope(left_binding, right_binding, window?, profile)` | Exact geography, temporal intersection, eligibility and qualifier record, provenance and gaps. Profile comes from a fixed enum. Bounded metadata and coverage retrieval. |

`RunSpec` carries mode (`targeted | survey`), seeds/family selection, capture manifest, policy/index/schema versions and budget. `ProposalDraft` has subject/predicate/object, typed scope, short rationale, cited handles, obligation identifiers, rival interpretations, gap notes and optional parent draft for revision. `Claim` binds a draft to a stable semantic signature (canonical triple + scope) and a digest of the normalized payload and pinned evidence. `EvidenceRef` has dataset, capture, authority type, artifact digest, field/row locator, literal digest and optional series/period/edition. `Scope` has exact geography keys, populations, source term keys/schemes, measure/calendar definitions and optional native period interval. Unrestricted, unknown and not applicable are distinct. `ToolResult` includes action handle, dependencies, result handles, structured errors and truncation. `RunResult` includes versions, run state, per-stage coverage, terminal reasons and canonical proposal and evaluation counts.

Each predicate declares its obligations in a versioned policy table. For `DENOTES` and `SEMANTIC_EQUIVALENT`, require defensible definitions on both sides, compatible product and scope facets, and an explicit check of the strongest identified distinction. Grade, brand, parent/item and market stage are relevant where the proposal claims agreement on them. For hierarchy, require a source taxonomy path or a reviewed broader/narrower definition, with a cycle check. For a directed mechanism, require distinct endpoints, a rationale tied to source constructs, one competing explanation and a falsifiable observation or missing input. Only relationship-specific obligations apply. Store each obligation as `satisfied | contradicted | missing | not_applicable` with supporting or opposing handles. Contradiction blocks promotion of the exact claim. Missing required evidence leaves it unresolved. The model may propose a weaker claim with a new digest.

Resume a run using its pinned index and policy. Reserve an adjudication call before spending the remaining exploration budget. If a budget ends before adjudication, save drafts as unadjudicated. A tool error uses `unavailable_capture | invalid_scope | unknown_handle | ambiguous | limit | stale | invalid_output | provider_failure`, with a short detail and retryability. Changing the manifest creates a new linked run.

Read source text as inert data with separate prompt delimiters, size caps and no executable path to network, shell or workspace mutation. Use a run scope to resolve the allowlist of source handles. Source evidence acquisition follows pinned local manifests. CPI/PPAC use their own evidence authorities because `capture_artifacts` excludes them. Complementary manifests carry source artifacts, including WPI catalogue dependencies. A summary derived by Axiom is tagged projection, cites its inputs and does not turn inference into publisher text.

## Qualification and future statistical work

Return six independent fields. A model may propose a relationship for review with gaps in any field.

| Field | Owner and effect |
| --- | --- |
| Semantic equivalence | Scoped reviewed relationship or unresolved. No inference from a shared label. |
| Raw-level comparability | `economic_qualification.assess` with pinned descriptors and reviewed explicit identity where applicable. Preserve differences and unknowns. |
| Temporal overlap | `intersection` supplies native calendar/frequency overlap independently of geography equality. Record exact scope relation separately. |
| Descriptive eligibility | Explicit profile over series and captures for a specified transformation and calendar alignment. State matched periods, gaps, excluded vintage and scope caveats. |
| Mechanism plausibility | Adjudicated hypothesis and obligations. E.g. timing, grade, market stage, processing linkage and quantity evidence. |
| Causal evidence | `not_assessed` or `insufficient` in 9C.2. Future verified analysis and human policy must establish identification, confounding treatment and scope before publishing causation. |

Day-one descriptive profile uses same exact geography, compatible native monthly calendar, a fixed contiguous comparison window, verified operands, and separate first percentage changes on positive levels. No missing-period bridging or silent zero filling. Proposed guard of at least 24 paired changes for the demo profile, with an explicit exploratory label. Verify publication policy per operand, report unknown vintage separately and disclose it if policy permits descriptive use. An unknown price denominator fails this demo profile because stable measurement is unestablished. Distinct raw and oil products can qualify under it even when direct levels are barred. State versus centre, annual versus monthly, and index versus price retain separate reasons. A future profile can compare aligned index and price growth with qualified context. Annual crop observations are context for a monthly mechanism, without interpolating them.

9D receives a versioned `RelationshipCandidate` with `claim_ids`, exact `bindings[]`, capture IDs, calendar and frequency, analysis window/overlap, eligible profiles, metadata caveats, alternatives, obligations and question. A candidate may be a pair or a set with named operand roles. Store selected transformations, lag direction, windows, statistic, missingness and multiple-testing family on the later analysis spec, not on a timeless semantic edge. Future analysis results are immutable, signed by deterministic provenance and independently replayable from bound observations. Support rolling stability, positive and negative association, anomalous movement, conditional or multivariate relationships and threshold investigation without upgrading claim authority. Build registered 9D analysis tools and catalogue-backed investigation qualification under a separate contract. Layer C may later offer these tools from explicit graph-produced obligations while preserving its confirmed request, allowed action and independent result binding.

## Publication and evolution

```mermaid
stateDiagram-v2
  [*] --> Draft
  Draft --> Invalid: deterministic block
  Draft --> Checked: validity and provenance pass
  Checked --> Unresolved: missing evidence or disagreement
  Unresolved --> Draft: new revision and evidence
  Checked --> InReview: advisory verdict recorded
  InReview --> Rejected: trusted human decision
  InReview --> Published: qualified and accepted by human
  Published --> Recheck: dependency changes
  Recheck --> Published: verified revalidation
  Recheck --> Superseded: replacement or withdrawal
```

Structural assertions use official metadata plus deterministic checks. In the lifecycle, `Published` for a mechanism means reviewed and displayable as a hypothesis, never a causal fact. Earlier versions remain readable and the latest view marks affected claims pending revalidation. Keep separate machine validity, advisory verdict, human decision and public assertion class. Support `rejected`, `withdrawn`, `stale`, `unresolved` and `superseded` without destructive edits. Attach approvals to immutable claim digests and restrict them to a trusted operator path. Reject self-approval and verify the expected active graph version before transactional promotion. Assertion evidence and required obligations are checked again against the pinned manifest.

Use an isolated SQLite semantic store for immutable projection manifests, term and scoped binding indexes, runs and events, evidence, claims, dependencies, and graph publication records. Graph snapshots carry a canonical digest of parent version, capture manifest, policy/schema and ordered active edge IDs with their claim digests. Use unique event idempotency keys, single-writer transactional promotion and compare-and-swap for the active pointer. Commit a fully valid projection or none. Save model action, status and receipts before continuing. When interrupted with an unrecorded paid/inference call, log the uncertain attempt and count it in the budget. Replay only completed recorded actions, with explicit live retry. Historical source bytes may be unavailable locally. Surface that state and prevent fresh publication from unavailable evidence.

For refresh, compute structural and descriptor digest differences and track reverse dependencies on fields, native identities, scope and evidence. Rebind identical definitions only after deterministic verification and record the check under the new manifest. Added terms schedule neighbouring exploration. Missing or edited definitions invalidate the affected mapping path and require a new review where the interpretation changes. New observed rows invalidate relevant analysis coverage/results by window, while unchanged semantic metadata can retain active mappings. Human/domain input enters as attributed evidence with authority separate from official metadata. Future same-ID source definition changes need capture-versioned metadata. Until that extension exists, an ingest conflict stays a recorded gap and keeps the previous view.

## Coverage, compute and controls

Index exact folded labels, generic tokens/character n-grams, publisher ancestors and meaningful category/measure facets. Enumerate official roots and unsupervised buckets for uncategorised terms. Cap high-degree posting lists, diversify across channels, and reserve at least 20% of survey slots for sparse or unvisited buckets and cross-channel exploration. Prioritise source coverage, unresolved or high-impact ambiguity and new captures. Let the explorer use follow-up lookups to reach weakly related candidates. Pin candidate ranking, tie breaking, exploration seed and budget. Query full metadata and native scope after shortlisting. Do not remove brand, grade or unit qualifiers from evidence to improve text match.

Record by dataset/family and channel (1) available data and capture IDs, (2) structural terms/expected terms and uncovered namespaces, (3) seeds visited/eligible seeds and candidate pairs emitted, (4) candidates evaluated/queued and distinct model-evaluated claims, (5) accepted, rejected, invalid, unresolved, unreviewed and stale counts. Denominators describe the pinned frontier and the independently annotated pair pool. Use audit samples from below the cutoff and from sparse blocks to estimate misses. The open-world relation count is unknown.

For `S` native descriptors, `T` terms, `L` total indexed tokens, `P` scanned postings and top `k` candidate retention per seed, projection is roughly linear in `S + L` after indexed source acquisition. Sorting and SQL grouping add their own costs. Candidate work is roughly `O(P log k)` using bounded heaps and storage is `O(L + Tk)` if one materialises all retained candidates. With `T ≈ 2,200` as a planning estimate from the pinned inventories, all term pairs are about 2.4 million; retaining 12 neighbours per term bounds directed entries to about 26,400 before deduplication. Native CPI scope alone approaches 138,000 series. Load term skeleton by source metadata and bind exact series on demand. Cache projection by capture and schema, exact descriptors by capture and ID, and tools by canonical arguments and relevant digests. Scope model output cache by model/prompt/schema/manifest and keep evaluation live calls uncached.

Start with 6–12 term cards per prompt, 3–5k input tokens and 0.5–1k reserved output tokens inside an opt-in 8k context, measured with actual runtime counts. An ordinary batch uses initial proposal, optional follow-up, and adjudication. Allow one additional revision, one shared retry and cap at five model calls, 12 tool calls and 120 seconds per batch. A small targeted demo of 2–3 batches therefore reserves 10–15 calls, expecting 6–9. A 12-batch audit permits up to 60 calls and is bounded. These are estimates. Source grouping, metadata provenance extraction, local model loading/token generation and adjudication packet size are likely bottlenecks. Timeouts, context truncation, missing captures, unlinked evidence, repeated actions and exhausted budgets get explicit reasons, partial structural output and a resumable frontier.
