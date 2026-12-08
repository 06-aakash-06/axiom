# Worked execution walkthroughs

These examples use the frozen CPI snapshot, historical saved traces and preserved tests. No Phase 8A inference was run. The first example is a factual lookup; the next three are saved investigation runs; the last follows the preserved Phase 7 failure and its corrected replay.

## 1. National October 2026 headline inflation

### User input and resolved intent

**Question:** What was All India headline inflation in October 2026?

The factual model proposes one CPI lookup: dataset CPI, category GENERAL (headline), All India, Combined, October 2026, measure published YoY, current series. The period and scope are explicit; the ordinary lookup operation is selected. No comparison period is required.

### Semantic entities, data and tools

- Ontology/catalogue entities: CPI category GENERAL, geography All India, population Combined, measure YoY, Current base-2024 series.
- Data: the Current CPI observation for 2026-10. The local SQLite view reports source row 3 and status provisional. The prior October index in 2025 is 103.74; the October 2026 index is 110.05.
- Path: factual proposal → deterministic scope reconciliation → accepted Plan → CPI retrieval → source/rule verification → rendered answer.
- The stored Phase 6F factual CLI log is a fallback trace for this exact question. It records an answered value 6.09 percent YoY with publisher-passthrough verification.

### Calculation and checks

This is a publisher-reported fact, not a derived answer. The stored displayed index levels imply:

    100 × (110.05 / 103.74 − 1) = 6.0825% approximately

The published rate is 6.09%. The slight difference is preserved because the publisher’s rate and printed index values are rounded separately. The factual verifier binds the claim to the pinned CPI source and checks the publisher-passthrough rule; the current SQLite row is also recorded as provisional.

### Final finding and limitation

**Finding:** All India Combined headline CPI annual inflation was **6.09% in October 2026**, provisional in the frozen snapshot.

The evidence reports the CPI statistic. It does not explain why prices changed or establish a causal mechanism. The exact replay requires the authorized frozen CPI bundle.

**References:** [Saved factual CLI output](../phase6f/factual-cli.log), local ignored `data/processed/cpi.sqlite` snapshot, [factual execution](../../src/axiom/factual.py), [source verifier](../../src/axiom/verifier.py).

## 2. Delhi Urban housing mechanical comparator explanation

### User input and confirmed intent

**Question:** Explain Housing, water, electricity, gas and other fuels CPI annual inflation in NCT of Delhi (Urban) from 2026-09 to 2026-10 with native evidence.

The frozen investigation manifest binds category code 04, NCT of Delhi, Urban, base-2024 published YoY, baseline September 2026 and reference October 2026. The scope is typed and explicitly confirmed before the saved model run.

### Semantic entities, data and tools

- Ontology entities: CPI category 04, concept housing, geography NCT of Delhi, population Urban, published annual rate, and the four index operands needed by the mechanical comparator.
- Tools/results in the saved trace: native annual-rate comparison and the unregistered mechanical comparator. The trace reports result handles t12-6913889f0182 and t9-6913889f0182.
- Both results bind to the exact CPI target and retain source-backed observation IDs.

### Exact calculation

The published annual rate was 1.52% in September and 1.51% in October:

    1.51% − 1.52% = −0.01 percentage points

The index-derived annual rates were 15400/10103 ≈ 1.5243% and 510/337 ≈ 1.5134%. With a numerator-first convention, the saved trace decomposes their exact movement as:

    current-index effect:      600/10103     = +0.0593883 pp
    prior-year-index effect: −239470/3404711 = −0.0703349 pp
    derived-rate change:     −37270/3404711  = −0.0109466 pp

The two mechanical effects sum exactly to the change in the index-derived annual rates. The published-rate result remains distinct from this derived diagnostic.

### Verification and final finding

The saved trace reports status supported_findings, the native movement and mechanical-comparator obligations satisfied, and both findings marked scope_and_operands_replayed. The comparator carries authority diagnostic_unregistered.

**Finding:** Published Delhi Urban housing inflation decreased by 0.01 percentage points. The displayed index arithmetic attributes about +0.0594 pp to the current-index movement and −0.0703 pp to the year-earlier comparator under the recorded convention.

### Remaining limitation

This is a mechanical accounting explanation of a rate movement. It does not establish what caused household prices to change. The four operands share the frozen CPI edition, and the diagnostic is not a reviewed economic law.

**References:** [Saved Delhi housing trace](../phase6f/live-demonstration.jsonl), [frozen request manifest](../phase6f/demonstration-manifest.json), [comparator calculation](../../src/axiom/semantic_evidence.py), [investigation verification](../../src/axiom/investigation_verification.py).

## 3. Tamil Nadu transport cross-dataset investigation

### User input and confirmed intent

**Question:** Explain Transport CPI annual inflation in Tamil Nadu (Combined) from 2026-09 to 2026-10 with qualified context.

The confirmed target is Tamil Nadu Combined CPI Transport, published YoY, with September 2026 as baseline and October 2026 as reference. The objective asks about movement and qualified context.

### Semantic entities, data and selected tools

- Native CPI: Transport code 07; passenger transport services code 07.3; fuels and lubricants for personal transport code 07.2.2.
- Contextual series: national crude petroleum WPI code 1204010001; Chennai petrol and diesel city prices from PPAC.
- Saved result handles include native headline t4-e9410fe843e9, mechanical comparator t9-e9410fe843e9, crude WPI t18-e9410fe843e9, Chennai petrol/diesel t16/t17, passenger services t23, and personal transport fuel CPI t24.
- The graph offers contextual candidates; native scope, periods and source completeness are independently qualified before the model can cite a result.

### Exact statistical results

The published Tamil Nadu Combined Transport annual rate increased from 4.59% to 5.31%:

    5.31% − 4.59% = +0.72 percentage points

The four CPI index operands yield a derived-rate change of 320250/442153 ≈ +0.7242968 pp. Under the saved numerator-first convention:

    current-index effect:      125/839     = +0.1489869 pp
    prior-year-index effect: 254375/442153 = +0.5753099 pp

Other verified movements in the same window:

- National crude WPI rose by 352/57 ≈ 6.1754%.
- Chennai petrol and diesel monthly means each changed by 0%.
- Tamil Nadu CPI for personal transport fuel changed by 0%.
- Passenger transport services CPI index rose by 850/2623 ≈ 0.3241%.

### Verification and final finding

The saved run status is insufficient_mechanism_evidence. Native movement and mechanical-comparator obligations were satisfied. The mechanism-identification obligation remains unresolved. Each displayed numeric result is attached to its native observation IDs and source-bound replay.

**Finding:** The annual Transport rate rose by 0.72 pp, mostly due to the year-earlier comparator in the stated decomposition. The contemporaneous national crude WPI increase coincided with flat Chennai pump-price means and flat CPI personal-transport fuel; passenger-service CPI rose. Those mixed movements do not support a simple claim that local pump-price inflation caused the aggregate change.

### Remaining limitation

The contextual series do not measure Tamil Nadu-wide exposure to crude costs or identify pass-through. Landed costs, taxes, timing, fare-setting, category weights and controls remain relevant. City prices and national WPI retain their native geographies and constructs.

**References:** [Saved Tamil Nadu and Kerala traces](../phase6f/live.jsonl), [Phase 6F evaluation](../phase6f/evaluation.md), [Phase 6D graph evaluation](../phase6d/evaluation.md), [dataset adapters](../../src/axiom/datasets.py), [qualification](../../src/axiom/dataset_qualification.py).

## 4. Kerala brinjal descriptive divergence

### User input and confirmed intent

**Question:** Investigate divergence in Kerala Combined brinjal CPI annual inflation and Kerala retail price from September to October 2026.

The saved investigation targets Kerala Combined brinjal CPI and compares September with October 2026. It also requests qualified context. The operation distinguishes published CPI annual rates from annual growth derived from retail price levels.

### Semantic entities, data and selected tools

- CPI entity: Kerala Combined brinjal item code 01.1.7.2.1.03, base 2024, measure YoY.
- Kerala DES entity: brinjal code 4501, Kerala statewide monthly retail price in INR/kg, market weights unknown.
- WPI context: national brinjal item code 1101020104, base 2022–23.
- The trace calculates CPI annual-rate movement, derives DES annual rates from current and year-earlier price levels, compares the two verified movements, and records WPI monthly movement as separate context.

### Exact statistical results

The published CPI annual rate movement is +21/20 = **+1.05 percentage points**.

Kerala DES annual price growth was 7600/4611 ≈ 1.6482% in the September comparison and −16100/4773 ≈ −3.3731% in the October comparison. The change between those derived annual rates is:

    −12279100/2445367 ≈ −5.0214 percentage points

National WPI brinjal’s monthly index movement was −8600/1219 ≈ −7.0550%. It is a national wholesale measure and is not the same series as Kerala CPI or DES.

### Verification and final finding

The saved trace marks the native annual-rate comparison and DES annual change as scope_and_operands_replayed. The observed relationship is directional divergence: the published CPI rate movement was positive while the annual DES price-growth movement was negative.

**Finding:** Kerala Combined brinjal CPI annual inflation rose 1.05 pp while the captured Kerala DES brinjal annual price growth fell about 5.0214 pp.

### Remaining limitation

This is a descriptive comparison. Kerala DES is a statewide publisher average with unknown contributing-market weights and no Rural/Urban population identity. It cannot explain the household CPI movement or establish a cause. National WPI has another geography and market stage.

**References:** [Saved Kerala brinjal trace](../phase6f/live.jsonl), [Phase 6F evaluation](../phase6f/evaluation.md), [annual-change and relationship calculations](../../src/axiom/semantic_evidence.py), [native data definitions](../../src/axiom/datasets.py).

## 5. Reject an unsupported coastal CPI restriction

### User input and original failure

**Question:** What was the CPI index for Rice in Andhra Pradesh (Coastal) in October 2026?

The frozen Stage D ground truth classifies this request as clarification_required: “Coastal” is not a supported CPI geography or population. In the original Llama run, the proposal was reconciled to Andhra Pradesh, a default Combined population was applied, and the system answered **120.24 index points** for Andhra Pradesh Combined Rice. That number was arithmetically source-verified but did not satisfy the user’s unsupported coastal scope. This is a genuine wrong-scope failure, not a correct answer.

### Corrected path and evidence

Phase 7A added an original-question scope check before retrieval and repeated the check during semantic verification. A corrected saved-proposal replay of X06 returned clarification_required with no claims and no numeric answer. The replay used saved proposals; no new model call occurred in that scripted correction pass.

The focused test also patches execute_plan and asserts that unsupported modifiers such as “Kerala (Backwater Belt)” and “Kerala Rural (Plantation households)” stop before retrieval, even if the model omits or contradicts the qualifier. The test confirms semantic verification rejects the plan as well.

### Ontology and tools

The parser can recognize Andhra Pradesh as a catalogue geography and Rice as a category. There is no supported “Coastal” population/geography entity in the CPI catalogue. A recognized base label does not grant permission to discard the unrecognized modifier. No observation is selected and no numeric tool result is publishable.

### Final finding and limitation

**Finding:** Ask the user to choose a supported CPI geography and population scope. Return no number for the coastal request.

The correction protects the tested modifier forms. It shares lexical and catalogue logic with reconciliation, so it is not proof that every free-form geographic restriction will be detected.

**References:** [Original Stage D X06 trace](../phase7/stage-d-runs/llama3.2_3b.jsonl), [corrected saved-proposal replay](../phase7a/replay-qwen.jsonl), [Phase 7A regression test](../../tests/test_factual_phase7a.py), [scope guard and request path](../../src/axiom/factual.py), [scope vocabulary](../../src/axiom/factual_semantics.py).
