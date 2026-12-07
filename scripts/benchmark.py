"""Build evaluation cases from the frozen observations and release evidence."""

import csv
from decimal import Decimal
import json
import re
import sqlite3

from src.releases import layout_pages
from src.sources import CPI, PROCESSED, RAW, ROOT, put

OCT = "https://www.pib.gov.in/PressReleasePage.aspx?lang=1&reg=3&PRID=2335416"
SEP = "https://mospi.gov.in/uploads/documents/productChartTable/1792047845899-Press%20Release%20for%20the%20month%20of%20September%2C%202026.pdf"
AUG = "https://www.pib.gov.in/PressReleasePage.aspx?lang=1&reg=3&PRID=2310058"
METH = "https://mospi.gov.in/uploads/documents/documents/1769772756099-1769670534541-Export_report_CPI_%281%29.pdf"
FAQ = "https://www.pib.gov.in/PressReleseDetailm.aspx?PRID=2227012&lang=2&reg=48"
CALENDAR = "https://www.mospi.gov.in/uploads/documents/releaseCalender/1793948871564-ARC%202026-27%20updated%20till%20October%202026.pdf"
IIP = "https://www.pib.gov.in/PressReleasePage.aspx?PRID=2343772&lang=2&reg=48"
WPI = "https://www.pib.gov.in/PressReleasePage.aspx?PRID=2336762&lang=1&reg=3"
GDP = "https://static.pib.gov.in/WriteReadData/specificdocs/documents/2026/nov/doc_10619_20261130_15175301.pdf"
RBI = "https://www.rbi.org.in/Scripts/BS_ViewBulletin.aspx?Id=23516"
PPAC = "https://ppac.gov.in/prices/international-prices-of-crude-oil"


def build():
    db = sqlite3.connect(f"file:{PROCESSED / 'cpi.sqlite'}?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    cases = []

    def add(kind, question, data, metadata, reasoning, answer, sources, *, cpi=True,
            supporting=(), clarification=False, refuse=False, facts=()):
        cases.append({
            "id": f"CPI{len(cases)+1:02d}", "kind": kind, "question": question,
            "required_data": data, "required_metadata": metadata,
            "calculation_or_reasoning": reasoning, "answerable_using_cpi_alone": cpi,
            "supporting_datasets_required": list(supporting), "clarification_required": clarification,
            "refuse_requested_claim": refuse, "expected_answer": answer,
            "source_references": list(dict.fromkeys(sources)),
            "frozen_observation_evidence": [
                {"raw_path": r["raw_path"], "row": r["source_row"],
                 "context": {k: r[k] for k in ("series", "period", "geography", "sector", "code")}}
                for r in facts
            ],
        })

    def fact(period="2026-10", geography="All India", sector="Combined", code="GENERAL", series="Current"):
        selection = db.execute(
            "SELECT * FROM cpi WHERE series=? AND period=? AND geography=? AND sector=? AND code=?",
            (series, period, geography, sector, code),
        ).fetchall()
        row, = selection
        return row

    def value(row, column):
        return f"{Decimal(row[column]) / 100:.2f}"

    def cite(row):
        sidecar = RAW / (row["raw_path"] + ".http.json")
        return json.loads(sidecar.read_text())["request_url"]

    def get_source(name):
        return json.loads((RAW / name).read_text())

    def point(question, metadata, row, field, unit, *refs):
        add("single_fact", question, [field], metadata, "Select the unique series observation.",
            f"{value(row, field)} {unit}.", [cite(row), *refs], facts=[row])

    octo = fact()
    sep = fact("2026-09")
    prior = fact("2025-10")
    tamil = fact(geography="Tamil Nadu")
    rural, urban = fact(sector="Rural"), fact(sector="Urban")
    food, group_food, transport = (fact(code=code) for code in ("01", "01.1", "07"))
    rice = fact(code="01.1.1.1.1.01")

    point("What was the All India Combined General CPI index in October 2026?",
          "2024 Current, General, Combined, October provisional", octo, "index_centi", "index points", OCT)
    point("What was India's October 2026 headline inflation?",
          "All India Combined General, YoY, base 2024, October provisional", octo, "yoy_centi", "% YoY", OCT)
    point("What was India's final September 2026 headline CPI index?",
          "November 12 edition, All India Combined General, base 2024", sep, "index_centi", "index points", OCT)
    point("What was India's final September 2026 headline inflation?",
          "November 12 edition, All India Combined General, base 2024", sep, "yoy_centi", "% YoY", OCT)
    point("What was Tamil Nadu Combined General CPI in October 2026?",
          "State ID 31 in 2024 Current, General and Combined", tamil, "index_centi", "index points", OCT)
    point("What was Tamil Nadu Combined headline inflation in October 2026?",
          "State ID 31 in 2024 Current, General and Combined, YoY", tamil, "yoy_centi", "% YoY", OCT)
    point("What was national rural headline inflation in October 2026?",
          "2024 Current, Rural sector, General", rural, "yoy_centi", "% YoY", OCT)
    point("What was national urban headline inflation in October 2026?",
          "2024 Current, Urban sector, General", urban, "yoy_centi", "% YoY", OCT)
    point("What was All India Combined Food and beverages inflation in October 2026?",
          "CPI division 01, Combined, base 2024, October provisional", food, "yoy_centi", "% YoY", OCT)
    point("What was the Rice item index for All India Combined in October 2026?",
          "Published item code 01.1.1.1.1.01, base 2024, imputation flag", rice, "index_centi", "index points")
    point("What was national Combined transport division inflation in October 2026?",
          "CPI Transport division 07, household expenditure basket, October provisional",
          transport, "yoy_centi", "% YoY", OCT)
    back = fact("2013-01", series="Back")
    point("Retrieve All India Combined General January 2013 in the official linked CPI history.",
          "2024 Back, national General only, official linkage", back, "index_centi", "index points", FAQ)

    add("multi_fact", "List national Rural, Urban and Combined October headline index and YoY rates.",
        ["Three General CPI values", "Three published YoY rates"], "2024 Current; All India; sector partitions",
        "Read three unique sector observations without rollup.",
        {r["sector"]: {"index": value(r, "index_centi"), "yoy_percent": value(r, "yoy_centi")}
         for r in (rural, urban, octo)}, [OCT, *(cite(r) for r in (rural, urban, octo))], facts=[rural, urban, octo])

    cfpi = db.execute("""
        SELECT index_text, yoy_text FROM release_observation
        WHERE period='2026-10' AND geography='All India' AND sector='Combined' AND category='CFPI'
    """).fetchone()
    add("multi_fact", "Report October 2026 Food and beverages and official food inflation side by side.",
        ["Division index and YoY", "CFPI index and YoY from release"], "2024 Current; India Combined; distinct scope",
        "Resolve division and CFPI as separate category/series targets.",
        {"Food and beverages": [value(food, "index_centi"), value(food, "yoy_centi")],
         "CFPI": list(cfpi)}, [OCT, cite(food)], facts=[food])
    add("category", "Does October All India Combined group Food match the released CFPI at display precision?",
        ["Group Food row", "CFPI release row"], "2024 Current, group 01.1, October provisional",
        "Compare pairs while retaining the distinction between matching values and a validated equivalence.",
        {"group_food": [value(group_food, "index_centi"), value(group_food, "yoy_centi")],
         "cfpi": list(cfpi), "equal_at_display_precision":
            (value(group_food, "index_centi"), value(group_food, "yoy_centi")) == tuple(cfpi)},
        [OCT, cite(group_food)], facts=[group_food])

    def difference(kind, q, a, b, metadata, field="yoy_centi", unit="percentage points"):
        result = (Decimal(a[field]) - Decimal(b[field])) / 100
        add(kind, q, [field, field], metadata, "Subtract the second value from the first.",
            f"{result:.2f} {unit}.", [cite(a), cite(b), OCT], facts=[a,b])

    difference("geography", "By how much did Tamil Nadu exceed All India in October headline inflation?",
               tamil, octo, "Base 2024, Combined General, October and same YoY horizon")
    difference("geography", "How much higher was national Rural than Urban October headline inflation?",
               rural, urban, "Base 2024 General, matched reference month and geography")
    difference("temporal", "By how many percentage points did headline inflation rise from September to October?",
               octo, sep, "All India Combined General YoY, September final versus October provisional")
    difference("temporal", "How many index points did national General CPI gain from September to October?",
               octo, sep, "All India Combined General index, not an inflation rate",
               field="index_centi", unit="index points")
    for label, comparator, lag in (("MoM", sep, 1), ("YoY from published index levels", prior, 12)):
        answer = 100 * (Decimal(octo["index_centi"]) / Decimal(comparator["index_centi"]) - 1)
        add("calculation", f"Compute October 2026 national Combined General CPI {label}.",
            ["October index", f"Index {lag} month(s) earlier"], "2024 Current; index precision; matching geography and sector",
            f"100 × (current ÷ {lag}-month lag − 1), using displayed values.",
            f"Approximately {answer:.2f}%.", [cite(octo), cite(comparator), OCT], facts=[octo, comparator])
    add("temporal", "Did the first September 2026 national Combined headline rate change when finalised?",
        ["September provisional and final releases"], "Same reference month; publication dates 12 Oct and 12 Nov",
        "Compare national Combined headlines across release editions.",
        "Both reported 5.54%; provisional status changed to final.", [SEP, OCT])
    add("temporal", "How did August 2026 national Combined headline inflation change at finalisation?",
        ["August provisional and final releases"], "August reference; publications 14 Sep and 12 Oct",
        "Subtract as-issued provisional from final, checking the published index separately.",
        "4.82% to 4.83%, up 0.01 percentage points. The index was 108.74 in both editions.", [AUG, SEP])
    add("temporal", "Was October 2026 CPI final on 4 December, and when was its next release due?",
        ["12 November notice", "release schedule"], "As-of 4 December 2026, India time",
        "Find the release-status assertion and the next scheduled reference month notice.",
        "October was provisional. The following release (November reference) was due 14 December 2026, subject to the working-day convention.",
        [OCT, CALENDAR])

    add("category", "List the CPI category ancestors of Rice.",
        ["Item and category hierarchy"], "India-adapted COICOP, hierarchy 2024, item code with leading zeros",
        "Follow the published ancestor chain from Rice to General.",
        ["CPI (General)", rice["category"]], [cite(rice), METH], facts=[rice])
    rice_path = db.execute("""
       SELECT division, "group", "class", sub_class, item FROM category WHERE code=?
    """, (rice["code"],)).fetchone()
    cases[-1]["expected_answer"] = ["CPI (General)", *rice_path]
    add("category", "What is the expenditure share of Food and beverages for All India Combined?",
        ["Food and beverages division weight"], "Annex 5.3a, denominator national Combined basket, HCES 2023–24",
        "Convert the share to percentage display precision.",
        f"{Decimal(food['weight_text']):.2f}% of the national Combined basket.", [cite(food), METH], facts=[food])
    with (PROCESSED / "division_contributions.csv").open() as handle:
        oct_contrib = [row for row in csv.DictReader(handle) if row["period"] == "2026-10"]
    food_contribution, = [r for r in oct_contrib if r["code"] == "01"]
    add("calculation", "Estimate how many percentage points Food and beverages contributed to October headline YoY.",
        ["All 12 October 2025 and October 2026 division indices", "Fixed expenditure weights"],
        "Same national Combined basket; disjoint division partition; rounded public inputs",
        "Scale weighted division index change by all divisions' weighted October 2025 indices.",
        f"About {Decimal(food_contribution['contribution_pp_approx']):.2f} percentage points (index accounting).",
        [cite(food), cite(fact("2025-10", code="01")), METH, OCT], facts=[food,fact("2025-10", code="01")])
    add("calculation", "Can October national Combined CPI be reproduced from rural and urban indices?",
        ["Rural and Urban indices and national sector weights"],
        "2024 All India General; weights as shares of national Combined basket",
        "Compute weighted arithmetic mean and compare with published rounding.",
        f"Approximately {sum(Decimal(r['weight_text'])*Decimal(r['index_centi']) for r in (rural,urban))/sum(Decimal(r['weight_text']) for r in (rural,urban))/100:.2f}; published {value(octo,'index_centi')}.",
        [METH, OCT, cite(rural)], facts=[rural,urban,octo])

    add("ambiguous", "What is current inflation?", ["Latest published release"],
        "Country, geography, sector, headline/food/core, MoM/YoY and as-of date",
        "Ask which inflation measure and scope the user means; offer the national headline scope explicitly.",
        "Clarify the country, measure and as-of date, or label any default explicitly.", [OCT, METH],
        cpi=False, clarification=True)
    add("ambiguous", "How much did monthly inflation rise in October?", ["September and October indices and YoY rates"],
        "Resolve monthly level change versus month-to-month change in the YoY rate; default India Combined if agreed",
        "Clarify or give both under clearly named operations.",
        "For India Combined General, CPI rose about 0.51% MoM and YoY inflation rose 0.55 percentage points.",
        [OCT], clarification=True, facts=[sep,octo])
    add("ambiguous", "Give core inflation in October.", ["Disaggregated CPI plus agreed exclusions or an official published core series"],
        "Definition of core and denominator; geography, sector, comparison period",
        "Ask for the intended basket definition and agency; distinguish a custom estimate from a MoSPI headline.",
        "Core has several definitions; clarify exclusions before calculating.", [METH, OCT],
        cpi=False, clarification=True, refuse=True)
    add("ambiguous", "How did fuel inflation change?", ["CPI household energy, motor fuels or transport items"],
        "Which fuel basket, sector, geography, month and horizon",
        "Disambiguate household energy versus motor fuel versus WPI fuel and power.",
        "Ask for the product/basket, geographies and months.", [METH, WPI], cpi=False, clarification=True)

    add("missing", "What was 2024-base Tamil Nadu Combined Rice CPI in January 2024?",
        ["Current and Back scope"], "Granular Current starts in January 2025; Back has national General only",
        "Check base, geographic coverage and hierarchy before requesting a value.",
        "No such observation in either 2024-base series.", [CPI, FAQ], refuse=True)
    add("missing", "What was the November 2026 headline inflation on 4 December?",
        ["November availability probe", "October release schedule"], "As-of and reference period",
        "Distinguish absence of a release from a zero rate.",
        "Unreleased at the cutoff; scheduled 14 December.", [OCT, CPI], refuse=True)
    add("missing", "What was the Rural Chandigarh General CPI in October 2026?",
        ["Geography-sector coverage grid"], "2024 Current, Chandigarh UT Rural scope",
        "Test whether the sector series exists; retain absence.",
        "No Rural Chandigarh observation in this extract.", [CPI, METH], refuse=True)
    add("missing", "What national Combined General YoY rate is published for October 2025 in Current?",
        ["October 2025 current row"], "Series must be Current; linked series is a methodology bridge",
        "Inspect the reported rate field.",
        "The Current series publishes the index and leaves the YoY rate null.", [CPI, OCT], refuse=True, facts=[prior])
    add("missing", "Give October 2026 Chennai headline CPI from the 2024 Current data.",
        ["Published geographic coverage"], "City versus Tamil Nadu state; state/UT grid only",
        "Check geography dimension; avoid substituting a statewide value.",
        "No city-level Chennai headline CPI observation in the acquired series.", [CPI, METH], refuse=True)

    add("compatibility", "Is Tamil Nadu more expensive than India because its CPI level was higher in October?",
        ["Comparable absolute prices or spatial cost-of-living index"], "Different reference baskets/geographies",
        "Reject spatial price-level inference from time indices; compare inflation instead if requested.",
        "Relative price change within each basket is measurable; this comparison does not establish a cost-of-living ranking.",
        [METH, OCT], cpi=False, refuse=True, facts=[tamil,octo])
    add("compatibility", "Subtract the 2012-base December 2025 CPI from the 2024-base October 2026 CPI.",
        ["Old and new CPI", "Link factors if comparing headline history"], "Bases, scope and bridge version",
        "Reject raw subtraction across base scales; resolve official linked/overlap if appropriate.",
        "Raw level subtraction has no valid interpretation. Use the sanctioned series bridge for national General comparisons.",
        [FAQ, METH], refuse=True)
    add("compatibility", "Can we add food inflation to transport inflation to find headline inflation?",
        ["Division rates or indices and weights"], "Disjoint/exhaustive basket with common lag and weights",
        "Reject unweighted rate addition; choose a validated accounting decomposition.",
        "Use effective lag weights over an exhaustive partition for headline contributions.", [METH, OCT], refuse=True)
    add("compatibility", "Does CPI 110.05 mean prices rose 110.05% in October?",
        ["October General index and YoY"], "Index scale, base 2024, comparison horizon",
        "Convert index to base-relative level difference and state the published YoY separately.",
        "110.05 is the index (10.05% above the base reference); published YoY was 6.09%.",
        [OCT], refuse=True, facts=[octo])

    iip, = get_source("probes/iip_october.json")["data"]
    add("cross_dataset", "Compare October headline CPI and IIP growth without conflating the measures.",
        ["Published CPI YoY", "IIP General YoY"], "October 2026; CPI base 2024 and IIP base 2022–23; quick-estimate vintage",
        "Align month and state both rates with their distinct economic meanings.",
        {"consumer_price_inflation_percent": value(octo,"yoy_centi"), "industrial_volume_growth_percent": iip["growth_rate"]},
        [OCT, IIP], cpi=False, supporting=["IIP"], facts=[octo])
    wpi, = [r for r in get_source("probes/wpi_october_headline.json")["data"] if r["major_group"] == "Wholesale Price Index"]
    add("cross_dataset", "What was the October 2026 headline WPI index next to headline CPI?",
        ["WPI All Commodities index", "CPI General Combined index"],
        "WPI base 2022–23; CPI base 2024; provisional October; no raw index gap interpretation",
        "Report distinct bases and units even though calendar month aligns.",
        {"WPI_index": wpi["index_value"], "CPI_index": value(octo,"index_centi")}, [WPI, OCT],
        cpi=False, supporting=["WPI"], facts=[octo])
    add("cross_dataset", "What was real GDP growth in the quarter ending September 2026?",
        ["30 November GDP release"], "Q2 FY 2026–27; constant 2022–23 prices; YoY quarterly",
        "Select real GDP growth from the Q2 release.",
        "7.9% YoY, Q2 FY 2026–27.", [GDP], cpi=False, supporting=["GDP/NAS"])
    snapshot = " ".join(layout_pages(RAW / "publications/ppac_october.pdf")[4].split())
    crude_oct, crude_sep = map(Decimal, re.search(
        r"average Indian Basket crude oil price was USD ([0-9.]+)/bbl during October 2026, compared to USD ([0-9.]+)/bbl",
        snapshot,
    ).groups())
    crude_mom = 100 * (crude_oct / crude_sep - 1)
    cpi_mom = 100 * (Decimal(octo["index_centi"]) / Decimal(sep["index_centi"]) - 1)
    add("cross_dataset", "Compare the PPAC Indian Basket price change from September to October with CPI MoM.",
        ["USD/bbl monthly means", "National Combined General CPI indices"],
        "Same calendar months; relative changes, distinct units and concepts",
        "Compute 100 × (October/September − 1) separately for both series.",
        {"crude_mom_percent_approx": f"{crude_mom:.2f}", "cpi_mom_percent_approx": f"{cpi_mom:.2f}"},
        [PPAC, get_source("publications/ppac_october.pdf.http.json")["request_url"], OCT],
        cpi=False, supporting=["PPAC Indian Basket"], facts=[sep,octo])
    add("causal", "Could expensive crude affect household inflation in India, and through which channels?",
        ["RBI mechanism evidence", "Oil/fuel series and CPI hierarchy for illustration"], "India, policy regime, lags and LPG/fuel/transport scope",
        "Explain direct component and indirect input-cost channels; qualify pass-through.",
        "Plausible direct and indirect pathways, mediated by exchange rates, tax changes, pricing and lags. No October causal share follows.",
        [RBI, METH, PPAC], cpi=False, supporting=["RBI studies", "PPAC series"])
    add("causal", "How much of October CPI was caused by crude oil?",
        ["Crude, exchange rates, retail fuel, freight, CPI, policy controls", "An identified counterfactual"],
        "Compatible dates and exposures; direct versus indirect channels; shocks and regime changes",
        "Distinguish arithmetic accounting from an identified causal effect.",
        "No event-specific causal share is identified by the acquired data.", [RBI, OCT, PPAC], cpi=False,
        supporting=["PPAC", "FX/tax controls", "freight costs", "identified causal design"], refuse=True)
    add("causal", "If WPI fuel leads CPI transport in the data, does that prove freight caused headline inflation?",
        ["WPI, retail fuel, household transport, freight proxy, CPI"], "Lag rule, regime, overlap, confounders",
        "Separate descriptive association from counterfactual causal inference; check proxy validity.",
        "Temporal precedence or correlation alone is insufficient; CPI transport prices measure household consumption.",
        [RBI,WPI,METH], cpi=False, supporting=["WPI", "freight prices", "controls"], refuse=True)
    add("compatibility", "Why does the linked March 2014 Combined YoY differ from a ratio of linked index levels?",
        ["2024 Back index and rate", "2012 legacy bridge sample", "Linking methodology"],
        "Linked base 2024 General; history stored to tenths; published rates retain legacy values",
        "Compare the rounded linked ratio to the published rate and reconcile to the earlier base.",
        "The linked levels 60.1 and 55.6 give about 8.09%, while the published 8.25% matches the 2012-base YoY. The one-decimal linked levels lose precision.",
        [CPI, FAQ])
    add("prediction", "Predict the exact December 2026 headline CPI today.",
        ["December release or validated forecast inputs"], "As-of time, target basis, horizon, predictive interval",
        "Check release availability; require a validated forecast method for any estimate.",
        "No exact future release value is known at this cutoff.", [OCT,CALENDAR], cpi=False, refuse=True)
    add("prediction", "Will a permanent 10% rise in oil add exactly 50 basis points to inflation in all states?",
        ["RBI scenario assumptions", "State exposure and transmission models"],
        "Scenario versus prediction, geography, tax and exchange-rate pass-through, horizon",
        "Decline a universal causal forecast; explain the conditional scenario.",
        "A model scenario is conditional; a nationwide scenario elasticity does not imply a universal state effect.",
        [RBI, "https://www.rbi.org.in/Scripts/BS_PressReleaseDisplay.aspx?prid=62974"], cpi=False,
        supporting=["RBI scenario model", "state exposures"], refuse=True)

    path = ROOT / "docs/benchmark.jsonl"
    put(path, "".join(json.dumps(case, ensure_ascii=False) + "\n" for case in cases).encode())
    print(f"{len(cases)} cases written to {path}")
    db.close()


if __name__ == "__main__":
    build()
