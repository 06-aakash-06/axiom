# Phase 6B.1 architecture and diagnosis

## What the code was doing

The Phase 6B holdout exposed failures before retrieval. The old factual resolver treated every model-supplied field as a quoted span and rejected the entire proposal if any span was invented. The same path treated an operation or measure mismatch as a terminal error even when the wording independently specified published inflation, an index, or MoM. It also let a model-populated slot veto an independently recognized entity from another dimension. H04, H05, H08, H11, H12, H15 and H16 exercised these paths. Exact label membership omitted ordinary tomato plurals and the eggplant synonym in H02 and H06.

The old session stored the last verified scope and answer. H18's rejected Rural request left that scope unchanged, but also left no indication of an attempted override. H19 inherited Combined and retrieved a genuine Combined observation. The source and arithmetic verifier correctly validated 111.24 for the accepted Combined plan. The accepted plan was semantically wrong for the conversation, where the expected Bihar Rural rice CPI was 111.18.

The inspected source path runs from the loopback Qwen adapter in `src/discovery/model.py` through `src/axiom/factual.py`, `data.py`, `runtime.py`, and `verifier.py`. The CPI catalogue and hierarchy codes come from the same pinned SQLite database as the older planner. The Phase 2 ontology overlay remains a research artefact for rule applicability, including category/vintage relationships. Phase 6B.1 reuses the authoritative catalogue and leaves the rule-discovery overlay and approval flow intact. The CLI and loopback HTTP UI continue to use the same factual entry point and session class.

## Request lifecycle and ownership

| Owner | Responsibility |
| --- | --- |
| Local Qwen 2.5 | Propose typed intent, identify spans including unknown names, select an operation for a comparative formulation when the direction is grounded, and interpret questions with the verified scope and current pending context supplied. The output schema carries no numbers or executable queries. |
| Semantic layer | Normalize labels and resolve exact catalogue candidates within dimensions. Reconcile explicit meaning, apply defaults only to omitted fields, derive the MoM baseline, and carry forward or block pending intent. Record discarded unsupported spans, statistical corrections, and the origin of each field. |
| Deterministic runtime | Retrieve the accepted CPI series and exact period/sector/category/geography. Use the pinned current snapshot by default or replay the selected supported final/provisional archive for a single lookup. Calculate over the verified operands. |
| Verification | Before retrieval, compare the plan against explicit evidence and the applicable verified or pending scope. For every operand, bind the typed plan and preserve the existing source replay. For the displayed calculation, check operand order and units and independently recompute from centi-values using rational arithmetic. |

There is one typed local model call per ordinary turn. An invented default or baseline span is removed individually and logged. Clear explicit semantics can repair the proposal immediately. The final plan records explicit, inherited, inherited-pending, defaulted, derived, absent or model-interpreted origins where applicable. Clarifications carry the unresolved field and preserve the original proposal and reasons. Malformed or unavailable model output fails closed. No second-call repair loop was necessary for the exposed regression. Additional model calls would need a controlled comparison on unresolved cases before they could justify their cost or any change in risk.

## Statistical and catalogue contracts

- A CPI index uses the published 2024-base index and index-point units. Explicit inflation, YoY, and annual CPI rate select the published year-on-year rate in percent. A bare CPI lookup selects the index under the documented defaults.
- Two-period difference subtracts the comparison observation from the reference. Comparing indices produces index points and comparing rates produces percentage points. A clear `from … to …` expression takes the destination as reference. Directionally ambiguous dates prompt for clarification.
- MoM is the index percent change relative to the immediately preceding calendar month. A named baseline must agree with adjacency. January crosses to December of the prior year. Underspecified rate, unit, and date combinations are held for clarification.
- National Geography, Combined sector, General category and the pinned Current CPI snapshot are defaults. Exact category labels and stable catalogue codes distinguish hierarchy levels. For example, the label “Clothing materials” spans three codes, so lookup by that unqualified label is ambiguous. A small explicit alias table maps eggplant and aubergine to catalogue Brinjal, and conservative item pluralization adds attested catalogue candidates. Cross-geography enquiries and unresolved entity names never license a substitute.
- A named final or provisional edition selects as-issued source evidence for a one-period lookup. Historical cutoffs and as-issued edition comparisons fall outside this contract. No fallback from an unavailable edition to a snapshot observation is allowed.

## Conversation state

The last successful scope and verified evidence stay together. Pending intent separately holds known attempted overrides and the fields that require clarification. An invalid sector does not clear a previously verified answer, and a date-only follow-up cannot use that answer's contradicted sector. A valid sector correction can reuse the pending date. A known scope change can survive a retrieval failure while it awaits a valid replacement date. A self-contained request starts a fresh context, and failure of a fresh request cannot pick up an unrelated scope from an older answer. “Never mind” discards pending intent and keeps the last verified result. CLI `/reset` and the UI reset button clear both. UI cookies isolate sessions.

The explicit constraint detector is conservative and only covers its documented lexical and catalogue forms. The checker audits recognized constraints and context binding. It cannot prove alignment for every paraphrase or for an explicit constraint the system fails to recognize. In particular, colliding labels, multi-clause negation, atypical period notation, and informal comparison language require fresh evaluation. The Phase 6A handover identifies city/state scope and commodity/grade mismatches that a future integration will need to make explicit. This phase is restricted to the factual CPI workflow.
