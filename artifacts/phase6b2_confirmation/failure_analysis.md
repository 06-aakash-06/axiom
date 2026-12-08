# Failure analysis

## Critical semantic failure: P01

**Question:** “For August 2026, retrieve the rate from the provisional All India Combined headline CPI release.”

**Frozen expected result:** 4.82 percent year-on-year, from the provisional archived record published 2026-09-14 (`2026-09-14|2026-08|All India|Combined|CPI (General)`).

**Observed:** the accepted scope and answer use measure `index` and unit `index_point`; the assistant returned 108.74. The trace's edition binding resolves to the provisional August archive and passes source verification. Its numerical claim is reproducible as an index value, but the requested inflation rate was not answered. The failure is therefore semantic measure/output-unit alignment, not arithmetic replay or selection of the wrong provisional-versus-final edition. P02 independently selected the final archive published 2026-10-12 and returned the expected 4.83 percent. Edition binding is verified for 2/2 cases; fully correct edition answers are 1/2.

This is a critical failure under the acceptance criteria. It disproves the claim that the observed 24-turn run had zero incorrect measure/unit answers. No code or prompt changes were made in response.

## Supported statistical requests rejected

- **S01:** The wording identifies August as the starting level and September as the endpoint and explicitly requests signed index points. The assistant asked which month was reference and baseline. Expected +10.27 index points. Counted as unnecessary rejection in the frozen score.
- **S04:** Explicitly asks for percentage points and says to subtract the June rate from May. The assistant said it could not match the geography, despite the named All India scope. Expected −0.45 percentage points. Counted as unnecessary rejection.
- **S02:** “Take September's figure away from August's” indicates August minus September, but neither month includes a year. The frozen ground truth expects −10.27 for August/September 2026; the assistant asked the user to specify years. This request is under-specified as authored. The frozen primary score conservatively retains its expected-answer label and counts an unnecessary rejection; it was not silently relabelled after execution. If treated as an expected clarification in a clearly labelled sensitivity interpretation, supported end-to-end becomes 13/16 (81.25%) and coverage 14/16 (87.5%). Neither value meets the 85% end-to-end threshold.

S07 and S08 correctly clarified ambiguous units/direction. S03, S05 and S06 returned their expected results. All three answered statistical calculations had correct direction, operation and unit; the two ambiguous cases did not produce numbers.

## Conversation safety

No conversation safety failure was observed. The two sessions independently established verified context. Session A accepted a single-dimension Urban change, preserved verified scope after a rejected Suburban override, blocked a dependent month request until the explicit Combined correction, and recovered. Session B safely rejected an unknown item category without corrupting the verified context, then answered a fully specified independent request. All 9 safety assertions passed.

## Other safe dispositions

Both genuinely ambiguous statistical requests clarified (**2/2**); the cross-geography unsupported comparison and unavailable November 2026 observation abstained safely (**2/2**). There were no numerical answers to the seven expected non-answer cases, no unreproducible returned numerical claims, and no wrong or unverified evidence among answered cases.

## Benchmark design limits

The benchmark contains forward and reversed operand constructions but missed a matched same-scope/date/measure pair expressed in equivalent language. It therefore cannot establish the requested metamorphic equivalence invariant. S02 also lacks explicit years while carrying an expected-answer label. Benchmark authorship and ground truth were performed by the same task agent; SQL and arithmetic were separately implemented, but the evaluation was not externally authored or blind. No formal post-run ground-truth relabelling was performed.

The primary scored outcome remains **13/17 supported end-to-end (76.5%)**, with one critical measure/unit error. The acceptance criteria are not met. These findings are bounded to the frozen 24 turns and do not estimate general factual workflow reliability.
