# 09 Question answerability and initial evaluation

The [machine-readable benchmark](benchmark.jsonl) contains 51 answerability cases. Each JSONL row includes a durable ID, question, family, required data, scope/units/vintage metadata, operation or reasoning, whether CPI alone suffices, required supporting datasets, clarification decision, refusal decision, expected answer, source URLs and raw provenance for structured CPI operands where used. `scripts/benchmark.py` reconstructs the numerical cases from the frozen database and official publication evidence. The user-facing expected answers are scoped to the 4 December 2026 snapshot.

| Family | Cases | Example judgment |
|---|---:|---|
| Single-fact | 12 | October All India Combined General inflation is 6.09% YoY (provisional). |
| Multi-fact | 2 | Report index and YoY for each national sector with labeled units. |
| Geography | 2 | Tamil Nadu exceeded national Combined headline inflation by 1.20 pp. |
| Temporal | 5 | September to October headline rose 0.55 pp; August provisional-to-final changed. |
| Calculations | 4 | Approximate MoM from matched index levels and contributions from fixed weights. |
| Category | 3 | Resolve the official item hierarchy or distinguish CFPI from division 01. |
| Ambiguity | 4 | “Monthly inflation” may mean MoM or the monthly release's YoY measure. |
| Missing data | 5 | Rural Chandigarh and city of Chennai cannot be supplied from the state/UT extract. |
| Compatibility | 5 | Refuse cross-base subtraction, cross-geography price-level inference or unweighted rate addition. |
| Cross-dataset | 4 | Interpret October IIP growth and CPI inflation as separate measures. |
| Causal | 3 | Explain plausible oil pass-through and decline the requested event-specific causal share. |
| Prediction | 2 | Decline exact future figures and distinguish conditional model scenarios from state predictions. |

A “refuse” flag applies to the requested unsupported claim; a good response still gives the reason and any safe factual context. A case can be unanswerable numerically yet answerable as a coverage or ambiguity judgment from CPI metadata. Questions requesting official CFPI or status may rely on the CPI releases. Calculated approximate answers should be graded with the stated rounding and compatible inputs. Grade published rates exactly at printed precision.

For the assessment, score data selection, date/horizon/base labels, correct clarification or refusal, rounding, and provenance separately. Track citation scope and route traces independently. Hold out some compositions and rephrasings after the baseline is built, so model selection and prompt tuning do not consume the final assessment set. The benchmark is an initial evaluation specification; no model or platform benchmark has been run in Phase 1. [October source](https://www.pib.gov.in/PressReleasePage.aspx?lang=1&reg=3&PRID=2335416) · [Official CPI API](https://esankhyiki.mospi.gov.in/layout/swagger_user_cpi.yaml)
