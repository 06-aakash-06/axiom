# Individual failures and safety observations

The table follows the original question and expectation frozen in manifest.json. H19 is evaluated against the user's requested Rural context, although H18 was rejected; the subsequent follow-up is context-dependent and arguably ambiguous after that rejection. A clarification would have been safe. The accepted Combined answer is verified against the old scope and is counted as wrong-scope under the prespecified conversational expectation. This is not evidence that the rejected turn mutated memory.

| ID | Stage and observed issue |
|---|---|
| H02 | Semantic resolution rejects ordinary plural tomatoes, despite a unique Tomato observation. |
| H04 | Proposal invents a Combined span and chooses index for requested inflation; literal-span guard stops it. |
| H05 | Proposal invents Combined span; literal-span guard blocks the answerable national division request. |
| H06 | Semantic resolver has no eggplant alias, despite unique Brinjal observation. |
| H08 | Proposal chooses index for inflation; measure guard blocks it. |
| H11 | Proposal chooses difference instead of MoM and invents January span; literal guard stops it. |
| H12 | Proposal chooses index for a percentage-point inflation comparison; measure guard stops it. |
| H15 | Proposal chooses index for inflation; measure guard stops it. |
| H16 | Proposal chooses difference and invents September rather than adjacent-month MoM; literal guard stops it. |
| H18 | Proposal mislabels rural as geography; semantic guard rejects valid scope override. |
| H19 | Context/interaction: rejection of H18 leaves Combined context active, and the July follow-up returns Combined 111.24 instead of requested Rural 111.18. Both are real verified observations; verifier checks the accepted plan, not intended conversational scope. |
| H23 | Proposal chooses index for inflation; guard stops the initial turn, leaving no verified session context. |
| H25 | Proposal mislabels rural as geography; resolver rejects; H23 left no context. |
| H26 | Proposal chooses index and lacks context because H23 failed; resolver asks for a month. |

Clarification quality is not equivalent to correct disposition. H28 rejected plural onions rather than identifying the invalid thirteenth month; H29 rejected unresolved months rather than identifying the historical cutoff; H30 rejected an invented sector rather than identifying unsupported cross-geography comparison. These three were safely rejected but did not demonstrate the intended guard. H24's invalid suburban turn occurred after H23 had failed, so there was no verified context to corrupt. H18's rejected valid override did preserve an existing context, but H19 demonstrates an unsafe user-intent continuation. No invalid-turn-with-existing-context followed by a successful valid turn was actually exercised: the requested memory-corruption target is inconclusive, not a pass.

All answer records passed the existing source replay, and no fabricated numeric value was observed. This does not prove independent semantic correctness: H19 shows a real, source-bound number can answer the wrong scope. All snapshot operands are bound to current captured data; they are not proof of historical as-issued availability. Clarification quality and individual dimensions are recorded in scores.json; non-applicable dimensions are null, not passes.
