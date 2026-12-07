# 06 — Executive handover for the next design review

## Recommendation

Use the Tamil Nadu transport/fuel chain as the primary bounded multi-source demonstration if the reviewer accepts Chennai city prices as contextual evidence for Tamil Nadu CPI. It has actual MoSPI WPI crude, PPAC Chennai pump-price and frozen Tamil Nadu CPI observations. The evidence does not show same-month crude-to-pump-price pass-through in Sep–Oct 2026; it can explain the YoY Transport rate change mechanically and show where evidence stops.

Tamil Nadu Combined Transport CPI rose from index 105.30 in Sep 2026 (final) to 105.45 in Oct (provisional); published YoY rose 4.59%→5.31% (+0.72 pp). The personal-transport-fuels subindex remained 106.60 and 6.88% YoY. National WPI Crude rose 6.18% month to month, while Chennai petrol (Rs.107.77/litre) and diesel (Rs.99.55/litre) were unchanged for every day of both months.

Fallback if the reviewer requires an individual food commodity: Kerala onion CPI plus Kerala DES onion big/small monthly prices. This is the strongest state/item overlap but has an unresolved grade-to-CPI mapping and no upstream arrivals/wholesale evidence. CPI Onion index was 142.39 / YoY 117.96% in Sep final and 138.01 / 120.01% in Oct provisional. DES big onion fell Rs.61.46→59.80/kg; small onion rose Rs.102.90→119.62/kg. Brinjal is a valuable contradiction guardrail: CPI YoY rose 1.42%→2.47%, while DES price YoY changed +1.65%→-3.37%.

## Evidence status

- Strongest multi-source mechanism diagnostic: WPI Crude Petroleum item code 1204010001, 22 national monthly records Jan 2025–Oct 2026; PPAC Metro RSP PDF with 3,431 daily rows from 2017-06-16 to 2026-11-06 and complete target days; and CPI TN Combined indices for Transport 07, Fuels/lubricants 07.2.2 and Passenger transport services 07.3.
- Strongest state/item price match: Kerala DES dataset 86, public CSV, HTTP 200, 166 KB, 2,215 rows and 72 items, monthly May 2024–Nov 2026. All 31 months for Onion big, Onion small and Brinjal are present.
- National onion CPI/WPI is an additional guardrail: national CPI index rose 0.76% month to month and YoY rose 8.09 pp, while WPI onion fell 6.47% and WPI YoY eased 10.94 pp.
- Other MoSPI series retrieved: IIP October, ISP September and SPPI quarterly freight. They do not qualify for item-level state explanation. NAS endpoint returned HTTP 500.
- Blocked/unqualified: AGMARKNET API returned HTTP 400 missing Authorization; NHB returned empty target results in 24 submissions; DCA retail endpoint timed out and historical page presented CAPTCHA; Tamil Nadu DES linked annual report required Google Drive sign-in.
- No source provides a causal estimate of the measured CPI movements. No AGMARKNET/NHB market arrivals or state-level wholesale samples were retrieved.

## Suggested 15-minute design check-in

1. Objective: establish exact CPI facts first, then inspect qualified complementary evidence and stop when the evidence does not support a causal conclusion.
2. Selected layers: B primary, C secondary, A supporting acquisition only.
3. Approach: deterministic typed retrieval/calculation/verification; LLM intent planning and iterative investigation; semantic relationships labelled as hierarchy, mechanism hypothesis or observed association; human oversight for conflicts and causal claims.
4. Primary demonstration: “Did crude-to-pump-price movement appear in Tamil Nadu transport CPI?” Query WPI crude, PPAC daily Chennai petrol/diesel, and TN CPI fuel/transport categories. Show the flat pump/fuel series and slight transport movement; do not call it causal.
5. Fallback: Kerala onion, with onion big and small separate; brinjal as a semantic contradiction test.
6. Exit criteria: exact geography/period/category/sector/release status; source URL/hash/unit and source date; deterministic reproduced values; explicit city/state and measurement limitations; no grade conflation or causal overstatement; named evidence gap; a follow-up query retains state/item context.
7. Clarifications for reviewer:
   - Is Chennai city RSP acceptable as contextual evidence for Tamil Nadu Combined CPI, or is exact state aggregation required?
   - Should the 15-minute demo prioritize the stronger multi-source fuel chain or the reviewer-example onion item?
   - Is a grounded negative result acceptable when no contemporaneous crude-to-pump pass-through appears?
   - Should “Why did YoY inflation rise?” first explain the ratio/base movement and then separately investigate the price level?
   - What evidence threshold and human approval are required before causal language or causal graph edges are used?
   - What source licence, authorized API credentials and refresh expectations should govern the next implementation phase?

## Minimum viable next sequence

1. Ask the reviewer to resolve the primary demo question and whether Chennai-to-state context is acceptable.
2. Preserve the CPI final/provisional state and source versions used in the demo.
3. After design approval, build only read-only retrieval and deterministic calculations for the selected slice, with source citations and semantic scope checks.
4. Include brinjal or national WPI/CPI divergence as a contradiction-handling case.
5. Pursue AGMARKNET or another official market source through a legitimate access route only after actual target observations can be confirmed.
6. Evaluate answer grounding, scope correctness, conflicting evidence and follow-up context on a small held-out question set before broadening dataset coverage.

## Assignment-document note

The referenced internship assignment PDF describes the original CPI-first, three-layer and cause/effect expectations. It gives the original design check-in as 7 Dec 2026 and submission as 14 Dec 2026, 23:59 IST. The current user instruction schedules the next design check-in for 9 Dec; use that updated date.

## Preservation and reproducibility

Repository root was verified as /Users/aakash/Documents/Intern-2. Before Phase 6A, Git reported an unborn main branch and pre-existing untracked project areas (.gitignore, .python-version, README.md, artifacts/, data/, docs/, notebooks/, pyproject.toml, requirements lock files, research/, scripts/, src/, tests/); no commit history existed. After Phase 6A, the same top-level status remains, with new research/phase6a/ files under the authorized research directory. No source, frozen data or prior experiment was intentionally changed.

All seven paths in artifacts/phase4/preserved.sha256 passed the post-run hash check, covering the frozen CPI database and protected Phase 2/3 results. CPI SQLite integrity returned ok. Exact source hashes and retrieval details are in inventory.json, manifest.json, metadata/ and logs/requests.jsonl. The initial manifest-builder run failed on a list-valued NHB aggregate result; the research-only builder was corrected to skip aggregate result lists and then indexed 119 capture sidecars successfully.

Executed analyses: python3 research/phase6a/analyze_kerala_prices.py and python3 research/phase6a/analyze_fuel_chain.py completed. The latter parsed the existing PPAC PDF without changing it. Final JSON and sample path/hash validation passed. A robust app test suite was not run because no application code changed. No paid API, model call, large data/model download, rule approval, commit, push, deployment or source integration occurred.

The checked Python environment lacked requests for the legacy exploratory NHB script; its bounded standard-library replacement was used, and no dependency was installed. No language model was needed for these deterministic feasibility calculations.
