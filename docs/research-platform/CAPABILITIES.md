# Dataset operations and question catalogue

The case IDs refer to the [50-question frozen suite](../../tests/research_acceptance/questions.json) and the [separate supplemental suite](../../tests/research_acceptance/supplemental.json). The matrix lists demonstrated operations. Structured scope exposes the same plan validation. Its unit, population, native edition and capture selectors help disambiguate exact questions.

| Dataset | Verified factual retrieval | Time series or summary | Level and percent comparison | Additional verified analyses |
|---|---|---|---|---|
| MoSPI CPI | C01, C03 | C04 | Same-index cross-state comparison C05 | Published inflation C06, Current CPI accounting C07, monthly association and sensitivity X01, X02 |
| OEA WPI | W01, W07 | W03, S02 | W02, W05 | Derived YoY inflation W04, publisher W08 |
| PPAC retail fuel | P01, P02 | P04, S08 | P03, P05, S03 | City-day execution in the specialized Transport workflow |
| Kerala DES #85 | M01, M02 | S04 | Market-centre comparison M03, endpoint change S05 | Point availability varies by centre and commodity; M04 and M05 record unavailable periods |
| Kerala DES #86 | D02, S06 | D01, D03 | D04, D05 | Publisher D07, monthly CPI associations X01, X02 and S09 |
| Kerala Agricultural Statistics | A01, A02, A06, S07 | Native monthly farm-price series are exposed in structured scope | Same crop-year and measure across districts A03 | Native annual areas, production and yield retain distinct dimensions and denominators |

## Questions and scope

- **CPI.** Name the category, geography and population. Name the edition when both Current and Back match. Current is the captured base-2024 monthly series. For the published year-over-year rate, ask for inflation.
- **WPI.** Name the native item or aggregate. Where the targeted and full WPI captures overlap, use the explicit phrase “full capture” or choose a capture in structured scope. “All Commodities” binds to the top-level Wholesale Price Index label. A WPI inflation question uses the same month one year earlier within the same capture.
- **PPAC.** Name the metro city and fuel, and use a full date for daily observations. Compare compatible city retail quotations. Monthly means require complete calendar-month coverage.
- **Kerala #85.** Use the market-centre and a native commodity name or variety. For example, “What was DES #85 Arecanut Ripe in Chengannur in October 2026?” Geography differences must retain the same native commodity and unit.
- **Kerala #86.** The capture's geography is statewide Kerala. “Show DES #86 Carrot prices from January 2026 to June 2026” requests six monthly observations. City and district breakdowns require a different explicitly selected source with a valid native scope.
- **Agricultural Statistics.** Use the crop year for annual area, production and yield. “Compare Kerala Agricultural Statistics 2024-25 Coconut yield in Alappuzha and Kollam” compares district yield in nuts/hectare. Monthly Table 15 farm prices have separate identities and units.
- **Cross-series work.** Ask for the correlation or sensitivity of same-month percentage changes. Use two compatible positive level series, a matching geography and a complete window with at least six paired changes. The transformed series retain their publisher and measurement notes.
- **Semantic navigation.** “Who publishes Statewide Essential Prices?” requests publisher metadata and a graph-versioned lookup. Use the Knowledge workspace to inspect graph relationships and review state. The app labels raw capture/data bindings independently from published cross-source relationships.

The engine can withhold a comparison when scopes differ. It keeps missing months visible and makes the baseline, period order, calculation and units inspectable.
