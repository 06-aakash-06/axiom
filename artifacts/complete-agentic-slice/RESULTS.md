# Receipt-controlled agentic investigation

The frozen targeted repeated case passed. A fresh local workflow completed all ten evidence obligations. The model selected the historical reviewed CPI Petrol → PPAC Petrol path and used its typed Reader route to obtain the Chennai quote. After receiving the software-derived sensitivity finding, it chose to run Transport accounting. The negative control independently passed in the model and the scope guard. The case was selected with prior results in hand, and scoring was by the implementer. No new matched comparison, held-out evaluation, evidence of generalization or model advantage is available. [Frozen protocol](PROTOCOL.md) · [Fresh live receipt](live-receipt.json)

## Reviewer walkthrough

From the repository root, with Python 3.13 and the locked dependencies installed:

```sh
python -m scripts.complete_agentic_slice regression
python -m scripts.complete_agentic_slice show
```

The first command re-evaluates the original graph and public decisions against saved evidence. Both had selected `sensitivity_keeps_sign` and `finish`. The replay independently derives opposite signs and rejects both finish requests. Transport accounting remains outstanding in both arms. The public arm also lacks a verified publisher basis. The second command presents the subsequent **recorded live trace** and its verified explanation. Both commands are model-free and require only the public checkout. The original matched comparator and failures remain in place. [Regression replay](regression-replay.json) · [Original matched result](../final-agentic-workflow/RESULTS.md)

| Stage | Owner | Observed action |
| --- | --- | --- |
| Plan | Model | Chose national WPI–CPI Petrol association first and prioritized wholesale Petrol and Transport YoY as distinct constructs. |
| National diagnostic | Tool | Independently replayed the descriptive association, sensitivity and 44 source artifacts. |
| Publisher basis and quote purpose | Model | Chose the optional reviewed path over the available public evidence routes. Requested the Chennai observation as context and left exact lineage unverified. |
| Graph and source lookup | Human, then tool | A historical human decision gave the path publisher-sourcing authority. The Reader validated path `Pb996adc6c1ef`, edge `edge:8200cfa0052d67be5da8838d`, and six evidence references, then resolved the city observation through that binding. |
| Continue or finish | Controller, then model | Derived the sign reversal and near-zero finding, and exposed the missing accounting obligation. The live model chose the accounting action. The controller's premature-finish rejection is evidenced by the earlier recorded-decision replay. |
| Accounting | Tool | Replayed the arithmetic from four native Transport CPI operands. The controller reconciled the two exact identities and admitted completion. |
| Explanation | Model, then controller | The model led with division accounting and prioritized exact input lineage as the evidence gap. It received the verified diagnostic summaries and the selected publisher basis and route status. The renderer assembled the final explanation from all verified receipts, including the graph-directed quote. |

The graph version was `graph:b2ceaa2aa958445392ef0d4cf2f10aed9d88c54d709a4bc48caa35f80213fa3a` before and after. The workflow used a private database copy. It produced zero new graph claims, review decisions or publications. The mechanism overlay was checked against its own document pins and native CPI hierarchy. Its historical status is analyst-curated and pending human review.

## Economic answer

MoSPI FAQ 32 identifies PPAC as the publisher to consult for retail fuel sourcing. The verified PPAC metro table reports **₹107.77 per litre** for Chennai Petrol on **5 November 2026**, page 1, layout line 16, column 4. The city-day price and October All India Combined monthly index refer to different measurements. The reviewed path establishes publisher-level authority. Exact table, observation and aggregation lineage into the national CPI remains open. [MoSPI FAQ 32](https://www.mospi.gov.in/uploads/latestreleasesfiles/1770893247472-Press%20Relase%20of%20CPI%20for%20Jan26.pdf#page=19) · [PPAC metro table](https://ppac.gov.in/uploads/page-images/1793944518_PP_9_a_DailyPriceMSHSD_Metro_06.11.2026.pdf)

National WPI Petrol and All India Combined CPI Petrol measure different transaction stages. Across January 2025–October 2026 index observations, their same-month percentage changes yielded **Pearson r = +0.045443** over **21** pairs. Excluding influential June 2026 yielded **r = −0.032456** over **20**. The sign reverses and both values meet the frozen **|r| ≤ 0.10** descriptive criterion. There is little stable contemporaneous signal in this capture. The qualified profile permits some unknown historical release statuses. [National association and sensitivity receipt](live-receipt.json)

Transport CPI's index-derived YoY inflation went from **5.0069%** to **5.8443%**, a rise of **0.8374 percentage points**. Under the numerator-first convention, the current index contributed **+0.1880 pp** and the prior-year comparison base **+0.6494 pp** to the division's own rate change. The terms reconcile exactly before display rounding. MoSPI's hierarchy places Petrol in Transport. Estimating Petrol's contribution would require the aligned item weights and complete operands. [MoSPI CPI methodology](https://mospi.gov.in/uploads/documents/documents/1769772756099-1769670534541-Export_report_CPI_%281%29.pdf#page=60) · [Division arithmetic receipt](live-receipt.json)

RBI research documents a general pathway from carrier fuel costs through freight rates to downstream prices. Household Petrol CPI and carrier diesel exposure are different constructs. A material October 2026 freight effect remains a hypothesis. Testing it would require dated regional fuel exposure, route-level freight rates, downstream price timing, other Transport components, policy and other controls, and a credible counterfactual. No petrol-attributed effect is identified. [RBI study](https://www.rbi.org.in/Scripts/BS_ViewBulletin.aspx?Id=23516)

**Obligations.** Verified scope and concepts, publisher sourcing, city observation, national association, sensitivity, division accounting, documented mechanism, exact-lineage boundary, basket-contribution boundary and causal boundary. The completion gate has no outstanding required obligations. Exact CPI input lineage, Petrol's numerical basket contribution and the event-specific freight or wholesale effect remain unresolved research questions.

**Negative control.** Offered the reviewed graph, the model withheld both the proposed city-day substitution and causal attribution, identified the city-day versus national-month scope mismatch, and left lineage unverified. The independent guard issued a refusal. No join or causal estimate ran. [Decision and refusal receipt](live-receipt.json)

## Verification and release position

- **Frozen milestones.** Protocol `90b9d34fcf6e0594e0fb0beced56ee16d533edc0`. Executable `5d0b08945b2d2f8186a22bf4393153eee00e5ca0`. The branch starts from the exact historical experiment `f61ac2c6192037f525086fd7c2479f9b2dbc6f13`, which contains UI `38bf6a1c3be77152407246d70be9a8f1ff52cc7b` and definitive technical release `b80fa6d9cb43de6c8269e415c2ad85d2da1491f8`. All three original remote identities matched. No UI file changed. The original assignment PDF was absent from its indexed location and the searched owner/project locations. The prior direct-PDF audit and repository handovers supplied the Track B context. [Assignment audit](../../docs/phase5/03_assignment_requirement_audit.md) · [Historical technical handover at the immutable base](https://github.com/06-aakash-06/axiom/blob/cfd274275cb4f128bc1f7c781703c603ef871f46/artifacts/submission/TECHNICAL.md)
- **Focused regression.** 55 tests passed in 25.172 seconds across the controller, original fuel workflow, economic mechanisms, statistical and diagnostic verification, Graph Reader, graph governance, semantic bridge, compiler and workstation. The compact UI independently returned HTTP 200 on Overview, Explore, Investigation, Graph and Semantic. The controller tests cover complete, open partial, explicitly bounded partial, clarification, refusal and multiple admissible actions.
- **Model-free preflight.** The approved path and quote, sign reversal and Transport accounting all verified before live inference. A separate Kerala Rural Tomato CPI objective rejected early finish, replayed its September–October accounting, and admitted completion. In that case the current index was the larger term. No fuel sourcing or association obligation applied. [Preflight and separate CPI receipt](preflight-receipt.json)
- **Compact gate.** The unchanged runner exited 1, with 27 baseline passes, F03 as the only lost baseline pass, 8 blocked, 1 not executed and 1 not applicable. I02 and I03 are the two preserved historical failures outside baseline scoring. Setup took 4.798 seconds. The five capture checks and six-reference historical fuel replay passed, with zero model calls and new decisions. All eight blocked cases retained their frozen status. [Exact compact gate output](compact-acceptance.json) · [F03 supplemental review](F03-REVIEW.md)
- **Eight mandatory values.** All India Combined General September 2026 final **109.49 / 5.54%** and October provisional **110.05 / 6.09%**, All India Combined Food and Beverages October **112.78 / 8.51%**, and Tamil Nadu Combined General October **111.01 / 7.29%**. The archive and matching pinned API values replayed. [Compact receipt](compact-acceptance.json)
- **Inference accounting.** Five of five allowed requests submitted and returned, with zero retries or failures. Ollama 0.33.0 served the installed Ministral 3 8B Instruct 2512 Q4_K_M under the shared lock. Provider telemetry totals **8,080 input tokens**, **154 output tokens**, and **40.934 seconds** across five calls. Zero hosted requests, downloads or charges. All request hashes were recomputed from the saved prompt, schema and local provider settings, and all five raw responses reproduced the recorded decisions. [Provider receipts](live-receipt.json)

To recheck the live tools with zero model calls, use the authorized full-data checkout and historical approved graph as read-only inputs:

```sh
AXIOM_DATA_ROOT=/path/to/authorized/full-data/Intern-2 \
  python -m scripts.complete_agentic_slice preflight \
  --work .axiom/complete-agentic-slice/reviewer-preflight \
  --reviewed-store /path/to/historical-approved/semantic.sqlite
```

**Submission recommendation.** Include the recorded trace as a supplemental Track B demonstration alongside the definitive release. Keep the technical submission and verified UI as the release basis. The inherited F03 result is still red under the frozen policy, and this authored repeat supplies no independent release acceptance or new comparative result.
