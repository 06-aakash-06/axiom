# Phase 9D.1 — Bidirectional Discovery Handover

## Delivered slice

The first bidirectional discovery slice is implemented on `codex/phase9d1-bidirectional`. It adds a generic semantic frontier and claim-independent coverage candidates alongside the Phase 9C claim path. Model-selected candidates and coverage-only candidates keep exact native series, capture, descriptor digest, profile, and selection lineage. Coverage candidates carry unassessed semantic authority. Running an investigation writes an exploratory result and replay receipt; it does not publish a graph relationship.

The registered `monthly_percent_change_lags_v1` profile freezes exact monthly windows before reading observations, checks geography and calendar alignment, positive levels, vintage policy, missingness and sample size, then computes percentage changes, Pearson correlations at lags -1/0/+1, and half-window stability where supported. It requires at least 24 actual paired changes and caps discovery at 24 candidate pairs and 72 lag tests per topic. The lag convention and adaptive-selection limitation travel with every result. The profile registry remains extensible; this is a first profile, not a platform-wide statistical restriction.

The semantic interface now separates publisher terms, proposed concepts, statistical scopes, source interpretations, domain priors, mechanisms, hypotheses, findings and missing evidence. A local bounded search can retrieve already captured official documents and their hashes and locators. Model proposals remain drafts under human publication control. Post-run hardening distinguishes provider failure from response parse failure, retains token metrics on parse failures, and binds relation proposals to canonical assessment-level concepts. These two hardenings were tested offline and were **not** part of the live M/L execution.

## Retrieval and runtime evidence

The zero-inference R retrieval/authority subgate passed 10/10 assertions. Its projection contains CPI, Kerala market intelligence, Kerala DES, WPI, Kerala agriculture and PPAC. Four local family probes exercised generic source diversity, pagination, relevance and coverage opportunity ranking, native-term identity and candidate authority. The Phase 9A coconut pair was used only as a recall check, excluded from the runtime menu, and never supplied as a ranking seed or model answer. Seven coconut retrieval candidates involving both recall-only terms were excluded. Full R remains partial because there was no reviewer-selected hidden family.

The frozen local run used all 20 permitted Ollama calls: 12 fixed-pair M calls and eight L calls across coconut and rice. There were no retries, hosted calls or model downloads. The primary model was `qwen3:8b-q4_K_M` (digest `500a1f067a9f782620b40bee6f7b0c89e17ae61f686b92c24933e4ca4b2b8b41`); the M comparison model was `qwen2.5:7b-instruct-q4_K_M` (digest `845dbda0ea48ed749caafd9e6037047aa19acfcfd82e704d7ca97d631a0b697e`). Temperature was 0, seed 719, context 8,192 tokens, output ceiling 1,024 tokens and timeout 180 seconds. The exact run was executed at revision `090ffba79d5d346e75d7940c5e6f74d2cf476812`, with freeze digest `9ee87630533f50679b562f5d495daa5de02a87b6a01b95e614c9ae1133279d10`. The private raw ledger is `.axiom/phase9d1/runtime.jsonl`; it is ignored and is not committed.

M is **not an evaluable model-quality comparison**. Both redesigned conditions returned four JSON-prefixed but incomplete responses each; lengths ranged from 3,635–4,699 characters for Qwen3 and 4,094–4,772 for Qwen2.5. The frozen output ceiling was 1,024 tokens. This pattern is consistent with truncation at that ceiling, but the as-run collector lost output-token metrics when JSON parsing raised. The legacy Qwen3 condition passed its legacy parser on two of four cases. The redesigned M conditions therefore cannot be scored as semantic failures or compared fairly; a later evaluation must use a response budget that fits the schemas and retain per-call usage metrics. No call was repeated.

L completed four stages for each family. Both agents selected a candidate, produced a schema-valid pre-outcome hypothesis, received deterministic analysis, requested post-outcome follow-up evidence, and produced a critic response. Coconut selected the same candidate as the deterministic coverage comparator. Rice selected Kerala DES rice varieties Nadan/Rose instead of the comparator’s market-centre Bodhana/Jaya pair, so the model changed the statistical investigation. Four plans were executed, covering three distinct native pairs because the coconut agent and comparator selected the same pair.

All four analysis receipts met the registered sample requirement and replayed successfully. The coconut pair had 47 aligned months and 46 paired changes; lag correlations were approximately 0.255, 0.674 and 0.362 at -1, 0 and +1, with half-window correlations 0.701 and 0.689. Rice Nadan/Rose had 31 aligned months and 30 changes; corresponding correlations were approximately 0.053, 0.384 and 0.097, with half-window correlations 0.331 and 0.356. The rice coverage comparator had 47 aligned months and 46 changes; correlations were approximately -0.282, 0.244 and 0.331, with half-window correlations 0.196 and 0.354. These are exploratory, adaptively selected associations: there are no p-values or multiple-testing correction, and none establishes equivalence or causation.

Each replay recomputed exact transformed operands and Pearson values, and the local catalogue validator confirmed captured-artifact integrity. The data’s edition/vintage remained unknown and was explicitly allowed by the frozen policy. No fresh independent publisher retrieval was performed; “source verified” here means integrity of the pinned local capture, not independent confirmation by the publisher.

## Acceptance gates

| Gate | Result | Evidence and remaining requirement |
|---|---|---|
| **C — semantic intelligence** | **Not passed** | The models formed concepts and mechanisms, requested official-source evidence, and produced critiques. Coconut’s supply-chain mechanism remained unsupported. The rice hypothesis drifted into CPI/PDS claims unrelated to the selected rice series. Both critics marked authority, scope and statistical-language safety false. Coconut’s two semantic proposals were rejected by a compiler contract mismatch; rice produced a draft with missing obligations. The hypotheses did not cite retrieved document handles; the current source-interpretation contract also permits empty citation arrays and needs tightening. No draft was published. Independent human scoring remains unavailable. |
| **D — statistical discovery** | **Passed for this bounded registered profile** | R generated generic candidates without accepted claims; four frozen analyses across coconut and rice replayed and passed local capture-integrity checks. This establishes a first working slice, not broad discovery recall or universal statistical validity. Only two topics and three distinct native pairs were analyzed; a hidden-family reviewer case and independent human review were unavailable. |
| **CD — integrated intelligence** | **Partial; not passed** | The rice selection changed the pair investigated, and post-outcome findings triggered additional local document searches. Neither model materially revised its hypothesis, and neither used document handles in the hypothesis; both critics rejected the proposed framing. The bidirectional action path works, but meaningful evidence-led semantic refinement is not established. |

## Phase 9C preservation audit

| Existing capability | Status |
|---|---|
| Agent-led ontology construction, Semantic Explorer and Adjudicator | Preserved; legacy agent implementation and action schema remain unchanged. |
| Native terms separate from semantic concepts; concept definitions and term mappings | Preserved; new candidate descriptors also expose concept proposal and statistical scope separately. |
| Cross-source semantic relationships, evidence contracts and graph interfaces | Preserved; store/graph additions are additive and investigation records are separate from relationship candidates. |
| Counterexample-directed refinement and capture-aware dependency revalidation | Preserved; existing governance and qualification modules were not replaced. |
| Versioned semantic claims and human-controlled publication | Preserved; model outputs remain drafts, and the new investigation workflow does not publish them. |
| Standard and pairwise exploration strategies and typed legacy tools | Preserved; the legacy eight-action contract remains covered by regression tests. New discovery tools are additive. |
| Existing factual/numerical verification and six-source foundation | Preserved; the one full offline regression passed, and R confirmed all six sources in the pinned projection. |

No Phase 9C capability is reported regressed. Semantic acceptance quality remains **unverified/not passed** under Gate C; passing Gate D does not change that conclusion.

## Verification and reproduction

Executed after the final implementation hardening:

- `.venv313/bin/python -m unittest tests.test_phase9d1_intelligence tests.test_phase9d1_statistics -v` — **11 passed**.
- `.venv313/bin/python -m py_compile scripts/phase9d1/run_experiments.py tests/test_phase9d1_intelligence.py tests/test_phase9d1_statistics.py` — passed.
- `.venv313/bin/python -m unittest discover -s tests -v` — **132 passed in 93.117 seconds**.
- The R gate and M/L run results are retained in the artifacts listed below. The M/L runtime budget is exhausted; the current runner and private ledger refuse another campaign.

Useful commands on the same captured checkout:

```sh
.venv313/bin/python scripts/phase9d1/gate_r.py
.venv313/bin/python -m unittest tests.test_phase9d1_intelligence tests.test_phase9d1_statistics -v
.venv313/bin/python -m unittest discover -s tests -v
```

The frozen M/L command was `.venv313/bin/python scripts/phase9d1/run_experiments.py`; it ran once at the revision above and consumed 20/20 local calls. Reproduction requires the same private `.axiom` captures and frozen inputs. The raw local prompts/responses and source excerpts are not committed, and no second inference run is authorized by this completed budget.

## Handover artifacts and next step

- `retrieval_gate.json` — zero-call R evidence and reviewer limitation.
- `experiment_freeze.json` — public freeze/model/code hashes; frozen input packet remains local-only.
- `model_comparison.jsonl` — all fixed-pair M cases, including failures.
- `agent_traces.jsonl` — sanitized L actions, hypotheses, analysis, refinement, critique and lineage.
- `evaluation_summary.json` — M/L denominators, bounded results and separate C/D/CD decisions.
- `execution_summary.json`, `blind_score_packet.json`, `scoring_rubric.json` — run accounting and later human-scoring materials.

The next implementation step is to improve output-size budgeting and structured-response observability, then obtain independent blind scoring before any new inference campaign. Preserve the completed failures and do not change the default model based on this non-evaluable M comparison. After that, pursue evidence-cited semantic refinement and broader profile-aware combinatorial coverage, then connect the investigation results to the UI. Human experts remain the authority for publishing semantic knowledge.
