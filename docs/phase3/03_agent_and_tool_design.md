# 03 Agent and tool design

The live investigator receives an operation, an anonymous case ID and observed tool results. It chooses the next action from a compact JSON enum and supplies a brief public decision rationale. No private chain-of-thought is requested. The adapter uses the existing provider protocol and local Ollama. The typed tools expose metadata, the candidate rule, pinned methodology, real counterexamples, deterministic comparison, submission for review, and abstention.

The action menu removes repeats and offers submission only after a comparison for that repair. There is an eight-action cap and one retry after an invalid selection. Tool errors are structured, and a separate deterministic guard rejects a proposal lacking valid diagnostic evidence. There is no arbitrary SQL, code execution or registry approval capability. A valid per-case agent proposal is recorded as pending review in its trace. Promoting a general policy requires the separately validated, staged proposal and real human review.

The public question workflow is a deterministic retrieval planner. It resolves supported reference months, scope, category and measure against the read-only service. It selects a typed lookup or approved calculation, attaches the evidence record and verifies it. It requests clarification or abstains on missing editions and incompatible bases. The CLI labels this workflow separately from the live investigator.

We ran a first live pilot with six action slots. It often exhausted the budget after gathering evidence. Simplifying the output fields alone still allowed repeated actions. The final exploratory protocol constrained the emitted enum with the current legal action menu and gave the model up to eight actions. The same case set was reused during protocol testing, so the final live comparison is exploratory.

[Initial live pilot](../../artifacts/phase3/agent_pilot_v1.json) · [Simplified JSON pilot](../../artifacts/phase3/agent_pilot_v2.json) · [Final live actions and results](../../artifacts/phase3/agent_runs_v3.json)
