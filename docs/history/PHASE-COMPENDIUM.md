# Axiom development history and evidence map

This compact history summarizes the research and engineering sequence. It does not replace the original receipts, protocols, failures or branch snapshots. Every linked immutable commit keeps the complete source tree and its original documents recoverable. Current explanations live in [`docs/release/`](../release/START-HERE.md); the larger `docs/phase*` and `artifacts/phase*` trees are the historical research archive, not the everyday learning sequence.

## 1. Source feasibility and economic data foundation

**Objective.** Determine which official Indian economic data could support a useful analyst workflow, inspect the MoSPI CPI catalog and identify answerable questions.

**Implemented.** Source inventory, capture and provenance manifests; CPI schema and data dictionary; data quality and historical-vintage notes; a preliminary economic ontology and question-answerability inventory.

**Method and result.** Static source audits, captured public endpoints and defined vertical-slice candidates. This produced a credible CPI fact path, while linked-back and historical release details remained bounded by source editions and known upstream gaps.

**Retained / superseded.** Source pins, catalogue, manifests, data dictionary, provenance practices and the CPI scope model remain foundational. Broad exploratory plans were superseded by the compact factual reviewer path.

**Evidence.** `docs/01_mospi_infrastructure.md` through `docs/10_discovery_summary.md`; `docs/phase2/`; source data policy in `docs/repository-data.md`. The original assignment extraction is preserved separately at `docs/phase5/03_assignment_requirement_audit.md` and in the owner workspace audit. These early phase records were preserved together at `08d177733bd68bbceb2965aa7141aff16bc03321`. The original PDF is absent from the final workspace.

## 2. Phase 2: algorithm and ontology study

**Objective.** Explore how a semantic layer could identify useful relationships across economic datasets and how to evaluate relationship discovery.

**Implemented.** Bounded relationship candidates, an early ontology overlay, methodology and holdout locks, selector stress tests, RDF projection checks and model traces.

**Method and result.** Frozen splits and rule-oriented experiments established inspectable artifacts and surfaced scope and selection risks. The work was exploratory; no result justified ungoverned publication or broad autonomous discovery.

**Retained / rejected.** Retained scope-first design, frozen evaluation artifacts and typed evidence. General-purpose or weakly supported semantic joins were not promoted as facts.

**Evidence.** `artifacts/phase2/` plus `docs/phase2/01_related_work.md` through `07_executive_summary.md`. Phase 2 sources remain in the immutable base history inherited by the final release.

## 3. Phase 3: agent pilot and review workflow

**Objective.** Test whether an agent could inspect native concepts, propose a typed relation and route a claim through review.

**Implemented.** Agent pilot versions, proposal and scope artifacts, policy locks, applicability methods, weight stress tests and a vertical-slice review workflow.

**Method and result.** Bounded local-model calls were evaluated with explicit scope criteria. The pilot demonstrated tool use and surfaced proposal-format, evidence-completeness and semantic-interpretation failures. A validly shaped claim was not treated as sufficient evidence.

**Retained / superseded.** Typed proposals, explicit roles and human review survived. Pilot scores and APIs were superseded by later contracts and remain historical only.

**Evidence.** `artifacts/phase3/`; `docs/phase3/01_phase2_audit.md` through `07_executive_summary.md`.

## 4. Phase 4: deterministic planning and evidence-aware investigation

**Objective.** Integrate retrieval, planning, evidence claims, impact analysis and a local user interface.

**Implemented.** Deterministic planner, publication/review sandbox, claim receipts, holdout benchmark, impact-analysis path and local UI.

**Method and result.** Frozen CPI questions and negative controls checked scope binding, answer replay and whether a proposed explanation exceeded available evidence. The work improved reproducibility, but sandbox approvals remained simulations and mechanism traversal did not become causal estimation.

**Retained / rejected.** The deterministic fact path, source binding, verifier and evidence receipts remain. Sandbox review is not production human approval; mechanism output is a research lead.

**Evidence.** `artifacts/phase4/`; `docs/phase4/01_integration_audit.md` through `06_executive_summary.md`; immutable phase source commit in the inherited base history.

## 5. Phase 5: investigation framing and study materials

**Objective.** Audit assignment fit, test multi-step investigation, clarify originality and prepare independent evaluation and reviewer access.

**Implemented.** Agentic-investigation traces, assignment audit, technical design review, study guide, code walkthrough and evaluation protocol.

**Method and result.** Question-level reviews exposed the gap between fetching correct facts and proving that an explanation is supported. The assignment audit selected the semantic layer as the main target, with retrieval and platform infrastructure as supporting layers.

**Retained / superseded.** The audit's scope distinctions and reviewer-first setup remain. Repeated guides and pitch preparation have been compressed into the current release docs and owner learning sequence; original files remain in immutable history.

**Evidence.** `docs/phase5/01_checkpoint_and_integrity.md` through `11_independent_evaluation_protocol.md`; legacy counterparts are available at the complete-slice base commit `cfd274275cb4f128bc1f7c781703c603ef871f46`.

## 6. Phase 6: model behavior, source verification and product integration

**Objective.** Harden factual retrieval and extend from single answers to evidence-backed investigation.

**Implemented.** Phase 6B factual proposal and verifier changes; 6B.1 and 6B.2 frozen evaluations; 6C evidence collection; 6D semantic relationships; 6E adaptive investigation; 6F bounded live demonstrations.

**Method and result.** Separate model proposal from deterministic request reconciliation and independent answer verification. Held-out and adversarial cases preserved blocked/error outcomes. Later live traces showed that schema-valid proposals could still misread source meaning or choose incorrect scope.

**Retained / rejected.** Typed facts, exact scope, source receipts, result-dependent checks and explicit negative cases remain. Small model runs do not prove independent quality or broad generalization.

**Evidence.** `artifacts/phase6b/`, `phase6b1/`, `phase6b1_holdout/`, `phase6b2/`, `phase6b2_confirmation/`, `phase6b_holdout/`, `phase6c/`, `phase6d/`, `phase6e/`, and `phase6f/`. The 6B holdout result was preserved at `e6bdcb46f7b7bff8f2957b849cb43e3c4ed91e1c`; the Phase 6A research archive was preserved at `08d177733bd68bbceb2965aa7141aff16bc03321`. Their per-phase protocols and logs remain the source of exact historical denominators.

## 7. Phase 7 and 7A: model selection and constrained execution

**Objective.** Compare local candidates, establish an inference budget and probe tool-using investigation without paid or hosted services.

**Implemented.** Hardware and provider inventory, candidate shortlist, staged model runs, scoring audits, failed-attempt records, zero-cost controls and an executive handover.

**Method and result.** Local submissions and scoring exposed both model and scoring defects. One Stage A scoring version contained a bug and was explicitly audited; failed attempts and corrections were retained. Later stage outcomes were case-specific and did not justify a general model ranking.

**Retained / rejected.** Pinned local model receipts, bounded call budgets, separate scoring audits and negative results remain. Hosted evaluation and model downloads were not part of final release execution.

**Evidence.** `artifacts/phase7/` (including all stage results, score audits, attempts and provider notes) and `artifacts/phase7a/EXECUTIVE_HANDOVER.md`; publication-status handover `a5d0a67606f32c23c178d9b183eaf85485975bcf`.

## 8. Phase 8A: frozen reviewer workflow and walkthroughs

**Objective.** Make the prototype reproducible and easier to evaluate without conflating replay with inference.

**Implemented.** Freeze receipt, evidence index, demo runbook, evaluation summary, technical Q&A and multiple walkthroughs with agent-workflow diagrams.

**Method and result.** A reviewer-facing path separated compact public replay from fuller local captures. Recorded demonstrations were marked as recordings, not live inference.

**Retained / superseded.** Runbook and provenance distinctions remain. Repeated technical Q&A and tutorial material are consolidated in the eight-document owner curriculum.

**Evidence.** `artifacts/phase8a/`, especially `FREEZE_RECEIPT.md`, `EVIDENCE_INDEX.md`, `DEMO_RUNBOOK.md` and `MASTER_TECHNICAL_HANDOVER.md`; consolidated freeze commit `52dea62c3e8e1dcfcec8c853d05ff92e5dc1a0df`.

## 9. Phase 9: platform integration and semantic experiments

**Objective.** Extend the research platform with semantic construction, discovery, bidirectional comparison, integration and a local/hosted runtime assessment.

**Implemented.** Phase 9B economic catalogues; 9C semantic representation and recovery; 9D proposal binding and discovery design; 9E integration audits; 9G concurrent/hosted diagnostics and 9G.2 model qualification; 9G.3 economic-discovery survey.

**Method and result.** Frozen claims, source snapshots, model receipts and branch handovers recorded both successful structures and failures. The 9G.3 survey projected 2,161 terms, sampled 62, qualified 112, attempted 24 and independently replayed 12/12 displayed results; endpoint diversity rose from 14 to 22, while the cross-source evaluated-pair count remained one. Hosted qualification was a bounded diagnostic, not a production dependency. Autonomous construction remained unreliable; no new semantic publication was authorized. A later semantic-completion gate passed 0/3 construction verdicts and published no edge.

**Retained / rejected.** Evidence contracts, source binding, local model receipts and preserved failures remain. The semantic-completion application changes were excluded from the final integrated product; its 0/3 gate result remains evidence.

**Evidence.** Exact heads: Phase 9B `0d92bb62ae6c51921a040999ec45e2310a9e9bbf`; 9C.2 `247c485c6fcea858a9379e0b2feb2b1f10e95151`; 9D.1 `4f35a2cb58692dbef6d5e332b1a4ca1cd464cb96`; 9D.2B `9c734e47da1e0778d462ff14458445343adecffb`; 9E `6c49154f07a79b4a87602600c46ddbc07d56bed8`; 9G integration `261bb2bdc860564d9616112ac87ea408b72cd07a`; 9G.2 hosted `5883be3af7bdc16cce8388336f18da096d7e64ff`; 9G.3 `e4276a53ca5e744c505a41da134b7cd7b8639cec`. Per-phase manifests, receipts and handovers are under `artifacts/phase9*`.

## 10. Phase 10 and frozen independent acceptance

**Objective.** Turn the integrated system into a clean reviewer release and verify that new deterministic work did not regress protected cases.

**Implemented.** Strict compact setup, endpoint comparison, 40-case frozen acceptance protocol, economic mechanisms, persistent investigation memory, concurrent typed tasks and release checks.

**Method and result.** The original frozen score stayed at 28 pass, 8 blocked, 1 not executed and 1 not applicable. Supplementary production-route receipts checked descriptive statistics, a previous-month follow-up, independent concurrent reads, valid aggregation and retained partial failure. These supplementary passes did not rewrite frozen case statuses. A strict schema release-gate attempt failed and was documented in `artifacts/phase10/`.

**Retained / superseded.** The definitive technical product and compact reviewer route were preserved. The later UI redesign, matched graph study and complete investigation were verified descendants and did not rewrite the frozen benchmark.

**Evidence.** Product baseline `c016bfc4ca3a3f1d9a826fd63aa7a812df2c39b4`; definitive technical release `b80fa6d9cb43de6c8269e415c2ad85d2da1491f8`; protected fallback `4c72ba51b7d30f7170703e2fd87c2bf9c41f3271`; frozen benchmark `995f971ebd7a16137a8554ea55bbec3d0ed99643`. Current acceptance evidence is `artifacts/independent_acceptance/`.

## 11. UI redesign and matched graph-utility experiment

**Objective.** Improve research workflow clarity and measure whether an existing reviewed relationship could change a downstream attribution decision.

**Implemented.** The Swiss-inspired research workstation UI on `38bf6a1c3be77152407246d70be9a8f1ff52cc7b`; a matched one-case study at `f61ac2c6192037f525086fd7c2479f9b2dbc6f13`.

**Method and result.** The graph-available model selected the reviewed publisher path and attributed PPAC's publisher role. The matched public-evidence model did not. Both obtained the same city observation, misread the sign change and stopped before Transport accounting. The result is one case, without independent scoring or repeat evidence.

**Retained / rejected.** The UI and the exact one-case result are retained. The result does not establish graph utility across tasks or model superiority.

**Evidence.** UI commit `38bf6a1c3be77152407246d70be9a8f1ff52cc7b`; matched experiment `f61ac2c6192037f525086fd7c2479f9b2dbc6f13`; exact traces in `artifacts/final-agentic-workflow/` and branch history.

## 12. Complete targeted agentic slice

**Objective.** Evaluate one full evidence-driven investigation with a controller that prevents premature completion and with an approved graph path available.

**Implemented and observed.** The saved live run selected the optional reviewed CPI Petrol to PPAC Petrol path; verified six references; retrieved Chennai Petrol at ₹107.77/litre on 5 November 2026; replayed the WPI/CPI association and its sign reversal; let the model choose Transport accounting; and satisfied all ten case obligations. The negative control withheld city-day substitution and causal attribution.

**Method and limits.** This was a targeted repeated case selected with prior results in hand, scored by the implementer, with no held-out cases. It is not a second matched comparison. The model did not establish exact CPI input lineage, a Petrol item contribution or an event-specific freight effect.

**Retained / rejected.** The controller, tools, live receipt and model-free replay commands remain. No graph writes or approvals were added. The frozen baseline remains unchanged; the compact scanner's F03 policy failure remains separately reported.

**Evidence.** Protocol and receipts were committed at complete-slice result `5d0b08945b2d2f8186a22bf4393153eee00e5ca0` and release head `cfd274275cb4f128bc1f7c781703c603ef871f46`. Replay with `python -m scripts.complete_agentic_slice regression` and `python -m scripts.complete_agentic_slice show` after dependency setup.

## Documentation consolidation

The pre-consolidation review inventoried 172 Markdown files under `docs/` and `artifacts/`; the current count is 165 after removing seven superseded submission-facing handovers. A byte-identical content scan found no exact duplicates; the main problem was repeated explanations and outdated entry points. The current everyday reading set is ten docs: the root README, eight `docs/release/` guides and this history compendium. The seven removed files under `artifacts/submission/` remain recoverable from immutable complete-slice base commit `cfd274275cb4f128bc1f7c781703c603ef871f46`. Machine-readable receipts, protocols, manifests, tests and the phase archive remain in place. Generated TeX auxiliaries were removed after rebuilding the final PDFs.

The authoritative sequence is: start/reviewer setup → architecture → economics → semantics → agents/tools → evaluation → investigation walkthrough → presentation. The historical compendium is a synthesis, not a concatenation; exact phase receipts and earlier handovers remain available at their recorded commits and artifact paths.

## Current archive map

- Current authoritative reading set: `docs/release/`.
- Chronology and immutable phase evidence: this compendium, `docs/phase*`, `artifacts/phase*`, and the named release-branch commits.
- Machine-readable receipts, fixtures, protocols and manifests: retained under `artifacts/` and `tests/`.
- Private databases, graph stores, model weights, raw restricted inputs and local credentials: excluded from Git and retained only in their protected locations.
- The owner's separate Recovery workspace contains local path and archive inventories. Those files can disclose local paths and are never part of the public repository.
