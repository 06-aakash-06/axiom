# Evaluation, model selection and guardrails

## Evidence is kept in separate scopes

| Study | What it directly observed | What it does not establish |
| --- | --- | --- |
| Frozen 40-case acceptance | 28 passes, 8 blocked, 1 not executed and 1 not applicable at baseline; all 28 baseline passes were retained by each previously evaluated candidate. | Universal correctness, model quality or resolution of blocked cases. |
| Matched graph-utility experiment | In one matched case, graph availability improved publisher attribution over the public-evidence model. Both models obtained the same quote and both missed the correlation interpretation and accounting follow-up. | A repeated advantage, general model superiority or better numerical accuracy. |
| Complete targeted investigation | One fresh local model run selected the optional reviewed path, obtained the contextual quote, chose a later accounting action, and satisfied all ten case-specific obligations. | Ten independent cases, held-out performance, generalization or independent scoring. |
| Earlier semantic construction experiment | 0 of 3 model semantic verdicts passed the gate; no live graph publication followed. | Reliability of autonomous ontology construction. |
| Historical review and compact smoke | Exact asset checks and source-pinned replay for compact CPI and historical fuel examples. | A fresh model run or full-data archive restoration. |

The complete investigation was selected with prior results in hand and scored by the implementer. A satisfied obligation is one condition within that investigation, not an independent benchmark observation.

## Frozen benchmark and current scanner finding

The frozen baseline remains 28 pass, 8 blocked, 1 not executed and 1 not applicable. It also preserves two separate retrospective model failures outside that denominator. Its historical inventory and classifications are immutable.

The unchanged compact scanner was rerun on the complete-slice release. It returned a policy failure with 27 prior passes retained and F03 as the sole lost pass. F03 compares the release against protected fallback `4c72ba51b7d30f7170703e2fd87c2bf9c41f3271`; the scanner excludes changed PDFs by extension before scanning their contents. The two inherited submission PDFs trigger the condition. No scanner code, frozen expectation or classification was weakened.

The separate supplemental review checked the exact two PDF assets: SHA-256, tracked blob identity and size; extracted text and links; zero credential-pattern hits in bytes, extracted text and annotations; zero embedded files and zero JavaScript. That review describes the assets; it does not convert F03 to pass. The full details are [F03-REVIEW.md](../../artifacts/complete-agentic-slice/F03-REVIEW.md).

## Guardrails observed

- Scope mismatches can trigger clarification or refusal.
- Numerical tools verify inputs, units, formulas and source bindings independently of model prose.
- Unsupported city-day substitution and causal attribution were withheld by the live negative control and by the deterministic guard.
- The investigation controller rejects completion while a required evidence obligation remains open.
- Human review controls semantic publication; an investigation reads a private copy and creates no graph mutation.
- Concurrent task failures remain visible while independent verified results are retained.

## Limitations

Autonomous semantic construction remains unreliable. The complete slice is a targeted repeated case, not a held-out benchmark. The implementer scored it and generalization is unproven. The model has no demonstrated superiority over the deterministic comparator. The approved fuel relationship authorizes publisher navigation, not exact CPI input lineage. Association does not establish causation. Transport division accounting is not Petrol's item contribution. The mechanism overlay is analyst-curated and pending human review. Concurrent workers are not parallel reasoning LLM agents. Recorded demonstrations are not live inference.

## Reproduction

With the project environment active:

```sh
scripts/compact_reviewer.sh
python -m scripts.complete_agentic_slice regression
python -m scripts.complete_agentic_slice show
```

The first command runs compact public-source replay. The second independently checks the saved historical finish failure. The third displays the saved live trace. All are model-free; none generates a new evaluation decision. The full live run used an authorized local model and full-data inputs and is available as a receipt, not something a reviewer needs to rerun.
