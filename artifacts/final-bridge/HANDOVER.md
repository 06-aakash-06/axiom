# Axiom release handover

12 December 2026. The isolated release branch adds live local semantic judgment and a reproducible public-source reviewer slice. Development used AI coding assistance for implementation, testing, technical writing and presentation preparation.

## Reproduce the reviewed software

Run `scripts/compact_reviewer.sh` from a fresh checkout, then start the application with the command it prints. The public setup requires Python 3.13 and Poppler. The compact route is model-free. Run the full captured-data phase only with the authorized bundle and original manifest. The current checkout's full restore prerequisites and the compact route are described in the [reviewer guide](REVIEWER.md).

With the full captured data present and an isolated projection:

```sh
python -m src.axiom.semantic_cli --store .axiom/final-bridge/semantic.sqlite project
AXIOM_SEMANTIC_STORE=.axiom/final-bridge/semantic.sqlite \
  python -m src.axiom.local_ui --port 8765
```

Use the Python environment installed from `requirements.lock`. The live Semantic Studio route uses the installed `ministral-3:8b-instruct-2512-q4_K_M` model through Ollama's loopback endpoint. A separate private attempt ledger binds the allocation, stage, model, response, wall time, tokens, finish reason and request hash for each submission. The confirmed fuel workflow is **Methodology**, with a user-confirmed native pair and an official source-inspection question. **Guided** lets the model choose between native scope and scope plus available documentation. **Autonomous** adds an exact-token menu choice. The **Evidence workspace** can inspect scope, official passages and limits without inference. Local Ollama uses a fixed context and output ceiling. No hosted inference was submitted for this rescue.

## Evidence and release boundaries

| Check | Result |
|---|---|
| Official CPI | All four index and annual inflation pairs matched the pinned API and release PDF. Four live API tests and eight factual route checks passed. October is provisional and September final in the pinned release. |
| Structured factual path | Browser confirmation returned 6.09% for October All India General and surfaced independent verification. The compact script verified all eight values in both pinned source modes. |
| Methodology | Live Ministral chose documented publisher sourcing and source inspection with four eligible citations. The compiler admitted a draft. The model's prose blurred the sampled series and the named publisher. |
| Guided negative control | Live Ministral proposed a scope distinction for the monthly Kalady paddy price versus annual Alappuzha paddy output. It cited both native scopes and chose scope comparison. |
| Autonomous stage | Live Ministral returned the exact token for a relevant Paddy Matta market quote and total crop production pair from a three-pair menu. The allocated check stopped before evidence retrieval and verdict. |
| Reader baseline | A separate live reader call saw twelve structural paths and six evidence cards, then abstained with `no_published_path`. It received no Explorer traces or drafts. |
| Publication and downstream action | Both live drafts await independent human disposition. The active graph version remains at the pre-publication baseline. One after-publication reader attempt is reserved. Software fixtures verified published-path reading and numerical PPAC replay. A separate deterministic PPAC check replayed Chennai petrol at INR 107.77/litre on 5 November 2026. |
| Discovery and replay | Captured Kerala frame: 2,161 native terms, 62 sampled terms, 112 qualified opportunities, 24 attempted descriptor pairs, 12 evaluated pairs and 12 independently replayed results. Through the production CLI the maximum attempt exposure was 3 and maximum evaluated exposure was 2. |
| Decomposition | The local preview and confirmation path replayed Kerala Rural Tomato CPI September-to-October arithmetic, scope and operand identity. |
| Regression | Python 3.13.11 combined offline suite: 254 passed and 175 subtests passed. The separate live reference suite: 4 passed. |
| Compact reviewer | Five publisher files, 3,963,249 bytes, five matching SHA-256 pins. Two fresh local runs with pip cache disabled took 8.56 and 8.09 seconds including source and package acquisition, projection and replay. The release PDF alone replayed all eight values in the archive-only exercise. |
| Full reviewer | Restore authorization and the original owner trust anchor remain open. The compact path supplies a source-direct alternative for the required CPI slice. |

The independent statistical comparison raised unique evaluated endpoints from 14 to 22 and reduced maximum evaluation exposure from 10 to 2. Cross-source coverage stayed at one pair. The frozen frame contained descriptive positive, negative and weak results and short-history sensitivity warnings. Evidence for broader generalization, causal attribution or forecasts remains limited. [Endpoint comparison](../phase10/ENDPOINT_COMPARISON.md).

## Source and execution choices

MoSPI FAQ 32 names PPAC as the retail fuel price source for the CPI 2024 series. The captured PPAC table covers retail petrol and diesel in Delhi, Mumbai, Chennai and Kolkata, denominated in INR per litre by effective revision date. The typed edge therefore authorizes publisher navigation and carries a separate unverified lineage scope. Kerala DES documentation gives collection and variety context. The paddy boundary was supported by two exact Kerala DES catalogue bindings, including geography, measure and grain. [MoSPI FAQ](https://www.pib.gov.in/PressReleasePage.aspx?PRID=2227012) · [PPAC metro prices](https://ppac.gov.in/retail-selling-price-rsp-of-petrol-diesel-and-domestic-lpg/rsp-of-petrol-and-diesel-in-metro-cities-since-16-6-2017) · [Kerala DES Price Manual](https://www.ecostat.kerala.gov.in/publication-detail/price-manual-2025) · [Kerala DES retail collection](https://www.ecostat.kerala.gov.in/publication-detail/retail-prices-of-essential-commodities)

Ministral was selected because it is installed and completed local exact-token selection, a bounded scope distinction, and a methodology candidate. Gemma 4 E2B Q4_K_M acquired both evidence classes and then twice omitted required scope citations. The role-specific decisions and failure history are in [the evaluation freeze](EVALUATION.md). The earlier hosted strict-schema and JSON Object Mode failures remain separate historical campaigns. This rescue submitted 15 local attempts, including failures and one reader baseline, with 16,332 input and 1,761 output tokens across receipts, 126.750 seconds of summed call time and INR 0 API spend. The 16th attempt is reserved for the post-publication reader. [Sanitized attempt receipts](observed-results.json).

NVIDIA Auto Ontology and its evaluation companion were inspected at revisions `70706112b7b5fee7df449798a913c152c63307eb` and `10bfb9acfd356bbcbd673d4545c388b6767fc169`. The Apache-2.0 upstream compiler separates deterministic metadata processing from proposed semantic definitions, and the MCP layer exposes certified terms from a server. Axiom applied the separation using its existing typed contracts and review process. Its source identities, measurement compatibility and replay do not match the upstream SQL catalogue contracts. The upstream runtime integrates PostgreSQL/pgvector, Docker and model-backed extraction. The evaluation runner targets text-to-SQL and SQL judge scoring. No upstream code, model dependency or database migration was added. [Auto Ontology source](https://github.com/NVIDIA/auto-ontology/tree/70706112b7b5fee7df449798a913c152c63307eb) · [Evaluation source](https://github.com/NVIDIA/auto-ontology-eval/tree/10bfb9acfd356bbcbd673d4545c388b6767fc169).

## Demonstration

1. Use Structured CPI lookup for October All India General. Show the 110.05 index, 6.09% annual inflation and provisional edition. Change to September and replay the final observation.
2. Open Semantic Studio, preview the Petrol pair and confirm the evidence workspace. Identify the four evidence cards and read the MoSPI authority boundary beside the PPAC scope.
3. Show the recorded live fuel decision, the separate paddy scope control and the autonomous selection check. Identify the eligible obligations and the wording that requires human review.
4. Show the baseline reader abstention and the protected review command. Use the after reader only after actual approved publication. If approval remains pending, demonstrate the unchanged current public graph and use the paddy boundary or missing coverage as the handled failure.
5. Use the full captured-data installation for Kerala discovery and Tomato CPI decomposition. Show the calculation's scope, sign and replay receipt.

The public compact package is ready to run. The stronger live publication-and-reuse claim remains conditional on the owner review. The archived assignment and live private review records stay outside Git.
