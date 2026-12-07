# 03 CPI schema and data dictionary

## Source rows and dimensions

| Source field | API type | Clean representation and meaning |
|---|---|---|
| base_year | numeric string | Integer `base_year`, 2024 for every acquired CPI row. Anchor for a published series. |
| series | string | `Current` or `Back`. Back contains linked national general history and has distinct provenance. |
| year, month, month_code | string, string, integer in chart mode | ISO calendar month `period`; month number checked against the metadata label. |
| state, sector | strings | Both source labels retained. Geography and sector IDs resolve against 2024 metadata. |
| division, group, class, sub_class, item | strings or null | Deepest non-null field is the record level. Parent labels remain in the category dimension. Null descendants on aggregate rows are structural. |
| code | dotted string or null | Published classification code. Keep leading zeros and punctuation. The general row has no code; it receives the local identity `GENERAL`. |
| index | decimal string or null | Integer hundredths in `index_centi`; `index_value` exposes the index at ordinary display scale. |
| inflation | decimal string or null | Integer hundredths of a percentage in `yoy_centi`; `yoy_percent` exposes the published percentage. |
| weight | precision decimal string or null in chart mode | `weight_text` preserves published precision. These weights are shares of the national combined basket on a 100 scale. Normalize by the sum of weights in the target aggregate. |
| imputation | `Y`, `N` or null | Item-level publication marker. Null remains null. Release vintage is a different dimension. |
| release status | absent in rows | `release_status_evidence` stores documented status by month and evidence scope. An as-issued value is available only when captured in `release_observation`. |

The chart and ordinary APIs use the same observation identity with different column availability and filtering semantics. A candidate snapshot key is `(base_year, series, period, geography_id, sector_id, category_code)`. Add publication ID or snapshot ID for vintage-aware storage. `(page_id, source_row)` pins each row to the original 1-based position inside the page's data array. Keep raw data as the authority for unresolved conflicts and nonstandard values.

## SQLite relations

- `observation` joins `geography`, `sector`, `category` and `source_page`; `cpi` is the readable view. `source_page` ties query, time and SHA-256 to the raw response. `issue` identifies unsupported values and unmatched labels with the same page and row reference.
- `category` uses published dotted identifiers with a parent derived from the source hierarchy and checked against Annex 5.3d. `filter_category` uses API filter IDs with explicit parent filter IDs. These ID domains are distinct. The personal care/miscellaneous division is displayed with code `13`; consult metadata for its filter ordinal. A label alone can be ambiguous, and a label match across levels, source versions or jurisdictions requires review.
- `published_item_weight` includes both weight denominators, workbook identifiers and explicit ancestor codes from [Expert Group Report Annex 5.3 workbook](https://www.mospi.gov.in/uploads/documents/documents/1769670019171-Annex_5.3.xlsx), sheet 5.3d. Its state ID domain differs from the API. Match names and verify identity or use a maintained crosswalk. The workbook cells preserve the XLSX numerical value through Python's spreadsheet reader.
- `release_observation` keys by publication date, reference month, geography, sector and category. It has verbatim decimal values and PDF page evidence. CFPI is present here as its own press-release series. The June edition uses the official PIB HTML table, with a null PDF page. `release_status_evidence` stores documented month-level labels, including where the figures explicitly identify headline or CFPI.
- Supporting outputs and URLs are detailed in [Inventory](02_data_inventory.md). Machine-tested cardinalities and dependencies are in [Quality](04_data_quality_report.md).

[Official CPI API schema](https://esankhyiki.mospi.gov.in/layout/swagger_user_cpi.yaml) · [Official methodology](https://mospi.gov.in/uploads/documents/documents/1769772756099-1769670534541-Export_report_CPI_%281%29.pdf)
