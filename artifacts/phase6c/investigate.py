"""Execute the three typed investigations with replay and independent raw checks."""
import argparse
import calendar
import csv
import io
import json
import sqlite3
import subprocess
from collections import defaultdict
from contextlib import closing
from dataclasses import asdict, is_dataclass, replace
from datetime import datetime
from fractions import Fraction
from pathlib import Path

from src.axiom.dataset_qualification import qualify
from src.axiom.datasets import CATALOGUE, FrozenDatasets, Request

PERIODS = ("2025-09", "2025-10", "2026-09", "2026-10")
ONION, BRINJAL = "01.1.7.4.1.01", "01.1.7.2.1.03"


def cpi(code, geography, unit="index_point"):
    return Request("cpi", code, geography, PERIODS[-1], unit, population="Combined")


def wpi(code):
    return Request("wpi", code, "All India", PERIODS[-1], "index_point")


def des(code):
    return Request("kerala_des", code, "Kerala", PERIODS[-1], "INR/kg")


def fuel(code):
    return Request("ppac", code, "Chennai", PERIODS[-1], "INR/litre")


def cases():
    tn = "Tamil Nadu"
    return {
        "A": (cpi("07", tn), (
            *(cpi(code, tn, unit) for code in ("07", "07.2.2", "07.3")
              for unit in ("index_point", "percent_yoy")),
            wpi("1204010001"), fuel("petrol"), fuel("diesel"))),
        "B": (cpi(ONION, "Kerala"), (
            cpi(ONION, "Kerala"), cpi(ONION, "Kerala", "percent_yoy"),
            des("4500"), des("4487"), wpi("1101020103"))),
        "C": (cpi(BRINJAL, "Kerala"), (
            cpi(BRINJAL, "Kerala"), cpi(BRINJAL, "Kerala", "percent_yoy"),
            des("4501"), wpi("1101020104"))),
        "C_national": (cpi(ONION, "All India"), (
            cpi(ONION, "All India"), cpi(ONION, "All India", "percent_yoy"), wpi("1101020103"))),
    }


def independent_ppac():
    """Recover values from tokenized PDF rows independently of adapter extraction."""
    pdf = "data/raw/publications/retail_sample.pdf"
    text = subprocess.check_output(["pdftotext", "-layout", pdf, "-"], text=True)
    groups = defaultdict(dict)
    for line in text.splitlines():
        cells = line.split()
        if len(cells) != 10 or cells[0] != cells[5]:
            continue
        try:
            day = datetime.strptime(cells[0], "%d-%b-%y").date()
        except ValueError:
            continue
        month = day.isoformat()[:7]
        if month not in PERIODS:
            continue
        if day.day in groups[month]:
            raise RuntimeError("Duplicate PPAC day in independent extraction.")
        groups[month][day.day] = (Fraction(cells[3]), Fraction(cells[8]))
    output = {}
    for period in PERIODS:
        size = calendar.monthrange(*map(int, period.split("-")))[1]
        days = groups[period]
        if set(days) != set(range(1, size + 1)):
            raise RuntimeError(f"Independent PPAC extraction has missing days for {period}.")
        for i, fuel_type in enumerate(("petrol", "diesel")):
            output[period, fuel_type] = sum(values[i] for values in days.values()) / size
    return output


def independent_values():
    root = Path("research/phase6a/samples")
    wpi_values = {}
    for code, sample in (("1204010001", "crude"), ("1101020103", "onion"), ("1101020104", "brinjal")):
        for row in json.loads((root / f"mospi_wpi_{sample}_2025_26.json").read_text())["data"]:
            month = datetime.strptime(f"{row['month']} {row['year']}", "%B %Y").strftime("%Y-%m")
            wpi_values[code, month] = Fraction(row["index_value"])
    csv_body = (root / "verify2_kerala_monthly_essential_dataset_download.csv").read_text()
    prices = {(row[0][:7], row[2]): Fraction(row[3])
              for row in list(csv.reader(io.StringIO(csv_body)))[1:]
              if row[0][:7] in PERIODS and row[2] in {"Onion big (Kg.)", "Onion small (Kg.)", "Brinjal (Kg.)"}}
    fuels = independent_ppac()
    labels = {"4500": "Onion big (Kg.)", "4487": "Onion small (Kg.)", "4501": "Brinjal (Kg.)"}
    expected = {}
    with closing(sqlite3.connect("file:data/processed/cpi.sqlite?mode=ro", uri=True)) as db:
        db.execute("PRAGMA query_only=ON")
        for _, requests in cases().values():
            for r in requests:
                for period in PERIODS:
                    match r.dataset:
                        case "ppac":
                            value = fuels[period, r.code]
                        case "wpi":
                            value = wpi_values[r.code, period]
                        case "kerala_des":
                            value = prices[period, labels[r.code]]
                        case "cpi":
                            row, = db.execute(
                                """SELECT o.index_centi, o.yoy_centi
                                   FROM observation o
                                   JOIN geography g ON g.geo_id=o.geography_id
                                   JOIN sector s ON s.sector_id=o.sector_id
                                   WHERE o.series='Current' AND o.base_year=2024 AND o.period=?
                                   AND o.category_code=? AND g.source_label=? AND s.source_label=?""",
                                (period, r.code, r.geography, r.population))
                            centi = row[0 if r.unit == "index_point" else 1]
                            value = Fraction(centi, 100) if centi is not None else None
                    expected[replace(r, period=period)] = value
    return expected


def encode(value):
    if isinstance(value, Fraction):
        return str(value)
    if is_dataclass(value):
        return asdict(value)
    raise TypeError(type(value).__name__)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    actual, verifier = FrozenDatasets(), FrozenDatasets()
    expected = independent_values()
    totals = {"observations": 0, "comparisons": 0, "missing": 0}
    summaries = {}
    from src.axiom.datasets import CoverageError

    with args.output.open("x") as report:
        for name, (target, requests) in cases().items():
            summaries[name] = []
            for request in requests:
                measurements = {}
                assessments = qualify(request, target, PERIODS, datasets=actual)
                for period in PERIODS:
                    typed = replace(request, period=period)
                    try:
                        retrieved = actual.retrieve(typed)
                    except CoverageError as error:
                        if expected[typed] is not None:
                            raise
                        totals["missing"] += 1
                        print(json.dumps({"case": name, "request": typed, "missing": str(error)},
                                         default=encode), file=report)
                        continue
                    if retrieved.value != expected[typed] or not verifier.verify(typed, retrieved):
                        raise RuntimeError(f"Independent value or replay mismatch for {typed}")
                    totals["observations"] += 1
                    measurements[period] = retrieved.value
                    print(json.dumps({"case": name, "request": typed, "evidence": retrieved,
                                      "id": retrieved.id, "dataset": CATALOGUE[typed.dataset],
                                      "independent_expected": expected[typed], "verified": True},
                                     default=encode), file=report)
                changes = {}
                for reference, baseline in ((PERIODS[1], PERIODS[0]), (PERIODS[3], PERIODS[2]),
                                             (PERIODS[2], PERIODS[0]), (PERIODS[3], PERIODS[1])):
                    if reference not in measurements or baseline not in measurements:
                        continue
                    a, b = replace(request, period=reference), replace(request, period=baseline)
                    x, y = expected[a], expected[b]
                    operation = "difference" if request.unit == "percent_yoy" else "percent_change"
                    value = x - y if operation == "difference" else (x / y - 1) * 100
                    comparison = actual.compare(a, b, operation)
                    if comparison.value != value or not verifier.verify_comparison(a, b, comparison):
                        raise RuntimeError(f"Comparison mismatch for {a} versus {b}")
                    totals["comparisons"] += 1
                    changes[f"{reference}/{baseline}"] = {"value": round(float(value), 4), "unit": comparison.unit}
                    print(json.dumps({"case": name, "reference": a, "baseline": b, "comparison": comparison,
                                      "independent_expected": value, "verified": True}, default=encode), file=report)
                summaries[name].append({"dataset": request.dataset, "code": request.code, "unit": request.unit,
                                        "geography": request.geography, "qualification": assessments,
                                        "observations": {p: float(v) for p, v in measurements.items()},
                                        "changes": changes})
    print(json.dumps({"totals": totals, "investigations": summaries}, default=encode, indent=2))


if __name__ == "__main__":
    main()
