# Complete economic investigation walkthrough

This walkthrough follows the saved run in `artifacts/complete-agentic-slice/live-receipt.json`. It is a **recorded live trace**. Replaying it does not start inference.

## Question and starting evidence

The investigation asked whether the approved fuel relationship and available evidence could help explain the movement in Indian CPI without overstating what the sources prove. The planner chose a national WPI Petrol versus CPI Petrol diagnostic first. The two series measure different transaction stages, so the system kept each native series and period in scope.

## Model and tool sequence

1. **Planner (model):** selected the first diagnostic and prioritized wholesale Petrol and Transport YoY as distinct concepts.
2. **Statistics tool:** replayed the association from pinned CPI/WPI inputs. It returned 21 aligned same-month percentage changes with `r = +0.045443`. The preselected June 2026 sensitivity returned 20 changes with `r = -0.032456`. The controller labelled the opposite-sign result and both near-zero values from those verified coefficients.
3. **Knowledge role (model):** selected the optional human-reviewed CPI Petrol to PPAC Petrol path and treated the city observation as context, leaving exact lineage unresolved.
4. **Graph Reader (tool):** checked the historical path, edge identity and six evidence references. It resolved PPAC's Chennai Petrol price as ₹107.77/litre on 5 November 2026. This is a daily city quote, not an observation proven to be an input to the monthly national CPI.
5. **Follow-up (controller and model):** the controller kept the accounting obligation open and supplied admissible actions. The model chose Transport CPI accounting.
6. **Accounting tool:** replayed the four native index operands. Transport YoY moved from 5.0069% to 5.8443%; the current-index term was +0.1880 percentage points and the comparison-base term +0.6494 pp.
7. **Explanation (model and renderer):** the model prioritized the accounting result and named missing exact CPI input lineage. The renderer assembled an explanation from verified diagnostics, the selected publisher basis, the contextual city quote, the accounting receipt and the remaining mechanism limits.
8. **Negative control:** the model withheld city-day substitution and unsupported causal attribution. The independent scope guard also refused the request. No input join or causal estimate ran.

The case recorded ten satisfied evidence obligations: scope and concepts, publisher sourcing, city observation, association, sensitivity, division accounting, a documented mechanism, and explicit boundaries for exact lineage, item contribution and causal inference. These are ten conditions in one selected case. They are not ten benchmark cases.

## What remains unresolved

The reviewer approved publisher-level sourcing authority. The evidence does not identify the exact CPI source table, observation or aggregation lineage. The association window supplies little stable contemporaneous signal, and does not test all lags or confounding. Transport's accounting identity does not assign a Petrol contribution. The mechanism overlay is analyst-curated and pending review. No October 2026 event-specific freight effect is estimated.

## Run the model-free demonstration

After activating the installed project environment:

```sh
python -m scripts.complete_agentic_slice regression
python -m scripts.complete_agentic_slice show
```

`regression` re-evaluates saved earlier decisions; it shows the recorded finish requests rejected while accounting remained open. `show` prints the saved later trace and explanation. Both make zero model calls and create no new approvals. The original live prompts and responses remain in the receipt for audit. This is distinct from executing a fresh live investigation.
