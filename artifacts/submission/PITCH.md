# Ten-minute pitch and technical Q&A

Use the 8-slide [pitch deck](Axiom-Pitch.pdf). Prepare the compact command before screen sharing. The video is a 2:54 fallback for earlier product behavior; it does not show the new statistical study or orchestration. Do not enter live model or review commands during the pitch.

| Time | Slide | Spoken point and evidence |
| --- | --- | --- |
| 0:00–1:00 | 1. The boundary problem | CPI Petrol is a monthly index; PPAC Chennai is a daily pump price. Similar labels do not establish shared scope or source lineage. Axiom keeps publisher terms and exact bindings attached to evidence. |
| 1:00–2:10 | 2. A result a reviewer can replay | Run `scripts/compact_reviewer.sh`. Show All India General October: provisional index 110.05, YoY 6.09%; contrast final September 109.49, 5.54%. Point to hashes and official release evidence. |
| 2:10–3:20 | 3. Evidence and human approval | Show the recorded fuel relationship replay. Explain that a model can propose evidence or a relationship, deterministic checks bound the scope, and a person approved the publisher-level sourcing claim. State that exact CPI input lineage remains open. |
| 3:20–4:35 | 4. A quantitative check with a null-like result | Show the captured national WPI/CPI petrol study: 21 monthly changes, r=+0.0454; after leaving out selected June 2026, r=−0.0325. The sign changes near zero. This descriptive association does not identify a pass-through effect. |
| 4:35–5:45 | 5. Accounting and mechanism evidence | Transport CPI YoY rose 0.8374 pp; the current-index term is +0.1880 pp and prior-year-base term +0.6494 pp. Show documented direct and indirect channels, missing freight evidence, and why the decomposition is not a petrol contribution or causal estimate. |
| 5:45–7:00 | 6. Historical sensitivity | Show the separate retrospective Back-series CPI screen: 0/36 primary flags, 3/36 under calendar-month sensitivity (April 2020, September 2020, May 2021). Explain the rule dependence and why this is not a prediction. |
| 7:00–8:15 | 7. Persistent and concurrent work | Recorded CLI receipts show an October fact followed by a deterministic previous-month answer, a clarification when geography changes, overlapping read-only tasks, verified aggregation, and one retained task failure. No product model calls, graph writes or speedup claim. |
| 8:15–10:00 | 8. What passed and what remains open | State the frozen score 28/40 pass, 8 blocked, 1 not executed, 1 not applicable. N07 remains blocked by an inactive reviewed rule. I01, G03 and H03 remain unresolved. Name the protected fallback commit and disclose AI assistance. |

## Demonstration fallback

The current recording shows the older compact factual workflow, recorded fuel-edge/PPAC replay and historical product experiments. It predates integration. Do not present it as showing the integrated economic-mechanism CLI, persistent session or concurrent task batch. See [DEMO.md](DEMO.md) for the measured content boundary and file hash.

## Five-minute Q&A rehearsal

- **Does r=0.045 prove there is no effect?** No. It is a weak contemporaneous association over 21 changes. The window does not test every lag, nonlinear or common-shock explanation.
- **Did petrol add 0.8374 points to Transport inflation?** The number is the Transport division’s rate change. Its verified arithmetic separates current-index and comparison-base terms. It does not allocate a petrol contribution.
- **What caused the 2020 sensitivity flags?** The screen identifies months for review. It has no causal label or calibrated forecast. Collection/imputation changes and economic changes need separate evidence.
- **What does the approval prove?** A human approved a narrow publisher-level source relationship. The replay verifies exported identities and the downstream public PPAC observation. It does not reconstruct the private review event, reviewer identity, or exact CPI input lineage.
- **Was the model better than a deterministic policy?** No such conclusion was established. The two adaptive questions were small, historical and confounded by a missing capture in one case. The matched live Reader showed no incremental action or accuracy.
- **Is the concurrent investigation an agent swarm?** No. It runs deterministic typed read-only tasks concurrently. It verifies inputs and results, preserves a partial failure and aggregates valid dependencies. There is no parallel model reasoning and no demonstrated speed advantage.
- **Why is N07 blocked when you calculated a difference?** The adapter calculated a different-scope, same-month geographic contrast. Frozen N07 is a same-geography period comparison governed by an inactive reviewed rule. No approval was created.
- **What does “28 passes” mean?** Those are directly observed outcomes in this frozen small acceptance benchmark. They do not establish universal correctness or semantic accuracy; blocked and unexecuted cases remain visible.

**Disclosure to say aloud:** “AI coding assistance supported implementation, testing, evaluation runs and submission preparation. Recorded Explorer and Reader calls are Axiom product behavior. The scoped fuel correction received human approval.”
