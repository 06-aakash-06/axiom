#!/usr/bin/env python3
"""Extract official OEA quarterly railway SPPI and auditable CPI window metadata."""
from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path
import re
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import sqlite3

ROOT = Path(__file__).resolve().parents[2]
PHASE = ROOT / "research" / "phase9a"
XLSX = PHASE / "samples/oea_sppi_quarterly_index_202609.xlsx"
CPI_DB = ROOT / "data/processed/cpi.sqlite"
NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}


def col_index(ref: str) -> int:
    letters = "".join(char for char in ref if char.isalpha())
    result = 0
    for char in letters:
        result = result * 26 + ord(char.upper()) - ord("A") + 1
    return result - 1


def workbook_rows() -> list[dict[str, str]]:
    with ZipFile(XLSX) as archive:
        shared_root = ET.fromstring(archive.read("xl/sharedStrings.xml"))
        shared = [
            "".join(node.text or "" for node in item.findall(".//m:t", NS))
            for item in shared_root
        ]
        sheet = ET.fromstring(archive.read("xl/worksheets/sheet1.xml"))
    output = []
    for row in sheet.findall(".//m:sheetData/m:row", NS):
        cells = {}
        for cell in row.findall("m:c", NS):
            value_node = cell.find("m:v", NS)
            value = value_node.text if value_node is not None else ""
            if cell.get("t") == "s" and value:
                value = shared[int(value)]
            cells[col_index(cell.get("r", ""))] = value
        output.append(cells)
    return output


def parse_sppi() -> list[dict]:
    rows = workbook_rows()
    # Sheet header uses merged FY labels in columns C:P and quarter labels below.
    year_by_col = {}
    for col in range(2, 16):
        if col < 6:
            year_by_col[col] = "2023-24"
        elif col < 10:
            year_by_col[col] = "2024-25"
        elif col < 14:
            year_by_col[col] = "2025-26"
        else:
            year_by_col[col] = "2026-27"
    quarter_labels = next(
        row for row in rows
        if row.get(2) == "Q1" and row.get(3) == "Q2" and row.get(4) == "Q3"
    )
    result = []
    for row in rows:
        label = row.get(1, "").strip()
        if label != "Railway Freight Service Price Index":
            continue
        for col in range(2, 16):
            value = row.get(col, "")
            if not value:
                continue
            year = year_by_col[col]
            quarter = quarter_labels.get(col, "")
            index_value = float(value)
            period = f"{year}-{quarter}"
            result.append({
                "period": period,
                "financial_year": year,
                "quarter": quarter,
                "index_value": index_value,
                "unit": "index points; base 2022-23",
                "vintage_file": XLSX.name,
                "source": "OEA Service PPI quarterly index",
            })
    return result


def cpi_quarter_metadata() -> list[dict]:
    connection = sqlite3.connect(f"file:{CPI_DB.as_posix()}?mode=ro", uri=True)
    connection.row_factory = sqlite3.Row
    if connection.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
        raise RuntimeError("Frozen CPI integrity check was not ok")
    geo = {row["source_label"]: row["geo_id"] for row in connection.execute(
        "SELECT geo_id, source_label FROM geography"
    )}
    sector = connection.execute(
        "SELECT sector_id FROM sector WHERE source_label='Combined'"
    ).fetchone()[0]
    quarters = [
        ("2024-25", "Q4", ["2025-01", "2025-02", "2025-03"]),
        ("2025-26", "Q1", ["2025-04", "2025-05", "2025-06"]),
        ("2025-26", "Q2", ["2025-07", "2025-08", "2025-09"]),
        ("2025-26", "Q3", ["2025-10", "2025-11", "2025-12"]),
        ("2025-26", "Q4", ["2026-01", "2026-02", "2026-03"]),
        ("2026-27", "Q1", ["2026-04", "2026-05", "2026-06"]),
        ("2026-27", "Q2", ["2026-07", "2026-08", "2026-09"]),
    ]
    output = []
    for year, quarter, periods in quarters:
        if periods[-1] > "2026-10":
            continue
        for geography in ("Kerala", "All India"):
            row = connection.execute(
                """SELECT COUNT(*) AS n, MIN(period) AS first_period, MAX(period) AS last_period,
                          AVG(index_centi) AS mean_index_centi
                   FROM observation
                   WHERE series='Current' AND geography_id=? AND sector_id=?
                     AND category_code='07.4' AND period BETWEEN ? AND ?""",
                (geo[geography], sector, periods[0], periods[-1]),
            ).fetchone()
            output.append({
                "financial_year": year,
                "quarter": quarter,
                "geography": geography,
                "cpi_code": "07.4",
                "cpi_concept": "Goods transport services",
                "months_expected": 3,
                "cpi_months_present": row["n"],
                "first_cpi_month": row["first_period"] or "",
                "last_cpi_month": row["last_period"] or "",
                "quarterly_mean_cpi_index": (
                    round(row["mean_index_centi"] / 100, 4)
                    if row["mean_index_centi"] is not None else ""
                ),
                "qualification": (
                    "calendar overlap only; national rail freight producer price index and "
                    "household Combined CPI goods transport service are different constructs"
                ),
            })
    connection.close()
    return output


def write_csv(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    sppi = parse_sppi()
    if len(sppi) != 14 or sppi[0]["period"] != "2023-24-Q1" or sppi[-1]["period"] != "2026-27-Q2(F)":
        raise RuntimeError(f"Unexpected railway freight coverage: {len(sppi)} rows")
    compatibility = cpi_quarter_metadata()
    write_csv(PHASE / "derived/railway_freight_sppi_quarterly.csv", sppi)
    write_csv(PHASE / "derived/railway_freight_cpi_quarterly_compatibility.csv", compatibility)
    summary = {
        "source_url": "https://eaindustry.nic.in/indx_download_2223/SPPIs_quarterly_index_202609.xlsx",
        "download_page": "https://eaindustry.nic.in/download_data_2223.asp",
        "sha256": hashlib.sha256(XLSX.read_bytes()).hexdigest(),
        "quarterly_freight_index_rows": len(sppi),
        "first_period": sppi[0]["period"],
        "last_period": sppi[-1]["period"],
        "cpi_compatibility_rows": len(compatibility),
        "notes": [
            "The OEA release identifies Q2 FY 2026-27 as provisional; the workbook's quarter header renders Q2(F), an apparent status inconsistency.",
            "The current file is a retrieval vintage, not a full as-issued revision history.",
            "Calendar matching of quarterly freight SPPI to CPI is not construct equivalence; no correlation or causal inference is computed.",
        ],
    }
    (PHASE / "derived/railway_freight_sppi_summary.json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
