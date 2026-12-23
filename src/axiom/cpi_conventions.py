"""Named, versioned CPI conventions used by the Stream A semantic planner.

These entries are definitions for planning and disclosure. They contain no
observations and make no claim that a derived basket is an official series.
"""
from __future__ import annotations

from src.axiom.analytical_contracts import Convention


CONVENTION_VERSION = "1.0"
MOSPI_CPI_URI = "https://www.mospi.gov.in/consumer-price-index"

CONVENTIONS: dict[str, Convention] = {
    "geography.states_2026": Convention(
        "geography.states_2026", CONVENTION_VERSION,
        "The 2026 state-only universe contains 28 states and excludes the eight union territories. "
        "The government classification is mapped to the exact native CPI geography labels; changed universes require clarification.",
        "https://www.india.gov.in/calendar?date=2026-06-28",
    ),
    "default.geography.all_india": Convention(
        "default.geography.all_india", CONVENTION_VERSION,
        "When a CPI request names no geography, bind to the native All India geography. "
        "This is a disclosed planner default and can be overridden by naming a geography.",
        MOSPI_CPI_URI,
    ),
    "default.sector.combined": Convention(
        "default.sector.combined", CONVENTION_VERSION,
        "When a CPI request names no population sector, use the publisher's Combined sector. "
        "This is a disclosed planner default and can be overridden by naming Rural or Urban.",
        MOSPI_CPI_URI,
    ),
    "default.series.current": Convention(
        "default.series.current", CONVENTION_VERSION,
        "Use the native Current series unless the user explicitly requests the linked Back series.",
        MOSPI_CPI_URI,
    ),
    "default.rank.top_five": Convention(
        "default.rank.top_five", CONVENTION_VERSION,
        "A request using the word top without a count ranks five candidates; an explicit count overrides this default. "
        "Competition ties at the cutoff are included by the shared rank contract.",
        None,
    ),
    "default.rank.all_named_universe": Convention(
        "default.rank.all_named_universe", CONVENTION_VERSION,
        "A request to rank a named universe without a top/bottom count returns the full selected universe. "
        "A request asking only for the highest or lowest candidate returns one result.",
        None,
    ),
    "date.month_only.anchor_year": Convention(
        "date.month_only.anchor_year", CONVENTION_VERSION,
        "A month name without a year is resolved in the latest catalogue anchor year, never from the system clock.",
        MOSPI_CPI_URI,
    ),
    "date.relative.latest_capture": Convention(
        "date.relative.latest_capture", CONVENTION_VERSION,
        "Resolve latest, current, and unanchored relative periods against the latest period in the "
        "available catalogue capture, not the system clock. The selected month is exposed in the plan.",
        MOSPI_CPI_URI,
    ),
    "measure.headline.general": Convention(
        "measure.headline.general", CONVENTION_VERSION,
        "Headline or overall CPI maps to the native GENERAL category. It is not a component category.",
        MOSPI_CPI_URI,
    ),
    "measure.published_yoy": Convention(
        "measure.published_yoy", CONVENTION_VERSION,
        "A request for inflation or the published year-on-year rate uses the publisher's YoY field. "
        "Do not reconstruct it from displayed rounded index values.",
        MOSPI_CPI_URI,
    ),
    "quarter.ratio_of_mean_indices": Convention(
        "quarter.ratio_of_mean_indices", CONVENTION_VERSION,
        "Default quarter YoY is 100 times the ratio of the equal-month mean current-quarter index "
        "to the equal-month mean index for the same quarter one year earlier, minus 100. All six "
        "monthly index operands must be available. A user may request the distinct mean-monthly-YoY method.",
        MOSPI_CPI_URI,
    ),
    "quarter.mean_monthly_yoy": Convention(
        "quarter.mean_monthly_yoy", CONVENTION_VERSION,
        "Mean-monthly-YoY is the arithmetic mean of the publisher's three monthly YoY rates. "
        "It is not the ratio of quarter-mean index levels.",
        MOSPI_CPI_URI,
    ),
    "basket.fixed_published_weights": Convention(
        "basket.fixed_published_weights", CONVENTION_VERSION,
        "A weighted basket uses the named fixed published weight basis and the same complete item "
        "identity set and weights in both periods. Missing items are not silently renormalized.",
        MOSPI_CPI_URI,
    ),
    "category.fresh_vegetables_native": Convention(
        "category.fresh_vegetables_native", CONVENTION_VERSION,
        "Fresh vegetables resolves to a single exact native category where available; otherwise it "
        "uses native sub-classes explicitly labelled fresh or chilled vegetables. Descendants follow "
        "parent_code. The planner does not infer membership from numeric code prefixes.",
        MOSPI_CPI_URI,
    ),
    "category.vegetables_pulses_aggregate": Convention(
        "category.vegetables_pulses_aggregate", CONVENTION_VERSION,
        "A combined vegetables-and-pulses request can use the native aggregate whose label also includes "
        "tubers, plantains and cooking bananas. It is broader than vegetables and pulses alone; confirm the scope.",
        MOSPI_CPI_URI,
    ),
    "category.vegetables_pulses_subclasses": Convention(
        "category.vegetables_pulses_subclasses", CONVENTION_VERSION,
        "Vegetables are represented by four fresh or chilled native subclasses; pulses are a separate native subclass. "
        "These are separate published rates, not a combined vegetables index. Confirm the scope.", MOSPI_CPI_URI,
    ),
    "category.fresh_vegetable_basket": Convention(
        "category.fresh_vegetable_basket", CONVENTION_VERSION,
        "The calculated fresh or chilled vegetable basket combines four published native subclass indices, "
        "using sums of the publisher's national-share column filtered to the requested geography and sector, "
        "then normalized within the basket. "
        "It excludes pulses, tubers and preparations. "
        "It is a calculated proxy, not a published native aggregate.", MOSPI_CPI_URI,
    ),
    "category.household_fuel_proxy": Convention(
        "category.household_fuel_proxy", CONVENTION_VERSION,
        "Fuel context is represented by the native Electricity, gas and other fuels group. "
        "It includes electricity and excludes transport fuels elsewhere in the hierarchy; confirm the scope.",
        MOSPI_CPI_URI,
    ),
    "category.vegetables_spices_aggregates": Convention(
        "category.vegetables_spices_aggregates", CONVENTION_VERSION,
        "Vegetable and spice context uses two native aggregates: the vegetable class also contains tubers, "
        "plantains, bananas and pulses; the spice subclass also contains culinary herbs and seeds. Confirm the scope.",
        MOSPI_CPI_URI,
    ),
    "measure.core_ex_food_fuel_proxy": Convention(
        "measure.core_ex_food_fuel_proxy", CONVENTION_VERSION,
        "Core CPI is not a separately published native measure. This proxy excludes the native Food and beverages "
        "division, Electricity, gas and other fuels group, and Fuels and lubricants for personal transport equipment "
        "class. This calculated proxy is not an official published series. Confirm these choices before execution.",
        "https://rbi.org.in/scripts/BS_ViewBulletin.aspx?Id=24542",
    ),
}


def convention(convention_id: str) -> Convention | None:
    """Return a frozen convention definition by id."""
    return CONVENTIONS.get(convention_id)


def selected_conventions(*ids: str) -> tuple[Convention, ...]:
    """Return known definitions in stable, de-duplicated order."""
    found: list[Convention] = []
    for convention_id in dict.fromkeys(ids):
        item = CONVENTIONS.get(convention_id)
        if item is not None:
            found.append(item)
    return tuple(found)
