# 04 Experimental results

The primary runs selected and validated four relationships. Rule identity and the held-out decision were committed separately from the post-search method review. There were no wrong rules that passed the held-out gate.

| Task | Selected rule | Independent pass | Point MAE | Max point error |
|---|---|---:|---:|---:|
| A · official CPI temporal | 100 × (current index / 12-month lag − 1) | 918 / 918 | 0.003777 pp | 0.013985 pp |
| B · official CPI hierarchy | Σ(child index × weight) / Σ(weight) | 756 / 756 | 0.001835 index points | 0.009339 index points |
| Blinded synthetic temporal | 50 × (x − lag₄) / (x + lag₄) | 240 / 240 | 0.0000264 | 0.0000497 |
| Blinded synthetic hierarchy | Σ(x × w²) / Σ(w²) | 240 / 240 | 0.0000260 | 0.0000499 |

The official thresholds reflect rounding of inputs and output, so a central-value error can exceed a half last digit. Rounding the approximate point estimate alone would falsely flag 266 of the 918 A cases and 73 of the 756 B cases. The source documents explicitly describe annual percentage change, use of unrounded values and weighted arithmetic aggregation. All 688,040 published Current rates had a compatible 12-month comparator in the snapshot. The 825,648 Current index rows without published rates are outside A's verification coverage. [CPI launch FAQ](https://www.mospi.gov.in/uploads/latestreleasesfiles/1770893247472-Press%20Relase%20of%20CPI%20for%20Jan26.pdf) · [October release](https://mospi.gov.in/uploads/latestreleasesfiles/1794480048335-Press%20Release%20of%20CPI%20for%20October%202026%20.pdf) · [Methodology §4.6.2](https://mospi.gov.in/uploads/documents/documents/1769772756099-1769670534541-Export_report_CPI_%281%29.pdf)

## Comparative runs

| Method | Correct selections | Mean revealed labels per run | Mean labelled candidate checks | Mean input-only probes |
|---|---:|---:|---:|---:|
| Exhaustive | 4 / 4 | 582 | 30,282 | 0 |
| Flat grammar, budgeted random | 40 / 40 | 3.08 | 52.27 | 0 |
| Staged random | 40 / 40 | 3.00 | 37.40 | 0 |
| Staged targeted | 40 / 40 | 3.00 | 37.23 | 57.60 |
| Restricted start tier, no refinement | 0 / 40 | 1.07 | 7.22 | 5.40 |
| Staged targeted, proposal seeded by model | 80 / 80 | 3.00¹ | 37.35 | 57.60 |
| Schema only | 0 / 4 | 0 | 0 | 0 |
| Schema plus official methodology | 2 / 4 | 0 | 0 | 0 |

¹ Each model proposal with examples had six extra label exposures, reused across seeds. Counts average across four problems with different grammars. Across the four exhaustive tasks there were 121,128 labelled checks and about 1.6 seconds of search on this machine. Across 40 staged runs, targeted consumed about 0.05 seconds and random 0.03 seconds, excluding extraction and holdout work. Both methods recovered every primary rule with three labels. Targeted reached its first singleton slightly earlier on average (1.20 vs 1.30); extra probes outweighed the tiny difference in candidate checks when operands and labels were both locally available. Expanding the restricted grammar restored recovery. Starting with the whole grammar also recovered every target and required somewhat more checks.

In the separate exploratory rare-counterexample control, targeted uniquely recovered the correct lag in **39/40** runs; random did so in **9/40**. The other runs abstained. Each run was capped at eight labels. Targeted used an average of **3.675** revealed labels and **118.2** operand-only predictions. Random used **7.4** labels. This control exposes a benefit when labels are scarce relative to operands. It is synthetic and deliberately separates two hypotheses through six informative rows out of 240.

## Local models and applicability

The actual 16 Ollama calls used Llama 3.2 3B and Qwen 2.5 7B Instruct Q4. Across both prior-only and example-once conditions, **0/16** one-shot proposals matched the oracle. Qwen found the official temporal lag after examples and omitted the percentage scale, passing 26/918 numerical envelopes. The strongest one-shot hierarchy proposal passed 300/756. All incorrect selections failed the independent gate. Model-seeded search matched deterministic targeted recovery and used the extra prompt observations. The recorded calls used 6,873 input tokens and 279 output tokens, took about 36 seconds total and incurred $0 API charges. Local compute and energy are unpriced. Model-assisted metadata interpretation, critique and document synthesis were outside this benchmark.

The real Back precision contradiction provided the most useful scope repair. The broad rule failed 74/108 held-out Back cases. The narrowed proposal abstained on all Back holdout cases and passed all 918 Current holdout cases. The eight mixed/absent/compatible applicability cases moved from 6/8 to 8/8, including a dropped child and a mixed publication assembled from real releases. Removing methodology confirmation changed the two official rules' evidence status while retaining their numerical results.

[Machine-readable results](../../artifacts/phase2/results.json) · [Counterexample traces](../../artifacts/phase2/traces.jsonl) · [Rare-counterexample results](../../artifacts/phase2/selector_stress.json) · [Applicability results](../../artifacts/phase2/boundaries.json)
