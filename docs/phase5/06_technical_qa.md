# 06 Technical interview question bank

All 43 questions from the Phase 5A brief, grounded strictly in the implemented repository, test suites, and experimental artifacts.

---

## A. Project identity, problem, and originality

### 1. What exactly is Axiom?
- **Spoken:** Axiom is a semantic statistical intelligence engine over India's official CPI data that couples applicability-aware rules, human-reviewed versioning, typed retrieval, and independent raw-source verification.
- **Technical:** It links five modules (`src/discovery/`, `src/axiom/`): a bounded expression/applicability discovery engine, a hash-chained JSONL rule registry, a typed read-only SQLite + PDF adapter, a capability-aware investigation planner, and an exact rational-arithmetic verifier with claim impact tracking.
- **Evidence:** `src/axiom/platform.py`, `src/axiom/local_ui.py`, `35/35` passing tests.

### 2. What real problem does it solve?
- **Spoken:** An AI can retrieve 100% authentic government numbers and still draw statistically invalid conclusions—by mixing bases, conflating CFPI with Food & Beverages, ignoring provisional revisions, or applying wrong rounding assumptions.
- **Technical:** Standard RAG and SQL chatbots check syntax or surface numbers, not statistical admissibility (base year, series precision, partition closure, vintage alignment, causal vs accounting distinction).
- **Evidence:** `CPI38`–`CPI41` traps, `boundary_test()` in `src/discovery/ontology.py`, `weight_stress.py` (`24/24` uniform-scaling control).

### 3. Why is this a semantic-layer project?
- **Spoken:** Because the core failure mode isn't missing data—it's missing executable meaning: which series, weights, precision contracts, and operations can legally be combined.
- **Technical:** Track B (Semantic Layer) governs concepts (`category`), typed operations (`Plan`, `TOOLS`), applicability `Policy` predicates, official evidence links, and review versions; Track C (Retrieval) is driven by what the semantic layer currently permits.
- **Qualifications:** Track A is limited to the frozen Phase 1 CPI ingestion pipeline (`scripts/acquire.py`, `prepare.py`).

### 4. Why did you choose CPI?
- **Spoken:** CPI has rich official metadata, a 358-item COICOP hierarchy with 23,208 weights, provisional-to-final revisions, a linked historical series (`Back`), and an official API + MCP server to benchmark against.
- **Technical:** This allowed testing real semantic hazards—especially `0.01` vs `0.1` index precision between `Current` and `Back`, `CFPI` (`8.94%`) vs Division `01` (`8.51%`), and August `4.82% → 4.83%` revisions—on `1,514,120` official rows.

### 5. What is genuinely original?
- **Spoken:** Not the formulas or CEGIS themselves—those are established. Our contribution is adapting counterexample-guided applicability repair and raw-source rational replay into a governed operational semantic layer where approved rules immediately gate retrieval and trigger impact revalidation.
- **Technical:** See `04_originality_and_limitations.md`. Separates formula discovery (already documented in MoSPI §4.6) from discovering *where* a rule breaks (series precision, guard violations) and maintaining claim lineage across rule/publication changes.
- **Qualifications:** Tied an informed static baseline on accuracy; production human-effort savings remain unmeasured.
- **Follow-up:** *Why didn't you pitch formula discovery?* Because Phase 2 showed MoSPI methodology already defines both CPI formulas (`2/2` recovered by schema+methodology with zero labels).

### 6. Why not use MoSPI's existing MCP server directly?
- **Spoken:** MoSPI's official MCP (`v2.3.0`) is great for read-only indicator discovery and single-page queries, but our Phase 1 probe showed it rejects `viz_req` (needed for complete weighted partitions), lacks typed compatibility/precision guards, lacks revision/impact tracking, and performs no calculation verification.
- **Technical:** Documented in `docs/08_existing_systems_and_gap_analysis.md` and `data/raw/infrastructure/mcp_live/`. Axiom sits *above* the official data semantics rather than replacing MoSPI's API.

### 7. Why not manually define statistical rules?
- **Spoken:** You still must enforce source-defined rules (like weight closure), but manual rules assume you already know every dataset quirk in advance—like linked Back indices printed to `0.1` instead of `0.01`.
- **Technical:** When a new series or release contradicts an existing assumption, Axiom's discovery loop isolates the failing stratum, tests candidate repairs (`precision_by_series` vs `exclude_stratum` vs missing guard), and stages an evidence-backed proposal for human review.
- **Qualifications:** On the 450-case frozen cohort, learned repair (`240/240`, `210/210`) tied an informed static policy (`240/240`, `210/210`).
- **Follow-up:** *When does manual still win?* Whenever a property is invariant under arithmetic scaling (e.g., doubling all weights), empirical fit alone drops the guard, so source constraints remain mandatory.

---

## B. Discovery, counterexamples, and applicability

### 8. How does counterexample-driven discovery work?
- **Spoken:** Axiom evaluates active candidates against observations using rounding intervals; any observation whose published value falls outside the interval falsifies the candidate and drives refinement or scope repair.
- **Technical:** In Phase 2 (`src/discovery/search.py:race`), `assess()` checks interval overlap `[low - target_half, high + target_half]`. In Phase 3 (`src/axiom/scope.py:learn`), misclassified cases trigger `candidates()` to propose adding a missing `GUARD` or changing `precision="series"`, ranked by minimizing `3 * false_accepts + incorrect_abstentions`.

### 9. How are candidate rules generated?
- **Spoken:** From a small, human-curated, strongly typed grammar—never arbitrary Python or SQL.
- **Technical:** `src/discovery/grammar.py:generate()` enumerates 4 temporal modes (`difference`, `relative`, `current_denominator`, `symmetric`) × 7 lags `(1,2,3,4,6,9,12)` × 4 scales `(1,50,100,200)` in 3 tiers, and 7 hierarchy reductions (`sum`, `mean`, `min`, `max`, `weighted_sum`, `weighted_mean`, `weighted_square`). `expressions.py:infer()` type-checks `scalar`, `vector`, and `boolean` shapes.

### 10. How do you prevent overfitting?
- **Spoken:** Complexity-ordered tiers, blocked temporal-and-geographic splits locked by SHA-256 before search, and preferring parsimony (`predicate_count`) plus source constraints over ad-hoc exclusions.
- **Technical:** Phase 2 splits (`fixtures.py`) hold out later months (`2026-08..10`) and states (`26..37`). Phase 3 `rank()` penalizes false accepts `3×` and breaks ties by fewer predicates and preferring `precision="series"` over dropping valid strata.

### 11. What is the difference between discovery and validation?
- **Spoken:** Discovery inspects a budgeted sample of development cases (or residuals) to select/repair a candidate; validation freezes that candidate and tests it once on held-out, disjoint data and independent methodology checks.
- **Technical:** `search.py:race()` freezes `answer.candidate` (`freeze_selection` event) before `validate()` touches `test` fixtures. Similarly `scope.py:learn()` runs on `scope_discovery.json` and is frozen (`policy_lock.json`) before scoring `scope_evaluation.json`.

### 12. Why does targeted selection not outperform random on the primary tasks?
- **Spoken:** Because wrong CPI formulas (like wrong lags or unweighted means) fail on *almost every* row, so even 3 random examples falsify all distractors immediately.
- **Technical:** Both `targeted` and `random` achieved `40/40` recovery with `~3.00` revealed labels (`0.05s` vs `0.03s`). Targeted selection did extra input-only prediction probes (`57.60` per run) for virtually identical singleton speed (`1.20` vs `1.30` steps).

### 13. What does the synthetic rare-counterexample result establish?
- **Spoken:** It is a controlled proof-of-concept showing that *if* informative counterexamples are rare (6 out of 240 rows) and labels are expensive, probing operand-level disagreement (`select()`) recovers the rule `39/40` times vs `9/40` for random.
- **Technical:** `scripts/phase2/selector_stress.py` + `artifacts/phase2/selector_stress.json`. It does **not** prove a real-world advantage on primary CPI formulas.

### 14. How was the linked-history precision issue discovered?
- **Spoken:** When we ran the Phase 2 `0.01`-precision `Current` YoY rule against the 108 linked `Back` observations (`2013–2024`), 74 of 108 failed the rounding envelope—e.g., January 2022 published `6.01%` vs `[6.063%, 6.088%]`.
- **Technical:** `src/discovery/ontology.py:boundary_test()` flagged `outside_rounding` exclusively on `series="Back"`. Inspecting `data/raw/cpi/back/` showed linked indices are printed to **1 decimal place** (`87.3`, `82.3`), whereas `Current` indices are printed to **2 decimal places**.

### 15. Why did changing precision resolve the contradiction?
- **Spoken:** With `0.1`-printed indices, each index has a rounding half-width of `±0.05` instead of `±0.005`. Propagating `±0.05` through `100 × (I_t / I_{t-12} - 1)` widens the valid reconciliation envelope for Jan 2022 to `[5.950213%, 6.200608%]`, which contains `6.01%` without changing the formula or published numbers.
- **Technical:** Exact interval math in `verifier.py:independently_calculate()` (line 99–102) and `scope.py:interval()` (line 54–58): `lo = 100*(a - b - 2h)/(b + h)`, `hi = 100*(a - b + 2h)/(b - h)`.

### 16. Why can numerical fit be misleading?
- **Spoken:** Two completely wrong inputs or broken partitions can accidentally yield a plausible number.
- **Technical:** Four ways in CPI: (1) uniform weight scaling gives the exact same weighted mean; (2) Group `01.1` Food (`8.94%`) numerically equals CFPI (`8.94%`) in Oct 2026 despite different scopes; (3) comparing `Current` and `Back` or two base years can look numeric; (4) swapping Tamil Nadu and All India index rows in `yoy` still computes a finite rate if `contracts.metadata()` is bypassed.

### 17. Explain the uniform weight-scaling counterexample.
- **Spoken:** If you double every division's expenditure weight, `Σ(2w_i I_i) / Σ(2w_i)` cancels the `2` and matches the parent index to the penny—so numerical fit alone cannot detect corrupted weights!
- **Technical:** `scripts/phase3/weight_stress.py` multiplied child weights by `2`. The primary learner had dropped `require_weights` because single-weight faults already failed numerically. Only enforcing explicit weight closure (`abs(sum(weights) - parent_weight) <= 1e-9`) rejected all `24/24` scaled faults (`artifacts/phase3/weight_stress.json`).

---

## C. Ontology, knowledge graph, and evolution

### 18. How is the ontology structured?
- **Spoken:** As a lightweight separation between numerical observations in SQLite and versioned semantic contracts in JSON/RDF-projection: concepts, COICOP hierarchy, typed operations, applicability predicates, precision contracts, source evidence, and review lineage.
- **Technical:** `docs/ontology.json` (Phase 1 schema), `artifacts/phase2/ontology_overlay.json` (+ `.ttl` RDF projection), `artifacts/phase3/proposals.json`, and `src/axiom/graph.py:rule_graph()`.

### 19. Is your ontology genuinely self-evolving?
- **Spoken:** It is **semi-autonomous / human-gated**, not self-approving: Axiom detects contradictions, diagnoses repairs, and stages versioned proposals automatically, but a human OS-owner must approve any active change.
- **Technical:** `scope.learn()` generates proposals, `Registry.stage()` writes `pending` entries, and `Registry.resolve()` refuses unapproved rules unless `--experimental` is explicitly requested (`cli.py:26`).

### 20. How does human approval work?
- **Spoken:** Via the CLI (`cli.py review` then `decide approve/reject/restore --confirm DIGEST --note "..."`), which checks OS account ownership, file permissions (`0600`), and the exact SHA-256 of the staged proposal, appending a hash-chained event.
- **Technical:** `src/axiom/registry.py` lines 61–152. Sandbox demos use `--sandbox` (`namespace="sandbox"`) and cannot mix with the operational ledger (`.axiom/reviews.jsonl`).

### 21. What happens when two rules conflict?
- **Spoken:** Only one rule version can be active per operation (`yoy`, `contribution`, `comparison`) at a time in `Registry.read()` (`active[spec["operation"]] = (key, event_hash)`), and explicit `approve` or `restore` transitions supersede the prior active version cleanly.
- **Technical:** There is no silent multi-rule conflict resolution or arbitrary OWL reasoner—supersession is explicit, versioned, and linear in the append-only ledger.

### 22. How does an approved rule change retrieval?
- **Spoken:** Immediately and deterministically: `capabilities.describe()` reads `Registry.resolve()`, `runtime.execute_plan()` applies the active rule's `policy` (e.g., `exclude` or `precision`), and `verifier.py` rejects any claim computed under an inactive rule in `current` mode.
- **Technical:** Demonstrated in `test_reviewed_linked_rule_and_restore_change_runtime`: under `@2`, Back YoY abstains; approving `@3` enables it; restoring `@2` blocks new Back YoY calculations again.

### 23. What is the knowledge graph used for?
- **Spoken:** Three concrete jobs—not decoration: (1) COICOP category ancestry (`concept`), (2) rule-to-evidence-to-counterexample lineage (`rule_graph`), and (3) oil-to-CPI causal mechanism traversal with explicit gap collection (`traverse`), plus reverse claim-dependency indexing (`ClaimStore.reverse()`).

### 24. Why SQLite instead of Neo4j?
- **Spoken:** `1,514,120` CPI rows are dense, structured, relational time-series with exact integer arithmetic (`index_centi`) and partition joins. SQLite handles that in `278 MB` with zero daemon overhead, while lightweight in-memory graph traversal (`graph.py`, `impact.py`) covers all ontology/lineage hops in milliseconds.
- **Qualifications:** Multi-dataset cross-agency joins across 10+ institutions might eventually justify a dedicated graph store, but Neo4j adds operational complexity for zero measured gain here.

---

## D. Agentic AI, models, and planning

### 25. What makes this system AI-first?
- **Spoken:** Not wrapping a prompt around SQL—rather, building an AI-native semantic contract (`capabilities.py`, `contracts.py`, `verifier.py`) so any agent (deterministic or LLM) discovers what is statistically legal, recovers from blocked tools, attaches verifiable evidence, and knows when to abstain.

### 26. What makes the model-driven investigation genuinely agentic?
- **Spoken:** In Phase 3 (`investigate.py`) and Phase 5A (`investigate_exp.py`), the model observes live tool outputs/failures step-by-step within a bounded budget and chooses the next tool or repair based on intermediate evidence—protected by schema enums and a verifier that blocks invalid proposals.
- **Qualifications:** In Phase 4 (`planner.py`), the lexical `understand()` parser pre-builds the candidate parameter menu, so the LLM only chooses *which* tool/clarify/abstain action to take. In Phase 5A, we tested full multi-step argument selection as well.

### 27. Why did LLMs underperform?
- **Spoken:** Tested local 3B–8B models (`Llama 3.2 3B`, `Qwen 2.5 7B`, `Llama 3.1 8B`) failed on exact statistical precision, multi-constraint diagnosis (`3/10` in Phase 3), and multi-step parameter binding in Phase 5A (frequently omitting non-enum fields like `geography` or `period`, repeating calls, and misattributing All India numbers to state objectives).
- **Technical:** See Phase 2 (`0/16` formulas), Phase 3 (`agent_runs_v3.json`), Phase 4 (`holdout-*.json`), and Phase 5A (`02_agentic_investigation_experiment.md`).

### 28. Why use deterministic planning?
- **Spoken:** Because on our evaluated tasks it is faster (`1.54s` vs `4.5–7.0s` on holdout; `0.03s` vs `36s` in discovery), `$0` inference cost, reproducible, and more accurate (`7/10` answered, `0` errors on holdout; `10/10` on repair diagnosis).

### 29. What does the model contribute?
- **Spoken:** In our architecture, local models serve as an *optional* bounded tool-routing or report-synthesis layer—useful for testing graceful failure/recovery and open-ended narrative framing—while never acting as an unverified source of numbers or statistical rules.

### 30. How do you justify model selection?
- **Spoken:** By task decomposition and empirical ablation: deterministic code owns arithmetic, interval checks, and compatibility validation; small local Ollama models (`3B–8B`, `$0` API cost, local privacy) were benchmarked fairly against deterministic baselines and **retained only as optional**, because empirical scores did not justify making an LLM mandatory on the critical path.

---

## E. Verification, revisions, and causal boundaries

### 31. How does the verifier establish correctness?
- **Spoken:** Independent end-to-end replay: it never trusts the runtime's numbers or metadata—it re-queries SQLite, verifies SHA-256 hashes of raw `.json.gz`/PDF files, parses raw source rows (`raw_check`), checks the active or historical approval event, and recomputes the answer using exact Python `Fraction` arithmetic.
- **Technical:** `src/axiom/verifier.py:verify_record()` (L114–177) and `verify_composition()` (L180–226).

### 32. Can an answer be numerically verified but semantically wrong?
- **Spoken:** Yes! That is a central insight of Axiom: (1) `verify_record()` verifies that an arithmetic claim matches its *stated* operands and rule, so if an agent retrieves All India `6.09%` and writes in prose "Kerala inflation was 6.09%" (as happened in Phase 5A), the underlying `C1` claim is verified even though the prose attribution is wrong! (2) Even inside `compute()`, uniform weight scaling passes raw arithmetic unless `require_weights` closure is checked; and (3) a verified `1.20` pp TN–All India decomposition is an accounting identity, not a causal proof.

### 33. What happens when government statistics are revised?
- **Spoken:** As-issued editions (`provisional` and `final`) are stored separately in `release_observation` with `published_on` dates and PDF page citations. Revision queries compare the exact editions (e.g., Aug `4.82% → 4.83%`), while `impact()` revalidates `follow_latest` tracking claims without altering `historical_claim_preserved` records.

### 34. Explain historical replay versus current validity.
- **Spoken:** `mode="historical"` verifies a claim under the *pinned approval event, snapshot digest, and raw files* that existed when it was created—so a Jan 2022 Back claim produced under V3 still verifies historically after V2 is restored. `mode="current"` checks against the *currently active* rule—so that same claim is flagged `no_longer_supported` after rollback.

### 35. How are dependencies between claims and rules maintained?
- **Spoken:** `src/axiom/impact.py:ClaimStore` stores content-addressed investigations (`claims.jsonl` with SHA-256 IDs) and builds an inverted index (`reverse()`) mapping `rule:...`, `approval:...`, `publication_family:...`, `snapshot:...`, `concept:...`, and `document:...` edges to `(investigation_id, claim_id)` pairs.

### 36. What does the causal graph establish?
- **Spoken:** Only that official RBI and PPAC documents describe a plausible **mechanism chain** (`crude_oil → domestic_fuel → transport_cost → headline_inflation`), while explicitly listing **7 missing empirical requirements** that block any point causal estimate (`estimate: None`).

### 37. Why can you not estimate the causal contribution of crude oil?
- **Spoken:** Because the available data lack aligned INR landed crude exposure, a household pump-price panel, tax/excise/subsidy policy controls, a continuous national road-freight cost series, route fuel weights, lagged retail-transmission models, and an econometric identification/confounder strategy (`src/axiom/graph.py:14–19`).

---

## F. Generalization, scope, and project reflection

### 38. How would this generalise to GDP, WPI or IIP?
- **Spoken:** The governance core—`Registry`, `ClaimStore`, `impact()`, `verify_record()`, `Scope Policy`, and `capabilities.py`—is dataset-agnostic in pattern, requiring a new `data.py`/`contracts.py` adapter per agency schema (e.g., fiscal quarters for NAS/GDP, base 2011-12 weights for WPI/IIP, distinct API filter namespaces).
- **Qualifications:** Generalization beyond CPI has **not** yet been implemented or tested (`04_originality_and_limitations.md`).

### 39. What is currently unsupported?
- **Spoken:** Cross-dataset joins (WPI/IIP/GDP/PPAC), city/district CPI, base 2010/2012-to-2024 cross-base bridging (except official national Back General), MoM price-change operations in `Plan`, rural-urban index rollup queries, release-calendar QA, future forecasting, and unconstrained NL parsing.

### 40. What would you build next if given three months?
- **Spoken:** (1) Onboard WPI and IIP adapters with explicit CPI–WPI crosswalks to test multi-dataset generalization and measure maintenance effort; (2) upgrade `understand()` with a structured semantic parser evaluated on a large independently authored blind benchmark; (3) add automated versioned snapshot ingestion for post-Dec-14 releases; (4) multi-user signed review authentication.

### 41. What would you remove if given only two days?
- **Spoken:** Drop the live LLM planner comparisons and web UI (`local_ui.py`), and keep only the frozen SQLite snapshot, `scope.py` counterexample repair, the CLI human-review ledger (`cli.py`), deterministic `platform.py` investigation + `verify`, and `impact.py` revision/rule replay.

### 42. How can a reviewer reproduce the system?
- **Spoken:** Using Python 3.13.11, Poppler `pdftotext`, `requirements.lock` (8 packages), and the frozen Dec 4 data snapshot (~160 MB compressed). In a clean isolated test in `/tmp`, setup + 35 tests + UI smoke test ran in `26.73s` offline with no models or API keys required.
- **Qualifications:** Data is `.gitignore`d (395 MB uncompressed), and Windows requires WSL2/Docker due to POSIX `fcntl`/`pwd` file locks (`07_reviewer_accessibility.md`).

### 43. How much of the project was implemented with AI assistance?
- **Spoken:** AI coding assistants were used extensively across Phases 1–5 for code scaffolding, test writing, experiment orchestration, and documentation, while I owned the research direction, track/scope pivots (shifting from formula discovery to applicability repair), data integrity checks, live validation, and independent audit/defense of every claim.
- **Disclosure:** Per assignment rules, AI assistance is explicitly disclosed.
