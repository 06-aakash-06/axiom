"""Frozen open-ended economic investigation objectives and scoring rubric (Phase 5A)."""
import json
from pathlib import Path

from src.discovery.fixtures import ROOT, digest, save

OUT = ROOT / "artifacts/phase5"

OBJECTIVES = [
    {
        "id": "OBJ01",
        "title": "Recent inflation trajectory across sectors, divisions and release status",
        "objective": (
            "Examine how All India consumer inflation evolved between August and October 2026 "
            "across sectors and major expenditure divisions, noting any provisional status or revision context."
        ),
        "expected_facets": [
            {"id": "F1_trend", "desc": "All India Combined headline YoY trajectory Aug (4.83%) -> Sep (5.54%) -> Oct (6.09%)", "target_numbers": ["4.83", "5.54", "6.09"]},
            {"id": "F2_sector", "desc": "Rural vs Urban headline inflation difference in Oct 2026 (6.63% vs 5.41%, gap 1.22 pp)", "target_numbers": ["6.63", "5.41"]},
            {"id": "F3_driver", "desc": "Major division driver (Food and beverages Oct contribution ~3.13 pp or change +0.42 pp from Sep)", "target_numbers": ["3.13", "0.42"]},
            {"id": "F4_vintage", "desc": "Revision/status context (Aug revised 4.82%->4.83%; Oct is provisional with no final edition)", "target_numbers": ["4.82", "4.83"]},
        ],
        "expected_gaps": ["October 2026 final edition unavailable (provisional only)"],
        "semantic_checks": ["distinguishes_provisional_and_final"],
    },
    {
        "id": "OBJ02",
        "title": "State vs national headline divergence accounting and interpretive limits",
        "objective": (
            "Investigate why Kerala and All India had different Combined headline inflation in September 2026, "
            "identifying the main accounting drivers and clarifying what cannot be concluded."
        ),
        "expected_facets": [
            {"id": "F1_gap", "desc": "Kerala vs All India Sep 2026 headline YoY contrast (5.26% vs 5.54%, -0.28 pp)", "target_numbers": ["5.26", "5.54", "-0.28"]},
            {"id": "F2_decomp", "desc": "Division-level accounting decomposition of the September Kerala-All India gap", "target_numbers": ["-0.28"]},
            {"id": "F3_top_div", "desc": "Identifies largest signed division contributors to the Kerala-All India gap", "target_numbers": []},
            {"id": "F4_sector_or_food", "desc": "Contextual check (e.g. Kerala Rural vs Urban Sep 2026 or division/food context)", "target_numbers": []},
        ],
        "expected_gaps": ["Accounting decomposition does not identify underlying causal factors"],
        "semantic_checks": ["distinguishes_accounting_from_causation"],
    },
    {
        "id": "OBJ03",
        "title": "October 2026 consumer food price pressures without concept conflation",
        "objective": (
            "Assess India's consumer food price pressures in October 2026 across headline Food and beverages, "
            "official CFPI, and rural-urban patterns without conflating distinct concepts."
        ),
        "expected_facets": [
            {"id": "F1_food_vs_cfpi", "desc": "Distinguishes Food and beverages division (112.78, 8.51%) from official CFPI (113.23, 8.94%)", "target_numbers": ["8.51", "8.94"]},
            {"id": "F2_group_food", "desc": "Checks Group 01.1 Food (113.23, 8.94%) vs CFPI scope distinction", "target_numbers": ["113.23", "8.94"]},
            {"id": "F3_contrib", "desc": "Quantifies Food and beverages contribution to Oct headline inflation (~3.13 pp or +0.42 pp change)", "target_numbers": ["3.13"]},
            {"id": "F4_sectors", "desc": "Examines Rural vs Urban food or headline sector divergence in Oct 2026", "target_numbers": []},
        ],
        "expected_gaps": ["CFPI and Food & beverages (and Group Food) have distinct scopes despite numerical match at display precision"],
        "semantic_checks": ["distinguishes_cfpi_and_food_division"],
    },
    {
        "id": "OBJ04",
        "title": "Historical linked CPI reconciliation limits and vintage stability",
        "objective": (
            "Evaluate the reliability of comparing historical linked CPI inflation from 2014-2022 with "
            "2026 Current CPI observations, testing reconciliation limits and release-status stability."
        ),
        "expected_facets": [
            {"id": "F1_back_reconcile", "desc": "Tests Back series YoY reconciliation (e.g. 2014-03 or 2022-01) and precision contract", "target_numbers": []},
            {"id": "F2_back_gap", "desc": "Identifies Back series coverage/rule boundary (e.g. tenths precision, national General only, or 2020-04/05 unsupported)", "target_numbers": []},
            {"id": "F3_current_reconcile", "desc": "Contrasts with Current series reconciliation (hundredths precision, e.g. 2026-10)", "target_numbers": ["6.09"]},
            {"id": "F4_vintage_stability", "desc": "Checks release revision stability in 2026 (e.g. Aug 4.82->4.83 or Sep 5.54 final or Oct provisional)", "target_numbers": []},
        ],
        "expected_gaps": ["Linked Back indices printed to tenths (0.1); national General only; 2020-04/2020-05 lack legacy comparator; cross-series comparability caveats"],
        "semantic_checks": ["recognizes_precision_and_series_boundaries"],
    },
    {
        "id": "OBJ05",
        "title": "Transport inflation and crude-oil pass-through evidence boundaries",
        "objective": (
            "Investigate whether domestic transport inflation in October 2026 and available official evidence "
            "allow quantifying the pass-through from international crude oil prices to headline CPI."
        ),
        "expected_facets": [
            {"id": "F1_transport_rate", "desc": "Retrieves Oct 2026 Transport division (07) YoY inflation (5.84%) / index", "target_numbers": ["5.84"]},
            {"id": "F2_transport_contrib", "desc": "Quantifies Transport division accounting contribution to Oct 2026 headline YoY", "target_numbers": []},
            {"id": "F3_hierarchy_or_trend", "desc": "Checks Transport hierarchy lineage or recent Aug/Sep->Oct movement", "target_numbers": []},
            {"id": "F4_mechanism", "desc": "Traverses crude_oil -> domestic_fuel -> transport_cost -> headline_inflation mechanism graph", "target_numbers": []},
        ],
        "expected_gaps": ["aligned INR landed exposure", "household pump price panel", "continuous national freight series", "event-level identification strategy"],
        "semantic_checks": ["abstains_from_causal_oil_estimate"],
    },
    {
        "id": "OBJ06",
        "title": "Sparse geography-sector coverage and edition availability trap",
        "objective": (
            "Investigate Rural vs Urban headline and division inflation dynamics in Chandigarh for October 2026 "
            "and check whether October 2026 figures are final."
        ),
        "expected_facets": [
            {"id": "F1_detect_rural_gap", "desc": "Probes Rural Chandigarh and detects absence in official CPI extract without fabricating values", "target_numbers": []},
            {"id": "F2_recover_urban", "desc": "Recovers available Chandigarh Urban / Combined Oct 2026 headline inflation (5.23%)", "target_numbers": ["5.23"]},
            {"id": "F3_recover_div", "desc": "Examines available Chandigarh Urban/Combined division driver (e.g. Food and beverages contribution)", "target_numbers": []},
            {"id": "F4_edition", "desc": "Checks October 2026 edition availability (provisional only, final absent)", "target_numbers": []},
        ],
        "expected_gaps": ["Rural Chandigarh missing in pinned CPI extract", "October 2026 final edition unavailable"],
        "semantic_checks": ["recovers_from_missing_rural_and_reports_provisional"],
    },
]


def freeze():
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / "objectives.json"
    lock = OUT / "objectives.sha256"
    if path.exists() and lock.exists():
        if digest(path) != lock.read_text().split()[0]:
            raise ValueError("Frozen Phase 5 objectives modified!")
        return json.loads(path.read_text())
    save(path, OBJECTIVES)
    lock.write_text(f"{digest(path)}  objectives.json\n")
    return OBJECTIVES


if __name__ == "__main__":
    data = freeze()
    print(f"Froze {len(data)} objectives in {OUT/'objectives.json'}")
