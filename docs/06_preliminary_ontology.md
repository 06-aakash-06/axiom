# 06 Preliminary ontology

The model centres on a series observation identified by a statistical context, with independent provenance and evidence. A versioned YAML/JSON schema, relational joins and a graph can all represent the same model.

| Type | Minimum attributes | Example |
|---|---|---|
| Publisher, dataset, series | stable identity, owner, dataset family, base, construction regime, frequency | NSO → CPI → 2024 Current; NSO → CPI → 2024 linked Back |
| Statistical context | series, geography/version, sector population, classification/version/node, calendar | India, Combined, General, monthly |
| Category | namespace, code, level, parent, official label, scoped aliases | `01` Food and beverages → `01.1` Food |
| Reference period | start/end, frequency, calendar and Fiscal Year convention | Calendar October 2026 |
| Observation | context, period, measure, units/value/precision, imputation, status-assertion reference | 110.05 index at base 2024; 6.09% YoY |
| Weight | geography, sector, node, reference basket, share denominator, applicability, provenance | Combined food and beverages share in India combined, HCES 2023–24 |
| Release and edition | observed as-of, publication timestamp, notice, provisional/final scope, supersession | 12 November 2026 release |
| Artifact and span | URL, retrieval time, content digest, section/page/row or API params | Annexure I, PDF p. 6; API `page=1` source array row |
| Calculation | operation, input observations, output unit, lag, rounding envelope, version | Ratio with 12-month lag; fixed-weight division contribution |
| Evidence claim and study | predicates, scope, confidence, identification method, citation, assumptions and limitations | RBI oil-price pass-through research; India; period/regime required |

## Relationship inventory

| Class | Predicate examples | Evidence and constraints |
|---|---|---|
| 1. Factual | publisher **publishes** dataset; API field **reports** observation; release **asserts status**; observation **has reference period**; release row **supersedes** earlier row | Preserve source documents and exact span. API retrieval time is evidence of access only. If editions share a value, retain both provenance paths. |
| 2. Hierarchy | class **child of** group; item **child of** subclass; state/UT **in geographic scope of** India | API filter ancestors and official Annex 5.3d give category edges. Use independent state/UT geography authority where mapping beyond national inclusion is needed. Sector is a cross-cutting partition. Geography membership alone does not prove a valid rollup. |
| 3. Mathematics | divides **partition** basket; observations **roll up with** applicable weights; observation **has lag comparator**; **derived from** paired results; linked general **has bridge factor** | Requires official formula, disjoint scopes, full coverage and compatible vintage/series. Record operands and units. Source does not publish generic transitive aggregators. |
| 4. Empirical association | series pair **co-moves in** study window at lag k | Estimate as a time-bounded statement with transformation, sample size, uncertainty, significance policy and diagnostics. No association edge is asserted solely from overlap. |
| 5. Externally supported mechanism | international crude **may raise** domestic retail fuel through pass-through; fuel input costs **may affect** freight prices | Reference RBI and include exchange rate, tax policy, market structure and price controls as modifiers. Evidence concerns a mechanism under stated scope. |
| 6. Unverified hypothesis | October crude changes **caused** a specified share of October headline inflation | Mark as hypothesis with counterfactual, competing explanations and evidentiary prerequisites. A QA response should decline a point causal estimate from this bundle. |

## Document links and provenance

An answer about October Food and beverages resolves its CPI context to the API category, retrieves the observation and links it to the November release Annexure I row. It links the weight and formula independently to the workbook and Expert Group §4.6.2. An as-issued answer about August headline uses two release rows with different publication times and status assertions. Linking uses a namespaced category code where available or a vetted match on series, period, geography, sector and section; retain match method. Narrative material can corroborate exact values or explain formulas, index policy or a mechanism. The release CFPI value has a dedicated series concept.

Use versioned edges for aliases and externally sourced mappings, especially CPI to WPI product or freight/service concepts. The mapping must carry direction, exact/partial status and original definitions. Coincident codes and similar words provide candidate matches for review. [API schema](https://esankhyiki.mospi.gov.in/layout/swagger_user_cpi.yaml) · [Official methodology and Annex 5.3](https://mospi.gov.in/uploads/documents/documents/1769772756099-1769670534541-Export_report_CPI_%281%29.pdf) · [October release](https://mospi.gov.in/uploads/latestreleasesfiles/1794480048335-Press%20Release%20of%20CPI%20for%20October%202026%20.pdf) · [RBI pass-through research](https://www.rbi.org.in/Scripts/BS_ViewBulletin.aspx?Id=23516)
