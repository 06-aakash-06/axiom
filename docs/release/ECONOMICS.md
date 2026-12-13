# Economics, sources and statistics

## Start with what the number measures

The Consumer Price Index (CPI) tracks price change for a defined household consumption basket. The Wholesale Price Index (WPI) tracks prices at a different transaction stage. “Petrol” in CPI and “Petrol” in WPI therefore names related products measured in different populations, baskets and price settings. A matching label alone does not authorize a join.

An **index level** is a weighted basket price measure relative to a reference base. A **year-over-year rate** compares the current index with the index twelve months earlier:

```text
100 × (index[t] / index[t-12] - 1)
```

An index of 110.05 is not an inflation rate of 110.05%. The October 2026 All India Combined General observation in the captured release is index 110.05 with a published year-over-year rate of 6.09%, provisional. September is final at 109.49 and 5.54%.

## Baskets, weights and base years

The index base sets the reference scale. Basket weights represent expenditure shares for a specific population and base period. A published aggregate can be rounded and derived from item indices and weights. For that reason:

- use the source's exact category and geography codes;
- do not infer an item's aggregate contribution from its own inflation rate;
- preserve the publication's base year and release edition;
- compare compatible series and periods before computing a difference.

Category membership in an official classification does not prove a complete numerical decomposition. A partial set of child categories cannot reproduce the parent index.

## Release vintages and provenance

Statistics can be revised or labeled final versus provisional. Axiom retains release edition and source identity with an observation. Current API values and an archived “as issued” publication answer different questions. A source hash verifies captured bytes, while a row, page or cell locator identifies where the value came from inside those bytes.

The compact reviewer path reproduces eight CPI index/rate values from four scope-period pairs. Its pinned public inputs include five source files. It does not restore the private full-data research bundle.

## Statistical association and sensitivity

The saved economic study compares same-month percentage changes in national WPI Petrol and CPI Petrol over January 2025 through October 2026. Pearson correlation is `+0.045443` across 21 aligned changes. Omitting the preselected influential June 2026 pair yields `-0.032456` across 20 changes. Both estimates are close to zero and the sign changes. This describes one captured window; it does not show that the series are unrelated in every lag or setting, and it does not estimate causation.

The historical CPI movement screen uses 71 pre-pandemic baseline changes and 36 scan changes. Its primary scaled-MAD rule flags 0 of 36. A calendar-month sensitivity flags April 2020, September 2020 and May 2021 (3 of 36). These are retrospective leads for review, not calibrated alerts or forecasts.

## Accounting versus causes

Transport CPI's index-derived YoY rate rose from 5.0069% to 5.8443% from September to October 2026, a change of about `+0.8374` percentage points. Under the study's numerator-first convention, `+0.1880 pp` comes from the current-index term and `+0.6494 pp` from the prior-year comparison-base term. The exact rational terms reconcile before rounding.

This decomposes Transport's own index-derived rate change. It does not allocate a Petrol item contribution. An economic mechanism packet describes a possible freight-cost pathway, but the pathway is analyst-curated and pending review. No dated freight exposure, event counterfactual or exact CPI input lineage establishes an October causal effect.

## Guided exercise

Run `scripts/compact_reviewer.sh`. Find the October All India General row and say aloud: (1) index level, (2) rate, (3) edition, (4) geography and population. Then compare it with September. Expected: index 110.05 versus 109.49; published YoY rate 6.09% provisional versus 5.54% final. The difference is 0.55 percentage points between published rates, not 0.55 percent growth in the index.

Self-check: What extra evidence would you need to claim that a daily city pump price was an input to the monthly national CPI? What would a near-zero same-month correlation leave untested?
