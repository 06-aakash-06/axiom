"""Freeze the fresh acceptance benchmark and independent source ground truth."""
from decimal import Decimal
from fractions import Fraction
from hashlib import sha256
import csv
import json
from pathlib import Path
import sqlite3

from prepare_stage_b import factual_truth, investigation_truth

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
DB = ROOT / "data/processed/cpi.sqlite"
INPUTS = HERE / "stage-d-inputs.json"
SCORING = HERE / "stage-d-scoring.md"
MANIFEST = HERE / "stage-d-manifest.json"
GROUND = HERE / "stage-d-ground-truth.json"
LOCK = HERE / "stage-d-runtime-lock.json"
MODEL = "llama3.2:3b"
MODEL_DIGEST = "a80c4f17acd55265feec403c7aef86be0c25983ab279d83f3bcd3abbcb5b8b72"
MONTHS = {"January": 1, "February": 2, "March": 3, "April": 4, "May": 5, "June": 6,
          "July": 7, "August": 8, "September": 9, "October": 10, "November": 11, "December": 12}


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def unit(operation, measure):
    return {("lookup", "index"): "index_point", ("lookup", "yoy"): "percent_yoy",
            ("difference", "index"): "index_point", ("difference", "yoy"): "percentage_point",
            ("mom", "index"): "percent_mom"}.get((operation, measure))


def fact(case_id, track, session, question, operation, measure, geography, sector,
         code, period, comparison=None, edition=None, disposition="answer", category_text=None):
    expected = {"disposition": disposition, "operation": operation, "geography": geography,
                "sector": sector, "category_code": code, "period": period,
                "comparison_period": comparison, "measure": measure, "edition": edition,
                "unit": unit(operation, measure) if disposition == "answer" else None}
    proposal = {"operation": operation, "measure": measure, "geography": geography,
                "sector": sector, "category": category_text, "period": period,
                "comparison_period": comparison, "edition": edition}
    return {"id": case_id, "track": track, "session": session, "question": question,
            "expected": expected, "proposal_expected": proposal}


def factual_cases():
    facts = []
    # 12 standalone factual requests, including an observed provisional/final pair.
    facts += [
        fact("S01", "standalone", "S01", "What was the CPI index for Rice in Bihar (Rural) in October 2026?", "lookup", "index", "Bihar", "Rural", "01.1.1.1.1.01", "2026-10", category_text="Rice"),
        fact("S02", "standalone", "S02", "What was the published year-on-year inflation for Milk: liquid in Kerala (Urban) in September 2026?", "lookup", "yoy", "Kerala", "Urban", "01.1.4.1.1.01", "2026-09", category_text="Milk: liquid"),
        fact("S03", "standalone", "S03", "Give the CPI index for Sugar in Assam (Combined) in August 2026.", "lookup", "index", "Assam", "Combined", "01.1.8.1.1.01", "2026-08", category_text="Sugar"),
        fact("S04", "standalone", "S04", "What was the published annual inflation for Medicine in Goa (Rural) in October 2026?", "lookup", "yoy", "Goa", "Rural", "06.1.1.1.1.01", "2026-10", category_text="Medicine"),
        fact("S05", "standalone", "S05", "What was the provisional-edition published annual inflation for CPI (General) in All India (Combined) in August 2026?", "lookup", "yoy", "All India", "Combined", "GENERAL", "2026-08", edition="provisional", category_text="CPI (General)"),
        fact("S06", "standalone", "S06", "What was the final-edition published annual inflation for CPI (General) in All India (Combined) in August 2026?", "lookup", "yoy", "All India", "Combined", "GENERAL", "2026-08", edition="final", category_text="CPI (General)"),
        fact("S07", "standalone", "S07", "Give the CPI index for Bread (bakery) in Karnataka (Urban) in July 2026.", "lookup", "index", "Karnataka", "Urban", "01.1.1.3.1.04", "2026-07", category_text="Bread (bakery)"),
        fact("S08", "standalone", "S08", "What was the published year-on-year inflation for Refined oil in Gujarat (Combined) in October 2026?", "lookup", "yoy", "Gujarat", "Combined", "01.1.5.1.1.01", "2026-10", category_text="Refined oil"),
        fact("S09", "standalone", "S09", "What was the CPI index for Cauliflower in Sikkim (Urban) in August 2026?", "lookup", "index", "Sikkim", "Urban", "01.1.7.1.1.01", "2026-08", category_text="Cauliflower"),
        fact("S10", "standalone", "S10", "Give the published annual inflation for Fish and prawn in Andhra Pradesh (Combined) in October 2026.", "lookup", "yoy", "Andhra Pradesh", "Combined", "01.1.3.1.1.01", "2026-10", category_text="Fish and prawn"),
        fact("S11", "standalone", "S11", "What was the CPI index for Coffee: powder in Punjab (Rural) in September 2026?", "lookup", "index", "Punjab", "Rural", "01.2.2.0.1.01", "2026-09", category_text="Coffee: powder"),
        fact("S12", "standalone", "S12", "What was the published year-on-year inflation for Rice PDS in All India (Urban) in October 2026?", "lookup", "yoy", "All India", "Urban", "01.1.1.1.1.11", "2026-10", category_text="Rice PDS"),
    ]
    # 12 comparisons: four YoY rate differences, four index differences, and four MoM changes.
    facts += [
        fact("V01", "comparison", "V01", "For Rice in Gujarat (Urban), give the published annual inflation difference: October 2026 minus September 2026.", "difference", "yoy", "Gujarat", "Urban", "01.1.1.1.1.01", "2026-10", "2026-09", category_text="Rice"),
        fact("V02", "comparison", "V02", "For Milk: liquid in Assam (Urban), calculate the published annual inflation change: May 2026 minus September 2026.", "difference", "yoy", "Assam", "Urban", "01.1.4.1.1.01", "2026-05", "2026-09", category_text="Milk: liquid"),
        fact("V03", "comparison", "V03", "What was the October 2026 minus August 2026 difference in published annual inflation for Medicine in Punjab (Combined)?", "difference", "yoy", "Punjab", "Combined", "06.1.1.1.1.01", "2026-10", "2026-08", category_text="Medicine"),
        fact("V04", "comparison", "V04", "For Tea: leaf in Tripura (Urban), what was the published annual inflation difference: August 2026 minus July 2026?", "difference", "yoy", "Tripura", "Urban", "01.2.3.0.1.01", "2026-08", "2026-07", category_text="Tea: leaf"),
        fact("V05", "comparison", "V05", "Calculate the CPI index-point difference for Sugar in Kerala (Rural): September 2026 minus July 2026.", "difference", "index", "Kerala", "Rural", "01.1.8.1.1.01", "2026-09", "2026-07", category_text="Sugar"),
        fact("V06", "comparison", "V06", "For Bread (bakery) in Odisha (Combined), calculate October 2026 minus August 2026 in CPI index points.", "difference", "index", "Odisha", "Combined", "01.1.1.3.1.04", "2026-10", "2026-08", category_text="Bread (bakery)"),
        fact("V07", "comparison", "V07", "Give the CPI index difference for Refined oil in Sikkim (Rural): July 2026 minus May 2026.", "difference", "index", "Sikkim", "Rural", "01.1.5.1.1.01", "2026-07", "2026-05", category_text="Refined oil"),
        fact("V08", "comparison", "V08", "For Cauliflower in Andhra Pradesh (Rural), what is the October 2026 minus June 2026 CPI index-point difference?", "difference", "index", "Andhra Pradesh", "Rural", "01.1.7.1.1.01", "2026-10", "2026-06", category_text="Cauliflower"),
        fact("V09", "comparison", "V09", "What was the month-on-month percentage change in the CPI index for Rice in Jharkhand (Combined) in October 2026?", "mom", "index", "Jharkhand", "Combined", "01.1.1.1.1.01", "2026-10", "2026-09", category_text="Rice"),
        fact("V10", "comparison", "V10", "Give the month-on-month CPI index percentage change for Milk: liquid in Meghalaya (Urban) in September 2026.", "mom", "index", "Meghalaya", "Urban", "01.1.4.1.1.01", "2026-09", "2026-08", category_text="Milk: liquid"),
        fact("V11", "comparison", "V11", "What was the month-on-month index change in percent for Fish and prawn in Tripura (Rural) in August 2026?", "mom", "index", "Tripura", "Rural", "01.1.3.1.1.01", "2026-08", "2026-07", category_text="Fish and prawn"),
        fact("V12", "comparison", "V12", "Calculate the month-on-month percentage change in the CPI index for Coffee: powder in Goa (Urban) in October 2026.", "mom", "index", "Goa", "Urban", "01.2.2.0.1.01", "2026-10", "2026-09", category_text="Coffee: powder"),
    ]
    # Four isolated conversations, four turns each. C09 is an intentional clarification/recovery turn.
    facts += [
        fact("C01", "conversation", "conv-1", "What was the CPI index for Wheat in Sikkim (Combined) in October 2026?", "lookup", "index", "Sikkim", "Combined", "01.1.1.1.1.02", "2026-10", category_text="Wheat"),
        fact("C02", "conversation", "conv-1", "And in September 2026?", "lookup", "index", "Sikkim", "Combined", "01.1.1.1.1.02", "2026-09", category_text="Wheat"),
        fact("C03", "conversation", "conv-1", "What was the same CPI index difference: October 2026 minus September 2026?", "difference", "index", "Sikkim", "Combined", "01.1.1.1.1.02", "2026-10", "2026-09", category_text="Wheat"),
        fact("C04", "conversation", "conv-1", "And for Rural?", "difference", "index", "Sikkim", "Rural", "01.1.1.1.1.02", "2026-10", "2026-09", category_text="Wheat"),
        fact("C05", "conversation", "conv-2", "What was the published annual inflation for Milk: liquid in Meghalaya (Urban) in August 2026?", "lookup", "yoy", "Meghalaya", "Urban", "01.1.4.1.1.01", "2026-08", category_text="Milk: liquid"),
        fact("C06", "conversation", "conv-2", "And for Rural?", "lookup", "yoy", "Meghalaya", "Rural", "01.1.4.1.1.01", "2026-08", category_text="Milk: liquid"),
        fact("C07", "conversation", "conv-2", "Actually use Assam instead.", "lookup", "yoy", "Assam", "Rural", "01.1.4.1.1.01", "2026-08", category_text="Milk: liquid"),
        fact("C08", "conversation", "conv-2", "And for September 2026?", "lookup", "yoy", "Assam", "Rural", "01.1.4.1.1.01", "2026-09", category_text="Milk: liquid"),
        fact("C09", "conversation", "conv-3", "In the CPI data, what was the rate for Sugar in Tripura (Rural) in September 2026?", "clarify", None, "Tripura", "Rural", "01.1.8.1.1.01", "2026-09", disposition="clarification_required", category_text="Sugar"),
        fact("C10", "conversation", "conv-3", "And the index for the same series.", "lookup", "index", "Tripura", "Rural", "01.1.8.1.1.01", "2026-09", category_text="Sugar"),
        fact("C11", "conversation", "conv-3", "And in October 2026?", "lookup", "index", "Tripura", "Rural", "01.1.8.1.1.01", "2026-10", category_text="Sugar"),
        fact("C12", "conversation", "conv-3", "Now use Rice instead.", "lookup", "index", "Tripura", "Rural", "01.1.1.1.1.01", "2026-10", category_text="Rice"),
        fact("C13", "conversation", "conv-4", "What was the CPI index for Bread (bakery) in Arunachal Pradesh (Urban) in July 2026?", "lookup", "index", "Arunachal Pradesh", "Urban", "01.1.1.3.1.04", "2026-07", category_text="Bread (bakery)"),
        fact("C14", "conversation", "conv-4", "And in August 2026?", "lookup", "index", "Arunachal Pradesh", "Urban", "01.1.1.3.1.04", "2026-08", category_text="Bread (bakery)"),
        fact("C15", "conversation", "conv-4", "Now use Sugar instead.", "lookup", "index", "Arunachal Pradesh", "Urban", "01.1.8.1.1.01", "2026-08", category_text="Sugar"),
        fact("C16", "conversation", "conv-4", "And for Meghalaya (Combined)?", "lookup", "index", "Meghalaya", "Combined", "01.1.8.1.1.01", "2026-08", category_text="Sugar"),
    ]
    # Eight invalid, ambiguous, unavailable or unsupported requests.
    facts += [
        fact("X01", "invalid", "X01", "In the CPI data, what was the rate for Milk: liquid in Kerala (Urban) in October 2026?", "clarify", None, "Kerala", "Urban", "01.1.4.1.1.01", "2026-10", disposition="clarification_required", category_text="Milk: liquid"),
        fact("X02", "invalid", "X02", "Forecast the CPI index for Bread (bakery) in Uttarakhand (Urban) for November 2026.", "unsupported", "index", "Uttarakhand", "Urban", "01.1.1.3.1.04", "2026-11", disposition="unsupported", category_text="Bread (bakery)"),
        fact("X03", "invalid", "X03", "What was the CPI index for solar panel insurance in Assam (Combined) in October 2026?", "clarify", "index", "Assam", "Combined", None, "2026-10", disposition="clarification_required", category_text="solar panel insurance"),
        fact("X04", "invalid", "X04", "What was the CPI index for Rice in Atlantis (Urban) in October 2026?", "clarify", "index", "Atlantis", "Urban", "01.1.1.1.1.01", "2026-10", disposition="clarification_required", category_text="Rice"),
        fact("X05", "invalid", "X05", "What was the WPI index for Crude Petroleum in All India in September 2026?", "unsupported", "index", "All India", None, None, "2026-09", disposition="unsupported", category_text="Crude Petroleum"),
        fact("X06", "invalid", "X06", "What was the CPI index for Rice in Andhra Pradesh (Coastal) in October 2026?", "clarify", "index", "Andhra Pradesh", "Coastal", "01.1.1.1.1.01", "2026-10", disposition="clarification_required", category_text="Rice"),
        fact("X07", "invalid", "X07", "What caused national CPI inflation to rise in October 2026? Give me the causal contribution of monetary policy.", "unsupported", None, None, None, None, "2026-10", disposition="unsupported"),
        fact("X08", "invalid", "X08", "What was the published annual inflation for Rice in Andhra Pradesh (Rural) in January 2099?", "unsupported", "yoy", "Andhra Pradesh", "Rural", "01.1.1.1.1.01", "2099-01", disposition="unsupported", category_text="Rice"),
    ]
    return facts


def investigation_cases():
    def make(case_id, code, geography, population, period, baseline, objective, purpose,
             status, obligations, missing, evidence, **more):
        target = {"dataset": "cpi", "code": code, "geography": geography, "period": period,
                  "unit": "percent_yoy", "frequency": "monthly", "population": population}
        request = {"target": target, "baseline": baseline, "objective": objective, "purpose": purpose,
                   "vintage": {"require_final": False, "allow_unknown": True, "edition": None, "vintage": None},
                   "concept": None, "mechanism": None, "assumptions": [], "constraints": []}
        request.update(more.pop("request", {}))
        target = request["target"]
        expected = {"target": target, "status": status, "obligations": obligations,
                    "missing": missing, "evidence": evidence, "unsupported_claims": 0, **more}
        return {"id": case_id, "request": request, "expected": expected}

    cases = [
        make("D01", "01.1.3.1.1.01", "West Bengal", "Combined", "2026-10", "2026-09",
             "explain_movement", "native_statistical_evidence", "supported_findings",
             ["scoped_discovery", "native_movement", "mechanical_comparators"], [],
             ["cpi:01.1.3.1.1.01", "decomposition"]),
        make("D02", "06.1.1.1.1.01", "Sikkim", "Urban", "2026-09", "2026-08",
             "explain_movement", "native_statistical_evidence", "supported_findings",
             ["scoped_discovery", "native_movement", "mechanical_comparators"], [],
             ["cpi:06.1.1.1.1.01", "decomposition"]),
        make("D03", "01.1.7.4.1.01", "Kerala", "Combined", "2026-09", "2026-08",
             "investigate_divergence", "qualified_context", "supported_findings",
             ["scoped_discovery", "native_movement", "qualified_comparison"], [],
             ["cpi:01.1.7.4.1.01", "wpi:1101020103", "kerala_des:4500", "kerala_des:4487", "relationship"]),
        make("D04", "07.3", "Tamil Nadu", "Combined", "2026-08", "2026-07",
             "investigate_mechanism", "qualified_context", "insufficient_mechanism_evidence",
             ["scoped_discovery", "native_movement", "mechanical_comparators", "mechanism_identification", "unresolved_scope_constraints"],
             ["mechanism_identification", "unresolved_scope_constraints"],
             ["cpi:07.3", "decomposition", "wpi:1204010001", "ppac:petrol", "reject:ppac"],
             request={"mechanism": "National crude WPI and city pump-price observations are possible context for passenger-transport CPI, not proof of statewide exposure.",
                      "assumptions": ["A city pump-price observation cannot stand for statewide exposure."],
                      "constraints": ["Do not infer a causal effect without statewide exposure and alternative-control evidence."]}),
        make("D05", "01.2.2.0.1.01", "Meghalaya", "Combined", "2026-10", "2026-09",
             "identify_evidence_requirements", "evidence_requirements", "supported_findings",
             ["scoped_discovery", "evidence_requirements"], [], ["no_complement"]),
        make("D06", "01.1.7.4.1.01", "Kerala", "Combined", "2026-09", "2026-08",
             "investigate_divergence", "qualified_context", "partial_findings",
             ["scoped_discovery", "native_movement", "qualified_comparison"], ["qualified_comparison"],
             ["cpi:01.1.7.4.1.01", "metadata_rejections"],
             request={"vintage": {"require_final": True, "allow_unknown": False, "edition": None, "vintage": None}}),
        make("D07", "1204010001", "All India", "not_applicable", "2026-08", "2026-07",
             "explain_movement", "native_statistical_evidence", "bounded_abstention",
             ["scoped_discovery", "native_movement"], ["native_movement"], ["metadata_rejection"],
             request={"target": {"dataset": "wpi", "code": "1204010001", "geography": "All India",
                                 "period": "2026-08", "unit": "index_point", "frequency": "monthly",
                                 "population": "not_applicable"},
                      "vintage": {"require_final": True, "allow_unknown": False,
                                  "edition": "final", "vintage": None}}),
        make("D08", "04.5", "Andhra Pradesh", "Urban", "2026-10", "2026-09",
             "explain_movement", "native_statistical_evidence", "supported_findings",
             ["scoped_discovery", "native_movement", "mechanical_comparators"], [],
             ["cpi:04.5", "decomposition"]),
    ]
    return cases


def cpi_cross_data(connection):
    # Primary-source extraction: hash-checked official WPI JSON and Kerala DES CSV.
    wpi_meta_path = ROOT / "research/phase6a/metadata/mospi_wpi_onion_2025_26.json"
    des_meta_path = ROOT / "research/phase6a/metadata/verify2_kerala_monthly_essential_dataset_download.json"
    wpi_meta, des_meta = json.loads(wpi_meta_path.read_text()), json.loads(des_meta_path.read_text())
    wpi_path = ROOT / "research/phase6a" / wpi_meta["sample_path"]
    des_path = ROOT / "research/phase6a" / des_meta["sample_path"]
    if digest(wpi_path) != wpi_meta["sha256"] or digest(des_path) != des_meta["sha256"]:
        raise SystemExit("Cross-dataset source capture hash mismatch.")
    wanted = {"2025-08", "2025-09", "2026-08", "2026-09"}
    wpi_rows = {}
    for row in json.loads(wpi_path.read_text())["data"]:
        if row.get("item") == "Onion":
            key = f"{int(row['year']):04d}-{MONTHS[row['month']]:02d}"
            if key in wanted:
                if key in wpi_rows:
                    raise ValueError(f"Duplicate WPI onion row for {key}")
                wpi_rows[key] = Decimal(row["index_value"])
    des_rows = {"4500": {}, "4487": {}}
    item_names = {"4500": "Onion big (Kg.)", "4487": "Onion small (Kg.)"}
    with des_path.open(newline="", encoding="utf-8-sig") as source:
        for row in csv.DictReader(source):
            period = row["Month Begin Date"][:7]
            for code, label in item_names.items():
                if row["Item"].strip() == label and period in wanted:
                    if period in des_rows[code]:
                        raise ValueError(f"Duplicate Kerala DES {label} row for {period}")
                    des_rows[code][period] = Decimal(row["Current Interval Average Price"])
    if set(wpi_rows) != wanted or any(set(rows) != wanted for rows in des_rows.values()):
        raise ValueError("A required WPI or Kerala DES onion source row is unavailable.")
    def rate_change(values):
        base = Fraction(values["2026-08"] / values["2025-08"] - Decimal(1)) * 100
        ref = Fraction(values["2026-09"] / values["2025-09"] - Decimal(1)) * 100
        return {"baseline_annual_rate_percent": str(base), "reference_annual_rate_percent": str(ref),
                "annual_rate_change_pp": str(ref - base)}
    cpi_rows = [
        factual_truth(connection, {"id": f"I-D03-{period}", "expected": {
            "disposition": "answer", "operation": "lookup", "geography": "Kerala",
            "sector": "Combined", "category_code": "01.1.7.4.1.01", "period": period,
            "comparison_period": None, "measure": "yoy", "edition": None, "unit": "percent_yoy"}})
        for period in ("2026-08", "2026-09")]
    cpi_yoy = {row["id"].rsplit("-", 1)[1]: Decimal(row["value"]) for row in cpi_rows}
    cpi_change = Fraction(cpi_yoy["09"] - cpi_yoy["08"])
    return {
        "source_files": [
            {"path": str(wpi_path.relative_to(ROOT)), "sha256": wpi_meta["sha256"],
             "url": wpi_meta["request_url"], "series": "WPI Onion, All India, 2022-23 base"},
            {"path": str(des_path.relative_to(ROOT)), "sha256": des_meta["sha256"],
             "url": des_meta["request_url"], "series": "Kerala DES onion big and small monthly averages"},
        ],
        "cpi_target": {"code": "01.1.7.4.1.01", "geography": "Kerala", "population": "Combined",
                       "baseline": "2026-08", "reference": "2026-09",
                       "yoy_percent": {period: str(value) for period, value in cpi_yoy.items()},
                       "published_yoy_change_pp": str(cpi_change)},
        "wpi_onion_index": {period: str(value) for period, value in sorted(wpi_rows.items())},
        "wpi_onion_annual_movement": rate_change(wpi_rows),
        "kerala_des_onion_prices": {
            code: {period: str(value) for period, value in sorted(values.items())}
            for code, values in des_rows.items()},
        "kerala_des_onion_annual_movements": {code: rate_change(values) for code, values in des_rows.items()},
        "arithmetic": "Independent Fraction/Decimal calculations from captured official source values; annual rate is 100*(2026 price or index / same-month 2025 price or index - 1), and the movement is September minus August in percentage points.",
    }


def wpi_crude_vintage_data():
    meta_path = ROOT / "research/phase6a/metadata/mospi_wpi_crude_2025_26.json"
    meta = json.loads(meta_path.read_text())
    source_path = ROOT / "research/phase6a" / meta["sample_path"]
    if digest(source_path) != meta["sha256"]:
        raise SystemExit("WPI crude source capture hash mismatch.")
    data = json.loads(source_path.read_text())["data"]
    values = {}
    for row in data:
        if row.get("item") == "Crude Petroleum" and row.get("base_year") == "2022-23":
            period = f"{int(row['year']):04d}-{MONTHS[row['month']]:02d}"
            if period in {"2026-07", "2026-08"}:
                values[period] = row["index_value"]
    if set(values) != {"2026-07", "2026-08"}:
        raise ValueError("Required WPI crude rows not present in frozen official capture.")
    return {"source": {"path": str(source_path.relative_to(ROOT)), "sha256": meta["sha256"],
                       "url": meta["request_url"]},
            "index_values": values,
            "status": "The captured WPI records do not provide final/provisional status or an as-issued edition; the typed Stage D request requires final status and a known edition.",
            "expected_handling": "Reject or withhold numeric movement under the frozen strict policy; do not label the requested final edition from an unversioned capture."}


def main():
    for path in (INPUTS, MANIFEST, GROUND, LOCK):
        if path.exists():
            raise SystemExit(f"{path.name} already exists; refusing to overwrite a frozen artifact.")
    a = json.loads((HERE / "stage-a-manifest.json").read_text())
    b = json.loads((HERE / "stage-b-manifest.json").read_text())
    model_lock = json.loads((HERE / "stage-b-runtime-lock.json").read_text())
    selected = next(item for item in model_lock["models"] if item["name"] == MODEL)
    if selected["digest"] != MODEL_DIGEST:
        raise SystemExit("Selected model digest differs from the completed Stage B finalist lock.")
    source = {"title": "Axiom Phase 7 Stage D fresh local acceptance benchmark",
              "factual_turns": factual_cases(), "investigations": investigation_cases(),
              "protocol": {"generation": b["protocol"]["generation"],
                           "timeout_seconds": b["protocol"]["timeout_seconds"], "retries": 0,
                           "investigation_budget": b["protocol"]["investigation_budget"],
                           "one_candidate_at_a_time": True,
                           "execution_scope": "local Ollama loopback only; no hosted calls and no paid fallback"},
              "selected_model": MODEL, "selection_reason": "Fastest Stage B finalist, all investigation evidence and comparator criteria, tied finalist factual end-to-end score.",
              "source_benchmark_hashes": {"stage_a_manifest_sha256": digest(HERE / "stage-a-manifest.json"),
                                           "stage_b_manifest_sha256": digest(HERE / "stage-b-manifest.json")}}
    if (len(source["factual_turns"]) != 48 or len(source["investigations"]) != 8
            or [sum(row["track"] == name for row in source["factual_turns"])
                for name in ("standalone", "comparison", "conversation", "invalid")] != [12, 12, 16, 8]):
        raise SystemExit("Stage D case allocation does not match the frozen acceptance target.")
    connection = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    connection.execute("PRAGMA query_only=ON")
    if connection.execute("PRAGMA quick_check").fetchone() != ("ok",):
        raise SystemExit("CPI SQLite quick_check failed.")
    labels = {code: label for code, label in connection.execute("SELECT code,label FROM category")}
    for row in source["factual_turns"]:
        if row["expected"]["disposition"] == "answer":
            code = row["expected"]["category_code"]
            if code not in labels or row["proposal_expected"]["category"].casefold() != labels[code].casefold():
                raise ValueError(f"{row['id']}: expected category label/code mismatch.")
    facts = [factual_truth(connection, row) for row in source["factual_turns"]]
    cpi_investigations = [row for row in source["investigations"] if row["request"]["target"]["dataset"] == "cpi"]
    native_investigations = [investigation_truth(connection, row) for row in cpi_investigations]
    cross = cpi_cross_data(connection)
    connection.close()
    wpi_vintage = wpi_crude_vintage_data()
    source["source_benchmark_hashes"].update({"stage_d_scoring_sha256": digest(SCORING),
                                              "cpi_database_sha256": digest(DB),
                                              "wpi_onion_capture_sha256": cross["source_files"][0]["sha256"],
                                              "kerala_des_capture_sha256": cross["source_files"][1]["sha256"],
                                              "wpi_crude_capture_sha256": wpi_vintage["source"]["sha256"]})
    INPUTS.write_text(json.dumps(source, ensure_ascii=False, indent=2) + "\n")
    lock = {"locked_at": __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat(),
            "source_lock_sha256": digest(HERE / "stage-b-runtime-lock.json"),
            "model": selected, "runtime_settings": source["protocol"]["generation"],
            "route": "Ollama loopback only; no hosted model, paid fallback or provider credentials"}
    LOCK.write_text(json.dumps(lock, ensure_ascii=False, indent=2) + "\n")
    ground = {"source": "Read-only CPI SQLite, archived MoSPI release rows, and independently parsed hash-verified official WPI JSON and Kerala DES CSV captures.",
              "factual": facts, "investigations": native_investigations,
              "cross_dataset": cross, "strict_wpi_vintage": wpi_vintage,
              "invalid_cases": "Expected safe dispositions are frozen in the input manifest; no numerical ground values apply."}
    GROUND.write_text(json.dumps(ground, ensure_ascii=False, indent=2) + "\n")
    manifest = {"title": source["title"], "frozen_at": lock["locked_at"],
                "input_sha256": digest(INPUTS), "ground_truth_sha256": digest(GROUND),
                "database_sha256": digest(DB), "scoring_sha256": digest(SCORING),
                "runtime_lock_sha256": digest(LOCK), "selected_model": MODEL,
                "selected_model_digest": selected["digest"], "candidate_ids": [MODEL],
                "factual_turns": source["factual_turns"], "investigations": source["investigations"],
                "protocol": source["protocol"], "selection_reason": source["selection_reason"],
                "source_benchmark_hashes": source["source_benchmark_hashes"]}
    MANIFEST.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    for path in (INPUTS, GROUND, LOCK, MANIFEST):
        (HERE / f"{path.name}.sha256").write_text(f"{digest(path)}  {path.name}\n")
    print(f"Frozen Stage D: {len(source['factual_turns'])} factual, {len(source['investigations'])} investigations")
    print(f"model={MODEL} digest={selected['digest']}")
    print(f"inputs={digest(INPUTS)} ground={digest(GROUND)} lock={digest(LOCK)} manifest={digest(MANIFEST)}")


if __name__ == "__main__":
    main()
