# Realised data and semantic interface

![Phase 9B economic data model](diagrams/economic-data.svg)

[Diagram source](diagrams/economic-data.dot)

## Data authority

The existing CPI database and raw release archive remain the value authority for CPI. The existing PPAC adapter reads a checked posted PDF. The new complementary SQLite database owns native DES 85 and 86, WPI and agricultural capture records. The original application retains the Phase 6C frozen WPI and DES adapter paths as deterministic evidence for prior investigations. The shared Phase 9B interface extends the original `Series` and `Observation` types and delegates CPI and PPAC point retrieval to `FrozenDatasets`.

The complementary schema has four tables.

| Table | Identity and contract |
| --- | --- |
| `capture` | One dataset snapshot identified by the dataset and sorted artifact identities. A WPI snapshot includes the exact catalogue required to bind IDs. |
| `artifact` | Capture ID and artifact ID, plus official URL, local path, SHA-256, byte length, retrieval timestamp and known source version. Artifact identity excludes machine-specific filesystem paths. |
| `series` | Hash of dataset, native code, exact geography, population, frequency, calendar, measure, unit, base, native edition and statistical aggregation. Scope metadata and exact labels travel with each descriptor. |
| `observation` | Capture ID, series ID and period form a unique key. Each slot references an artifact and locator, with the native decimal or SQL NULL, publication status and source-specific fields. A second unique key prevents duplicate artifact locators within a capture. |

Each ingest verifies local artifact hashes, validates source scope and dates and writes a single SQLite transaction. Duplicate source keys or malformed rows cause rollback. Replaying the same manifest is a no-op. Each new capture gets its own ID, and previously ingested captures remain queryable. When multiple captures exist for a dataset, a point, history, coverage or intersection read requires an explicit capture. Catalogue browsing can show the union or a single capture.

The model keeps country, state, district, centre and city scopes in a typed `Geography` path. Dataset 85's native market path uses India, Kerala, district and centre. State and district rows have different level and path keys. Units such as `INR/4.54 kg` retain the literal source denominator and its interpretation basis. A currency amount with an unknown denominator remains available with an unknown unit. There is no numeric currency or denominator conversion during ingestion.

A descriptor has independent fields for native category hierarchy, family, variety or brand, population, sample definition, method, aggregation, market class, transaction stage and measurement. For DES, variants and grades are preserved in the exact label and separate code. Dedicated family and grade fields are unknown when the publisher supplies no structured fields. WPI family and hierarchy come from its official catalogue. `proposed_semantic_identity` is reserved for a separate semantic proposal; native keys bind source evidence.

`unknown` means source metadata could not establish the dimension. `not_applicable` denotes a dimension outside the statistical construct, such as index base for a currency price. Missing source slots stay NULL, and a valid source-reported zero remains zero. Point retrieval returns an exact `Fraction` with locator, source digest, retrieval time, capture, edition when known, and transformation description. The CLI serializes fractions as numerator and denominator.

CPI's `Current` and `Back` distinguish native series at base 2024. The release archive supports edition-specific point retrieval in the Current series. The default coverage and history refer to the frozen CPI snapshot. Existing archive-only CPI operations remain available through the original application plans.

## Read interface

All operations take native descriptors and typed filters from [economic_catalogue.py](../../src/axiom/economic_catalogue.py). Dataset IDs are `cpi`, `kerala_market`, `kerala_des`, `wpi`, `kerala_agriculture` and `ppac`.

| Call | Input and output |
| --- | --- |
| `datasets()` | Publisher, source and documentation URLs, construct, grain, limitations and local availability |
| `captures(dataset)` | Immutable capture IDs, their retrieval times and artifact counts |
| `capture_artifacts(dataset, capture)` | Complementary hashes, URLs, byte sizes, retrieval times and source versions, including catalogue dependencies |
| `series(SeriesFilter(...), limit, offset, capture)` | Page of `EconomicSeries` with an optional next offset. Exact filters include code, full geography, frequency, population, measurement, unit, base and native edition. `label_contains` is discovery text search. |
| `summarize(scope, limit, offset, capture)` | Bounded LLM-readable catalogue page with native identity, scope and missing dimensions |
| `resolve(scope, capture)` | Exactly one series, or an error for an absent or ambiguous scope |
| `retrieve(series, period, capture, publication_edition)` | A source-bound observation or a coverage error. Publication selection is available for archived Current CPI facts. |
| `history(series, start, end, capture, limit)` | Ordered, bounded observed values. The default cap is 120 and the maximum is 400. |
| `coverage(series, start, end, capture)` | Observed and missing periods on the native calendar. `source_missing` identifies explicit null cells within missing periods. Supplying an expected interval reveals leading and trailing gaps. |
| `intersection(left, right, left_capture, right_capture)` | Exact geography equality and exact common observed periods at compatible calendar and frequency |
| `validate_artifact(observation)` | Recheck the raw evidence bytes against the recorded digest. The full Phase 9B audit separately reconciles values and source rows. |

A typical cross-source inspection starts with metadata and then narrows to two native series.

```python
from src.axiom.economic_catalogue import EconomicCatalogue, SeriesFilter
from src.axiom.economic_model import Geography
from src.axiom.economic_qualification import assess

data = EconomicCatalogue()
india = Geography("national", ("India",))
kerala = Geography("state_or_ut", ("India", "Kerala"))

print(data.summarize(SeriesFilter("kerala_des", label_contains="coconut"), limit=10))
state = data.resolve(SeriesFilter("kerala_des", code="Coconut oil(Loose) (Kg)", area=kerala))
bulk = next(c.id for c in data.captures("wpi") if c.artifacts == 127)
national = data.resolve(SeriesFilter("wpi", code="1301040010", area=india), capture=bulk)
overlap = data.intersection(state, national, right_capture=bulk)
qualification = assess(state, national, overlap)
print(len(overlap.periods), overlap.exact_geography, qualification.status)
```

Publication qualification reuses `VintagePolicy` and `assess_vintage` from the investigation layer. Use `publication_qualification(rows, policy=...)` when observations need an explicit finality or vintage requirement. Use `assess` with the typed series and their actual intersection for measurement compatibility. It returns reasons as dimension mismatches and unknown metadata. Exact co-occurrence is a coverage result; eligibility for comparing levels requires the statistical dimensions and product identity to support that comparison. The optional approved identity input is reserved for evidence-backed semantic decisions and defaults to false.

## Phase 9C integration points

- Use the catalogue to discover source datasets and native scopes and retrieve only the selected histories. Bind candidate evidence to stable series and observation IDs, explicit capture IDs, exact geography and the existence of a compatible calendar.
- Use the current [ontology](../../src/axiom/semantic_ontology.py) for typed node and edge semantics, [graph](../../src/axiom/graph.py) for traversal and [semantic review](../../src/axiom/semantic_review.py) for the existing proposal governance patterns.
- The existing ontology `Kind.SERIES` validation uses the older `Request` and `series_id` representation. Extending its series binding is the Phase 9C integration step. Use `EconomicSeries.id` plus full native geography and an explicit capture reference. The legacy label-based geography key carries insufficient district context for market centres.
- Derive structural relationships from official category IDs and geography paths. Keep semantic equivalence and economic relationships in proposal and review records. The foundation already supplies qualification and provenance for testing those proposals.
- Market transaction stages and quantities are unavailable and WPI as-issued revision metadata is unbound. Any later discovery should carry these evidence gaps along with temporal counts and native scopes.
