# AXIOM Phase 6B.2 executive handover

The known direction, unit and conversational failures were corrected in the executed regression. The 48-turn Qwen replay rose from **28/33 to 33/33** supported correctness, with **15/15** appropriate abstentions and **33/33** independently reproducible numerical answers. The 36-turn replay scored **25/26** under its preserved rubric, with **25/25** accuracy among answered supported questions and **10/10** appropriate abstentions. H13 accounts for the single legacy regression because its label assumes an index-point result for unspecified change. The runtime now asks which unit the user wants.

## What changed

The factual workflow binds reference and baseline months from grammatical links. “Subtract April from May” binds May as the reference. “From April to May” establishes the same direction and supplies no mathematical unit by itself. Explicit subtraction or point units select a signed difference. Index levels yield index points, and differences in published inflation rates yield percentage points. Month-on-month calculations use the immediately preceding calendar month's index as the denominator. An omitted unit on an index movement request triggers clarification.

Before retrieval, semantic verification reparses the original question and context and checks the accepted scope, dates and operation independently of the reconciler's slot assignments. The trace exposes the operator, input measure and result unit. The runtime binds ordered observation claims to their roles, verifies sources, and checks the displayed value and unit using separate fractional replay. Tests deliberately swapped a valid plan and confirmed rejection before retrieval.

References to the same series or statistic use verified context when the turn clearly establishes a supported override. The catalogue still checks newly introduced entities. Rejected overrides preserve verified scope, block dependent requests through pending constraints, and resolve through explicit correction or independent replacement. Session isolation and cancellation remain covered by tests.

## Decision and evidence

- **I14** returned +12.47 index points. Four focused local-model direction checks verified forward and reverse signs across Haryana carrot and Punjab rice.
- **I21** asked for the desired unit with zero claims. **I24–I27** and **I36** returned the expected scopes and values. **I28–I31** retained the invalid-override safety sequence.
- **59/59** offline tests, **4/4** cached reference checks, **4/4** live reference checks, **5/5** Phase 4 smoke routes and **2/2** archived edition checks passed. Historical evidence and data hashes matched. September final and provisional inflation both displayed 5.54% with distinct as-issued observation IDs.
- The grammar covers the documented forms, and both benchmarks were exposed. The observed results do not establish novel-question reliability. This phase stops at focused correction and leaves the separate confirmation to its own evaluation.

See [implementation decisions](decisions.md), [evaluation and limits](evaluation.md), and [reproduction commands](reproduction.md).

## Version control

| Milestone | SHA | Push status |
| --- | --- | --- |
| Pinned predecessor | `0ee4804b0d7d8b33d607f73ac6a705bdcfcb3a89` | Verified at start |
| Statistical and conversational hardening | `ca67eccea8d409f227dfe1b9d4f4ee3f8e11d650` | Pushed to `origin/main` |
| Replay and verification evidence | `ea3f644cb88701923c97063d5aac74da6f8169fc` | Pushed to `origin/main` |

GitHub reported `PRIVATE` before and after both milestone pushes. The [push verification log](push-verification.log) records the checks and remote tips. Use `git log -1 --format=%H -- artifacts/phase6b2/handover.md` for the commit containing this handover.
