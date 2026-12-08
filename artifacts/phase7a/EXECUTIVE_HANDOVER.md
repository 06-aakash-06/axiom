# Phase 7A design review handover

The factual runtime now checks the original scope text before retrieving a number. On the exposed Stage D replay, both models stopped the unsafe Andhra Pradesh Coastal substitution. Local Qwen 2.5 remains the operational configuration at 180 output tokens. Full independent factual acceptance remains outstanding. The existing gate requires at least 85% supported correctness and zero unsafe numerical errors.

| Evaluation | Correct supported answers | Supported answer coverage | Unnecessary clarification | Malformed proposals | Unsafe wrong scope | Median turn |
|---|---:|---:|---:|---:|---:|---:|
| Saved Qwen baseline, 48 turns | 20/39 | 20/39 | 19 | 0 | 1 | 2.58 s |
| Saved Llama baseline, 48 turns | 14/39 | 14/39 | 19 | 6 | 1 | 1.49 s |
| Qwen scripted replay, 48 turns | 39/39 | 39/39 | 0 | 0 | 0 | — |
| Llama scripted replay, 48 turns | 31/39 | 31/39 | 2 | 6 | 0 | — |
| Saved Qwen baseline, matched live subset | 2/17 | 2/17 | 15 | 0 | 1 | 2.55 s |
| Corrected Qwen live subset, 19 turns | 17/17 | 17/17 | 0 | 0 | 0 | 2.84 s |

Supported numerical answers had zero observed wrong measures, operations, directions, or units across these runs. X06's baseline number counts as wrong scope. The Phase 7 scorer also marked it as wrong operation because the invalid request has no expected operation. X08 still abstains with an unavailable status instead of the frozen unsupported label. C03 and C04 recover through the conversational sequence. C09 correctly asks for a measure and C10 binds the index to the pending Tripura target.

## Root causes and corrections

- **Scope loss.** X06 already supplied a clarification signal from Qwen. Matching the bare state then masking it let the qualifier disappear, and the same parser allowed semantic verification to agree with the substitution. A separate pass checks the original recognized geography boundary and adjacent modifiers, including parenthetical population restrictions. The verifier reruns this check on the original question. Tests pass omitted, contradictory and altered proposals and assert that retrieval never starts.
- **Catalogue hierarchy.** Milk: liquid, Coffee: powder, Fish and prawn and Tea: leaf are complete official names reused by a leaf and its ancestors. The matcher already prefers longer literal matches. The new rule selects a unique item only when all other exact matches are its own ancestors. Unrelated homonyms remain ambiguous. Rice and Rice PDS retain distinct codes. This rule does not add fuzzy punctuation matching.
- **Grammar.** The geography guard was treating statistical complements as locations. It now recognizes the specific statistical constructions around published inflation, CPI index points and CPI data. Signed reference and baseline roles still come from the existing grammatical binding rules. The V03/V06 failures came from scope rejection before arithmetic, rather than swapped operands. The month-on-month phrase also no longer looks like an unknown commodity before “CPI”.
- **Context and proposal quality.** “Same CPI index” now binds as a reference. A self-contained pending rate question stores its independently identified scope and period even when the measure needs clarification. Pending issues still block an incompatible later turn. Accepted plan origins record explicit, inherited, pending, derived and defaulted fields. Failed reconciliations record unresolved fields. Llama retains six malformed proposals and two dependent clarifications in the scripted replay. A saved proposal replay isolates semantic changes and replays conversation state in order. It holds proposals fixed even when a repaired earlier turn would change the next live prompt.

The extra scope pass shares the catalogue, normalization and geography/sector lexicon with reconciliation. Its distinct input boundary check reduces the masking failure but does not establish complete semantic independence. Free-form restrictions outside the tested patterns can still elude the grammar. For review and final development, use a structured confirmation fallback where free text leaves scope uncertain. Show category, geography, population, reference and comparison periods, measure and edition, along with which values were inferred. Require a supported explicit choice or abstain when a restriction cannot be represented. Run the existing verifier on the confirmed scope.

## Output budget

Eight prompts per model were paired at 180 and 320 tokens, including the six historical malformed Llama cases and two controls. The exact saved prompts and schemas were reused, with the cap order alternated by turn. Completion reason, generated token count and elapsed time are in [budget.jsonl](budget.jsonl). Downstream outcomes inject the newly sampled proposals into their full saved sequences on the corrected application.

| Model | Cap | Valid JSON | Length stops | Correct among eight substituted turns | Median call |
|---|---:|---:|---:|---:|---:|
| Llama 3.2 | 180 | 2/8 | 6/8 | 2/8 | 3.62 s |
| Llama 3.2 | 320 | 2/8 | 6/8 | 2/8 | 6.02 s |
| Qwen 2.5 | 180 | 8/8 | 0/8 | 8/8 | 2.49 s |
| Qwen 2.5 | 320 | 8/8 | 0/8 | 8/8 | 2.58 s |

The six malformed reproductions reached the reported limit at both caps. The historical adapter did not record a completion reason for the original Llama calls. This experiment offers no reason to raise the operational cap. All inference remained on loopback Ollama.

## Fresh targeted scope confirmation

Three of four frozen expectations passed in live Qwen. Both unseen unsupported qualifiers produced clarification with no claims. The valid Rice request answered with the expected Assam Rural scope. Rice PDS resolved to its distinct item code, but the requested Assam Rural September observation was unavailable, so the case failed its frozen expectation of a numerical answer. The target and result are preserved unchanged in [the confirmation trace](confirmation-results.jsonl). This check scores scope and abstention, with numeric values still subject to the runtime verifier.

## Preservation and reproduction

The correction is commit `1d7ea08`. The work began at `a5d0a67606f32c23c178d9b183eaf85485975bcf`. The saved Qwen run and original runner were preserved byte for byte. Stage D questions, expected answers, scoring rules and Llama traces are unchanged. The [offline log](offline.log) records 98 passing tests. The [preservation log](preservation.log) verifies the historical checks with the two authorized source paths projected to their historical bytes, while comparing all protected paths to the Phase 7A baseline separately. An initial direct historical comparison flagged the later, already committed Phase 7 directory. The final wrapper excludes that directory only from the historical comparison and protects it against the actual Phase 7A baseline.

Run commands from the repository root with `PYTHONPATH=.` and `.venv313/bin/python`. Use `artifacts/phase7a/replay.py` with `qwen`, `llama`, `live`, or `budget`. Use `artifacts/phase7a/budget.py` for the paired local inference and `artifacts/phase7a/confirm.py` for the frozen scope checks. These runners use exclusive output creation. Preserve the original traces and run reproductions in an authorized checkout with the pinned local evidence and fresh output paths.
