#!/usr/bin/env python3
"""Compare WPI crude, PPAC Chennai pump prices and Tamil Nadu CPI."""
from calendar import monthrange
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
from hashlib import sha256
from pathlib import Path
import json
import re
import sqlite3
import subprocess

ROOT = Path(__file__).resolve().parents[2]
PHASE = ROOT / "research" / "phase6a"
PPAC_PDF = ROOT / "data" / "raw" / "publications" / "retail_sample.pdf"
PPAC_META = ROOT / "data" / "raw" / "publications" / "retail_sample.pdf.http.json"
WPI_SAMPLE = PHASE / "samples" / "mospi_wpi_crude_2025_26.json"
WPI_META = PHASE / "metadata" / "mospi_wpi_crude_2025_26.json"
CPI_DB = ROOT / "data" / "processed" / "cpi.sqlite"
PERIODS = ("2025-09", "2025-10", "2026-09", "2026-10")
CPI_CODES = ("07", "07.2.2", "07.3")


def pct(current, prior):
    if current is None or prior is None or prior == 0:
        return None
    return (current / prior - Decimal(1)) * Decimal(100)


def fmt(value, places=4):
    if value is None:
        return None
    return str(value.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP))


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def load_ppac_daily():
    meta = json.loads(PPAC_META.read_text())
    actual_hash = digest(PPAC_PDF)
    if actual_hash != meta.get("sha256"):
        raise ValueError("PPAC RSP PDF hash does not match its archived retrieval metadata")
    result = subprocess.run(
        ["pdftotext", "-layout", str(PPAC_PDF), "-"],
        capture_output=True, text=True, check=True,
    )
    text = result.stdout
    row_pattern = re.compile(
        r"^\s*(\d{1,2}-[A-Za-z]{3}-\d{2})\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)"
        r"\s+(\d{1,2}-[A-Za-z]{3}-\d{2})\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)\s*$",
        re.MULTILINE,
    )
    rows = []
    for match in row_pattern.finditer(text):
        if match.group(1) != match.group(6):
            continue
        date = datetime.strptime(match.group(1), "%d-%b-%y").date()
        rows.append({
            "date": date.isoformat(),
            "petrol_chennai_rs_per_litre": Decimal(match.group(4)),
            "diesel_chennai_rs_per_litre": Decimal(match.group(9)),
        })
    rows.sort(key=lambda row: row["date"])
    unique_dates = {row["date"] for row in rows}
    if not rows or len(unique_dates) != len(rows):
        raise ValueError("PPAC RSP rows are missing or contain duplicate dates")
    posted = re.search(r"Table Posted:\s*(\d{1,2}-[A-Za-z]{3}-\d{2})", text)
    grouped = {}
    for row in rows:
        grouped.setdefault(row["date"][:7], []).append(row)
    target = {}
    for period in PERIODS:
        year, month = map(int, period.split("-"))
        data = grouped.get(period, [])
        expected = monthrange(year, month)[1]
        target[period] = {
            "daily_rows": len(data),
            "expected_calendar_days": expected,
            "complete_calendar_coverage": len(data) == expected,
            "petrol_chennai_rs_per_litre_unique": sorted({str(r["petrol_chennai_rs_per_litre"]) for r in data}),
            "diesel_chennai_rs_per_litre_unique": sorted({str(r["diesel_chennai_rs_per_litre"]) for r in data}),
            "petrol_chennai_monthly_mean_rs_per_litre": fmt(sum((r["petrol_chennai_rs_per_litre"] for r in data), Decimal(0)) / len(data), 2) if data else None,
            "diesel_chennai_monthly_mean_rs_per_litre": fmt(sum((r["diesel_chennai_rs_per_litre"] for r in data), Decimal(0)) / len(data), 2) if data else None,
        }
    return target, {
        "url": meta.get("source_url"),
        "retrieved_at_utc": meta.get("retrieved_at_utc"),
        "http_status": meta.get("status"),
        "posted_date": datetime.strptime(posted.group(1), "%d-%b-%y").date().isoformat() if posted else None,
        "bytes": PPAC_PDF.stat().st_size,
        "sha256": actual_hash,
        "local_path": str(PPAC_PDF.relative_to(ROOT)),
        "first_daily_date": rows[0]["date"],
        "last_daily_date": rows[-1]["date"],
        "unique_daily_rows": len(rows),
    }


def load_wpi():
    meta = json.loads(WPI_META.read_text())
    actual_hash = digest(WPI_SAMPLE)
    if actual_hash != meta.get("sha256"):
        raise ValueError("WPI crude JSON hash does not match retrieval metadata")
    payload = json.loads(WPI_SAMPLE.read_text())
    month_codes = {"September": "09", "October": "10"}
    by_period = {
        f"{int(row['year']):04d}-{month_codes[row['month']]}": row
        for row in payload.get("data", [])
        if row.get("item") == "Crude Petroleum" and row.get("month") in month_codes
    }
    obs = {period: by_period.get(period) for period in PERIODS}
    if any(row is None for row in obs.values()):
        raise ValueError("WPI sample lacks one or more target comparison months")
    values = {period: Decimal(row["index_value"]) for period, row in obs.items()}
    yoy_sep = pct(values["2026-09"], values["2025-09"])
    yoy_oct = pct(values["2026-10"], values["2025-10"])
    return {
        "source": {
            "url": meta.get("request_url"), "retrieved_at_utc": meta.get("requested_at_utc"),
            "http_status": meta.get("http_status"), "sha256": actual_hash,
            "sample_path": str(WPI_SAMPLE.relative_to(ROOT)),
        },
        "base_year": "2022-23",
        "item_code": "1204010001",
        "observations": {period: {"index": row["index_value"], "item": row["item"]}
                         for period, row in obs.items()},
        "sep_to_oct_2026_index_change_pct": fmt(pct(values["2026-10"], values["2026-09"])),
        "september_2026_yoy_change_pct": fmt(yoy_sep),
        "october_2026_yoy_change_pct": fmt(yoy_oct),
        "october_minus_september_yoy_change_pp": fmt(yoy_oct - yoy_sep),
    }


def load_cpi():
    con = sqlite3.connect(f"file:{CPI_DB.as_posix()}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    integrity = con.execute("PRAGMA integrity_check").fetchone()[0]
    if integrity != "ok":
        con.close()
        raise ValueError(f"CPI database integrity check failed: {integrity}")
    sql = """SELECT o.period, o.index_centi, o.yoy_centi, o.weight_text,
                    o.imputation, k.code, k.label, o.base_year,
                    g.source_label AS geography, s.source_label AS sector
             FROM observation o
             JOIN category k ON k.code=o.category_code
             JOIN geography g ON g.geo_id=o.geography_id
             JOIN sector s ON s.sector_id=o.sector_id
             WHERE o.series='Current' AND g.source_label='Tamil Nadu'
               AND s.source_label='Combined' AND k.code IN (?, ?, ?)
               AND o.period IN (?, ?, ?, ?)"""
    records = {}
    params = (*CPI_CODES, *PERIODS)
    for row in con.execute(sql, params):
        records[(row["code"], row["period"])] = row
    statuses = {row["period"]: row["status"] for row in con.execute(
        "SELECT period,status FROM release_status_evidence WHERE series='Current' AND period IN (?,?)",
        ("2026-09", "2026-10"))}
    con.close()
    observations = {}
    for code in CPI_CODES:
        label = None
        period_values = {}
        for period in PERIODS:
            row = records.get((code, period))
            if row:
                label = row["label"]
                period_values[period] = {
                    "index": fmt(Decimal(row["index_centi"]) / 100, 2),
                    "published_yoy_inflation_pct": fmt(Decimal(row["yoy_centi"]) / 100, 2) if row["yoy_centi"] is not None else None,
                    "weight_text": row["weight_text"], "imputation": row["imputation"],
                    "base_year": row["base_year"], "geography": row["geography"],
                    "sector": row["sector"],
                }
        sep = records.get((code, "2026-09"))
        oct_ = records.get((code, "2026-10"))
        base_sep = records.get((code, "2025-09"))
        base_oct = records.get((code, "2025-10"))
        sep_idx = Decimal(sep["index_centi"]) if sep else None
        oct_idx = Decimal(oct_["index_centi"]) if oct_ else None
        sep_yoy = Decimal(sep["yoy_centi"]) if sep and sep["yoy_centi"] is not None else None
        oct_yoy = Decimal(oct_["yoy_centi"]) if oct_ and oct_["yoy_centi"] is not None else None
        observations[code] = {
            "label": label, "period_observations": period_values,
            "sep_to_oct_2026_index_change_pct": fmt(pct(oct_idx, sep_idx), 2),
            "sep_to_oct_2026_reported_yoy_change_pp": fmt((oct_yoy - sep_yoy) / 100, 2) if sep_yoy is not None and oct_yoy is not None else None,
            "sep_to_oct_2025_index_change_pct": fmt(pct(Decimal(base_oct["index_centi"]), Decimal(base_sep["index_centi"])), 2) if base_sep and base_oct else None,
        }
    return observations, statuses, integrity


def main():
    rsp_months, rsp_source = load_ppac_daily()
    wpi = load_wpi()
    cpi, release_status, integrity = load_cpi()
    output = {
        "analysis_date": "2026-12-07",
        "cpi_source": {
            "path": str(CPI_DB.relative_to(ROOT)),
            "sha256": digest(CPI_DB),
            "sqlite_open_mode": "read-only",
            "integrity_check": integrity,
        },
        "wpi_crude": wpi,
        "ppac_chennai_retail_prices": {
            "source": rsp_source,
            "period_observations": rsp_months,
            "sep_to_oct_2026_petrol_change_pct": fmt(pct(
                Decimal(rsp_months["2026-10"]["petrol_chennai_monthly_mean_rs_per_litre"]),
                Decimal(rsp_months["2026-09"]["petrol_chennai_monthly_mean_rs_per_litre"]))),
            "sep_to_oct_2026_diesel_change_pct": fmt(pct(
                Decimal(rsp_months["2026-10"]["diesel_chennai_monthly_mean_rs_per_litre"]),
                Decimal(rsp_months["2026-09"]["diesel_chennai_monthly_mean_rs_per_litre"]))),
            "oct_2025_to_oct_2026_petrol_change_pct": fmt(pct(
                Decimal(rsp_months["2026-10"]["petrol_chennai_monthly_mean_rs_per_litre"]),
                Decimal(rsp_months["2025-10"]["petrol_chennai_monthly_mean_rs_per_litre"]))),
            "oct_2025_to_oct_2026_diesel_change_pct": fmt(pct(
                Decimal(rsp_months["2026-10"]["diesel_chennai_monthly_mean_rs_per_litre"]),
                Decimal(rsp_months["2025-10"]["diesel_chennai_monthly_mean_rs_per_litre"]))),
        },
        "tamil_nadu_combined_cpi": cpi,
        "release_status": release_status,
        "interpretation_limits": [
            "WPI crude is national wholesale index data; it is not a Tamil Nadu crude purchase price.",
            "PPAC pump prices are for Chennai, not a population-weighted Tamil Nadu average.",
            "CPI indices, WPI indices and rupees per litre are distinct measures and must be compared only through within-series changes.",
            "Stable Chennai pump prices alongside a rising WPI crude index do not identify pass-through lags, taxes, margins or causal effects.",
            "Tamil Nadu Transport is a broad CPI division; the fuel and passenger-service subindices do not provide the contribution of every component.",
            "September CPI release is final and October 2026 is provisional in the frozen snapshot.",
        ],
    }
    out = PHASE / "derived" / "tn_fuel_crude_transport.json"
    out.write_text(json.dumps(output, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps({
        "output": str(out.relative_to(ROOT)),
        "ppac_daily_rows": rsp_source["unique_daily_rows"],
        "ppac_date_range": [rsp_source["first_daily_date"], rsp_source["last_daily_date"]],
        "target_period_daily_coverage": {p: rsp_months[p]["daily_rows"] for p in PERIODS},
        "wpi_crude_sep_to_oct_2026_pct": wpi["sep_to_oct_2026_index_change_pct"],
        "chennai_petrol_sep_to_oct_2026_pct": output["ppac_chennai_retail_prices"]["sep_to_oct_2026_petrol_change_pct"],
        "chennai_diesel_sep_to_oct_2026_pct": output["ppac_chennai_retail_prices"]["sep_to_oct_2026_diesel_change_pct"],
        "tn_transport_cpi": {k: cpi["07"][k] for k in ("sep_to_oct_2026_index_change_pct", "sep_to_oct_2026_reported_yoy_change_pp", "sep_to_oct_2025_index_change_pct")},
        "tn_fuel_cpi": {k: cpi["07.2.2"][k] for k in ("sep_to_oct_2026_index_change_pct", "sep_to_oct_2026_reported_yoy_change_pp")},
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
