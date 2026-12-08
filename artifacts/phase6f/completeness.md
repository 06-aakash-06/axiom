# Objective completeness policy

| Objective | Evidence obligations |
| --- | --- |
| Explain movement | Scoped discovery and verified movement of the exact requested statistic. Published CPI annual inflation also requires the four index operands and a verified mechanical comparator diagnostic. |
| Compare qualified series or investigate divergence | Scoped discovery, verified native movement, and a same-family descriptive relationship involving the target and a qualified counterpart. Alignment, divergence and flat movement are all reportable outcomes of the same check. |
| Investigate mechanism | Scoped discovery, native movement, CPI comparators where applicable, and evidence that identifies the requested channel. The implementation records the mechanism obligation as unresolved and retains the hypothesis-specific requirements. |
| Identify evidence requirements | Scoped discovery and an explicit coverage, qualification or mechanism gap. This objective may be addressed without a numerical headline. |

Declared unresolved scope constraints add an outstanding obligation. The assessment lists each obligation, its verified result IDs or reason, the missing obligations and the recorded gaps, including rejected candidates and tool errors. The original objective is addressed when the obligations are satisfied and the model finishes. The implementation uses no confidence score.

| Report or interaction status | Interpretation |
| --- | --- |
| `supported_findings` | All obligations are satisfied and the model reported. |
| `partial_findings` | Verified evidence survived, but the original objective remains open or execution did not finish. |
| `insufficient_mechanism_evidence` | Scoped evidence or discovery is available and the requested mechanism remains unidentified. |
| `bounded_abstention` | The model abstained without published claims. The report can still include gaps. |
| `execution_failure` | Model access failed, or execution exhausted its budget or stalled without reportable evidence. The termination field carries the reason and can coexist with retained evidence on model access failure. |
| `clarification_required` / `confirmation_required` | The local interface asks the user to resolve or confirm scope before inference. An invalid trusted typed scope fails entry validation. |

A report can completely explain the mechanical change in CPI annual inflation while the economic cause remains open. Unknown publication metadata can be allowed by policy and remains visible. Strict edition, vintage and finality requirements reject unsupported metadata.

[Implementation](../../src/axiom/investigation_verification.py)
