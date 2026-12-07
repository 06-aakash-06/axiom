# Phase 4 integration audit

| Check | Finding and action |
|---|---|
| Phase 3 proposal submission | Inspected the driver and submission gate. The driver removes the fixture ID, origin and oracle before supplying the case to the model. Deterministic diagnosis and proposal validation use the public case. The matching diagnosis is derived by the deterministic adjudicator from the fixture metadata and numerical tests. It is not read from the scorer. The gate still requires agreement with that adjudicator and evidence that the repair was compared, so the live result measures recovery under that gate. |
| Scope labels | Phase 3 supervised development uses labelled applicability fixtures. Some controlled inputs include constructed structural flags and a verified-alternate signal. They are experimental inputs. Phase 4 runtime derives the dimensional, period and publication-basis guards from selected records. The benchmark passes only the question string to the planner. |
| Approval | Current verification checks the active rule, namespace, version and review event. Pending rules cannot activate calculations. Historical verification reopens the pinned approval or restore event in the same ledger chain. |
| Numerical evidence | Replay reselects rows, cross-checks raw API or PDF source records, checks required document digests, and recalculates with independent rational arithmetic. New records pin the SQLite digest. Phase 3 evidence remains readable with the original schema checks. |
| Citations | Quantitative claims carry source identifiers, URLs, JSON row offsets or archived PDF table/page references and statuses. The precision claim also cites the linking methodology. The oil graph includes the captured RBI and PPAC documents and identifies missing evidence. |
| Isolation | Kept the December 4 database, Phase 2 and Phase 3 artifacts and operational ledger. All new demonstrated approvals occur in a temporary sandbox. Controlled tampering checks are labelled separately from official observations. |

The Phase 3 3/10 Qwen and 10/10 deterministic repair scores remain on record. Phase 4 moves model assistance to bounded language investigation. The runtime structural guards are shared by execution and replay. The verifier separately reselects source records and independently computes results. Shared contracts can still contain shared mistakes.

Source code for the audit includes [the experiment driver](../../scripts/phase3/agents.py), [the investigator](../../src/axiom/investigate.py), [the metadata contract](../../src/axiom/contracts.py) and [the verifier](../../src/axiom/verifier.py).
