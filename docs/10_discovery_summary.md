# 10 Discovery summary

## What the discovery established

The public eSankhyiki API supplied **1,514,120 CPI observations** on the 2024 base. Current data spans January 2025–October 2026 across India and its 36 states/UTs, up to 358 item codes. The linked national General history adds January 2013–December 2024. The index uses 2024 as its reference year and January 2025 as the start of granular current dissemination. The archived JSON pages have request/response provenance and the clean database retains row links.

**All four assignment checks passed** against the live API and the MoSPI release. October was provisional and the November reference release was scheduled for 14 December 2026. October All India Combined headline was 110.05 and 6.09% YoY. September final was 109.49 and 5.54%. October Food and beverages was 112.78 and 8.51%, while official CFPI food inflation was 8.94%. Tamil Nadu Combined General was 111.01 and 7.29%. Ten releases document January–September provisional and final publications and the October provisional observation. [MoSPI October release](https://mospi.gov.in/uploads/latestreleasesfiles/1794480048335-Press%20Release%20of%20CPI%20for%20October%202026%20.pdf)

Key technical findings include chart-mode weights and pagination, metadata-to-observation code namespaces, 23,208 independently checked item weights, complete parent reaggregation within publication precision, and a stable sparse geographic/category grid. The linked Back series reproduces from legacy indices at one-decimal precision and carries six pandemic rates absent from the matched legacy extract. October division accounting attributes about 3.13 percentage points to Food and beverages, with a small residual against published headline due to input precision. [Official API schema](https://esankhyiki.mospi.gov.in/layout/swagger_user_cpi.yaml) · [CPI methodology](https://mospi.gov.in/uploads/documents/documents/1769772756099-1769670534541-Export_report_CPI_%281%29.pdf)

## Track and architecture recommendation

**Prioritise the semantic track, with connected retrieval and a small data adapter.** CPI already offers rich official discovery, retrieval, hierarchy and weights. The platform can add context resolution, legal statistical operations, release-aware versioning, independently verified calculations and document-backed causal boundaries. Demonstrate three end-to-end questions: approximate division contribution, an as-issued revision, and a crude-oil pathway explanation that quantifies available prices and abstains from claiming a causal share. A 51-case benchmark covers these and the basic retrieval cases.

| Candidate design | Advantages | Trade-offs |
|---|---|---|
| Versioned semantic specification plus local SQL | Simple reproducibility and deterministic joins. Contracts, SQL keys and evidence links are inspectable. | Explicit schema evolution and alias mapping. More cross-dataset traversal may warrant a graph projection later. |
| Knowledge graph with tabular fact storage | Relations, classifications and provenance are navigable, with observations kept efficiently in the fact store. | Adds synchronisation and versioning work; value depends on benchmarked multi-hop benefit. |
| Document-first RAG plus official MCP | Quick baseline, reuses discovery and numerical results. | Loose mapping, fixed page limits and insufficient operand validation unless augmented. |
| Hosted agent over semantic and source tools | Bounded planner can discover dimensions, resolve failure cases and split evidence acquisition from claims. | Model latency and tool-cost variability; needs controlled retries, trace replay and a verifier. |

Use direct official retrieval and a conventional RAG/tool-calling baseline to measure incremental value. Start with deterministic semantic operations and provisional selection of a routing model. Escalate only complex synthesis when measured accuracy and evidence coverage justify the added cost.

## Remaining decisions and limitations

- Confirm whether the demonstration should emphasise revisions and contribution accounting, or include the external fuel pathway as a third example. Set the allowed breadth and acceptance metrics before model selection.
- Agree on how to publish reproducible artefacts and store future immutable release versions, especially if original downloads carry distribution constraints. This workspace includes the frozen snapshot locally.
- The full historical granular release archive and a supported API vintage selector were unavailable. The catalogue XLSX direct paths yielded HTML, while methodology weights and official release tables were captured using other verified official routes.
- The OEA item file host failed certificate verification. eSankhyiki WPI and DPIIT releases provided usable alternatives. PPAC publication samples are available; bulk historical downloads can require sign-in or verification, and monthly national freight costs remain unverified. External-series examples establish compatibility boundaries and evidence pathways.
- Decide how to govern causal hypotheses, document-to-series mappings and abstention in the final evaluation. WPI, IIP, GDP and the PPAC sample improve context. An oil-event causal effect remains unidentified with the available overlap and confounder data.

[Data inventory](02_data_inventory.md) · [Numerical checks](04_data_quality_report.md) · [Ontology](06_preliminary_ontology.md) · [Technical gap analysis](08_existing_systems_and_gap_analysis.md) · [Question benchmark](09_question_answerability.md)
