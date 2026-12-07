# 07 Executive summary

1. **Did it discover and validate relationships?** Yes, within a bounded grammar. A and B matched 918/918 and 756/756 held-out official observations. Two unfamiliar synthetic relationships matched 240/240 each.
2. **What was data-driven?** The selection of the formulas, lags and scale from candidate predictions and labels, plus the detection of the cross-series precision boundary. Synthetic tasks show recovery of unspecified relationships given an explicit search space.
3. **What was recoverable from existing knowledge?** Official documents define annual percentage change and expenditure-weighted arithmetic aggregation. The curated metadata-plus-methodology baseline recovered both official formulas with zero label queries.
4. **Did targeted selection help?** Primary targeted and random were both 40/40 and needed three labels each. The exploratory rare-counterexample control gave 39/40 targeted versus 9/40 random with more operand probes.
5. **Did refinement improve correctness or applicability?** The restricted start tier went from 0/40 to 40/40 when expansion was allowed. The full grammar already solved the primary tasks. A real Back contradiction and controlled partition drop moved applicability from 6/8 to 8/8.
6. **What did LLM assistance contribute?** Two local models together made 16 real one-shot calls and recovered 0/16 exact rules. One identified the correct annual lag after seeing examples. Model-seeded search added cost without improving recovery under this protocol.
7. **Did the ontology evolve?** Yes. The overlay preserved the simulated v1, proposed an independently validated Current-only v2 and added a weighted-parent rule. Both proposals await human approval.
8. **Strongest and weakest points?** The strongest is replayable falsification of a plausible statistical scope with exact source records. The weakest is a small, human-curated grammar and known official rules. Sparse-selector gains are controlled evidence; the primary CPI results show no material gain over random.
9. **What should ship?** A semantic planner over reviewed rules, grounded CPI lookup, weight-checked contribution, release-aware comparison, and independent numerical replay with explainable abstention.
10. **What should be removed from submission scope?** Open-ended synthesis, autonomous approval, heavy graph and vector infrastructure, standalone LLM orchestration, frontend, and event-level causal estimation.

[Design review note](../design_review_one_page.md) · [Results](04_experimental_results.md) · [Feasibility and next scope](06_architecture_and_feasibility.md)
