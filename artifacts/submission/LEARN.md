# Learn Axiom from scratch

Follow this order before the pitch. Work through each practical exercise, then explain the result without referring to the screen.

## 1. Understand the economic quantities · 15 minutes

Start with the [four-pair table](Axiom-Evaluation-Report.pdf). “Index 110.05” means a level on the 2024=100 scale. “6.09% YoY” is the published annual rate, a comparison with October of the prior year. “Provisional” identifies the release vintage. “All India Combined General” identifies geography, population grouping and basket level. None of those words is interchangeable.

Use the setup and find All India October. Change one dimension mentally to Tamil Nadu and explain why a valid answer changes to 111.01 / 7.29%. Explain why you cannot subtract 6.09 from 110.05 as if both figures had the same unit.

## 2. Follow one exact fact from UI to source · 20 minutes

Read `factual.py` alongside `data.py`. Trace the structured query through Plan, registry, scoped lookup, verified observation and renderer. Inspect the capture hash, row or PDF locator, release identity and operand record. Then locate the archived fallback in `scripts/compact_reviewer.py`.

Practice answering: “If the current API changes, what evidence can you still prove?” Answer with the archive value, its exact release, and the reported API coverage.

## 3. Build the semantic mental model · 20 minutes

A **term** represents a publisher’s concept or category. A **binding** connects it to an exact series and capture. An **observation** is the value at a period in that scope. **Evidence** makes the lookup reviewable. A **claim** proposes a relationship and specifies its authority. A **graph version** records which reviewed claim versions are published. Examine these in `semantic_contracts.py`.

Draw MoSPI CPI Petrol, PPAC Petrol and Chennai PPAC daily retail price. Label the first edge publisher sourcing. Label the second node’s measurement scope. Explain why a shared commodity label fails as a join rule. Contrast with the paddy draft: Kalady monthly price in INR/quintal and Alappuzha crop-year tonnes. Paddy remains a draft.

## 4. Explain the agent roles and stopping rules · 20 minutes

Read the Explorer and Reader code listed in the [handover](TECHNICAL.md). Reconstruct the sequence: present a bounded candidate menu, choose a tool, return evidence, check scope, retry within a recorded budget or abstain. Guided mode starts from operator-selected scope. Autonomous mode chooses from candidate pairs. Adaptive mode consumes a verified result before choosing the next action. The Reader has a distinct compact graph and public-source context.

Recall three failures from memory: unsupported CPI input exclusion, missing pinned DES data, and a live reader choosing the same public tool. They respectively illustrate evidence authority, operational verification, and lack of incremental usefulness.

## 5. Work the numbers · 20 minutes

For a made-up level series 100, 110, 121, the two monthly changes are both 10%. A constant change series is unsuitable for Pearson computation. For a real result, inspect the vegetable pair’s r=0.135 and alternate pairing’s r=0.373. Ask why the deterministic policy’s r=0.435 sensitivity is useful. It shows the result reacts to one influential month. It supplies no significance estimate.

Explain a positive lag in words. Explain why exact-matched index changes may be numerically compared even when two index levels come from different publishers. Decomposition replays a scoped identity and arithmetic. It does not prove an economic causal mechanism. Read the methods section of the [technical handover](TECHNICAL.md) before rehearsing.

## 6. Reproduce the strongest evidence · 15 minutes

Run `scripts/compact_reviewer.sh`. Open the output from the historical fuel replay and point to the graph IDs, recorded review digest, path and verified price. Tell the sequence: flawed original → separately identified successor → genuine owner approval → one new version → replayed action → same public lookup in both live arms. Be able to explain how a model-free path can work while an independent live reader does not choose it.

## 7. Rehearse · 30 minutes

Run the [ten-minute pitch and Q&A](PITCH.md). Time the switch from live compact check to recorded experiments. Make a short list of your personal implementation, design and validation contributions. State it in your own wording and disclose AI assistance. Verify that every number on your final slide is sourced, has a unit and belongs to the revision you name.
