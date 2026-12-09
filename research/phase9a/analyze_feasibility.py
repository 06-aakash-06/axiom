#!/usr/bin/env python3
"""Bounded deterministic screening for Phase 9A public-source feasibility.

Reads the frozen CPI database in read-only mode and locally captured official
Kerala, MoSPI WPI, Tamil Nadu Agrimark, and PPAC source observations. Writes
only derived files below research/phase9a/derived. This is exploratory, not a
production adapter, causal model, or validation test.
"""
from __future__ import annotations

from calendar import monthrange
from datetime import datetime
from hashlib import sha256
from itertools import combinations
from pathlib import Path
import csv
import json
import math
import re
import sqlite3
import statistics
import subprocess

ROOT = Path(__file__).resolve().parents[2]
PHASE = ROOT / "research" / "phase9a"
CPI_DB = ROOT / "data/processed/cpi.sqlite"
PRICE_CSV = PHASE / "samples/kerala_des_monthly_essential_prices_2026-12-09.csv"
WPI_DIR = PHASE / "samples"
PPAC_PDF = PHASE / "samples/ppac_metro_daily_prices_2026-12-09.pdf"
PPAC_META = PHASE / "metadata/ppac_2026-12-09.json"
PERIODS = [f"{year}-{month:02d}" for year in (2025, 2026)
           for month in range(1, 13) if (year, month) <= (2026, 10)]
MONTH_NAMES = {"January": 1, "February": 2, "March": 3, "April": 4,
               "May": 5, "June": 6, "July": 7, "August": 8,
               "September": 9, "October": 10, "November": 11,
               "December": 12}

CPI_ITEMS = {
    "Tomato": "01.1.7.2.1.01",
    "Brinjal": "01.1.7.2.1.03",
    "Potato": "01.1.7.5.1.01",
    "Onion": "01.1.7.4.1.01",
    "Rice": "01.1.1.1.1.01",
    "Milk liquid": "01.1.4.1.1.01",
    "Eggs": "01.1.4.8.1.01",
    "Coconut oil": "01.1.5.1.1.04",
    "CPI household energy": "04.5",
    "CPI electricity": "04.5.1.0.2.01",
    "CPI LPG and piped gas": "04.5.2.2.1.01",
    "CPI kerosene": "04.5.3.0.1.01",
    "CPI diesel item": "07.2.2.1.1.01",
    "CPI petrol item": "07.2.2.2.1.01",
    "CPI fuel and lubricants": "07.2.2",
    "CPI passenger transport services": "07.3",
    "CPI goods transport services": "07.4",
    "CPI transport": "07",
}
WPI_ITEMS = {
    "Potato": ("1101020101", "wpi_potato_2025_26.json"),
    "Tomato": ("1101020102", "wpi_tomato_2025_26.json"),
    "Onion": ("1101020103", "wpi_onion_2025_26.json"),
    "Brinjal": ("1101020104", "wpi_brinjal_2025_26.json"),
    "Milk": ("1101030001", "wpi_milk_2025_26.json"),
    "Rice, other than basmati": ("1301060004", "wpi_rice_other_than_basmati_2025_26.json"),
    "Coconut oil": ("1301040010", "wpi_coconut_oil_2025_26.json"),
    "Crude petroleum": ("1204010001", "wpi_crude_petroleum_2025_26.json"),
}
KERALA_ITEMS = {
    "Tomato": "Tomato (Kg.)",
    "Brinjal": "Brinjal (Kg.)",
    "Potato": "Potato (Kg.)",
    "Onion big": "Onion big (Kg.)",
    "Onion small": "Onion small (Kg.)",
    "Coconut oil Kera (Ltr)": "Coconut oil( Kera) (Ltr.)",
    "Coconut oil loose (Kg)": "Coconut oil(Loose) (Kg)",
    "Coconut oil KLF (Ltr)": "Coconut oil( KLF Nirmal) (Ltr.)",
    "Milk Milma (Ltr)": "Milk  (Milma) (Ltr.)",
    "Rice red Matta (Kg)": "Rice(red)open market  Matta (Kg.)",
    "Rice red Chamba (Kg)": "Rice(red)open market  Chamba (Kg.)",
    "Rice white Palakkadan Jaya (Kg)": "Rice(white)open mrkt  Palakkadan Jaya (Kg.)",
}
CROP_IDS = {"tomato": 8, "onion_big": 11, "onion_small": 10, "brinjal": 13}


def write_csv(path: Path, rows: list[dict], fields: list[str] | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = fields or (list(rows[0]) if rows else [])
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def month_range(first: str, last: str) -> list[str]:
    start_y, start_m = map(int, first.split("-"))
    end_y, end_m = map(int, last.split("-"))
    out = []
    year, month = start_y, start_m
    while (year, month) <= (end_y, end_m):
        out.append(f"{year:04d}-{month:02d}")
        month += 1
        if month == 13:
            year += 1; month = 1
    return out


def read_cpi() -> tuple[dict, dict]:
    con = sqlite3.connect(f"file:{CPI_DB.as_posix()}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    if con.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
        raise RuntimeError("Frozen CPI integrity check was not ok")
    geos = {r["source_label"]: r["geo_id"] for r in con.execute("SELECT geo_id,source_label FROM geography")}
    sectors = {r["source_label"]: r["sector_id"] for r in con.execute("SELECT sector_id,source_label FROM sector")}
    labels = {r["code"]: {"label": r["label"], "level": r["level"]}
              for r in con.execute("SELECT code,label,level FROM category")}
    statuses = {r["period"]: r["status"] for r in con.execute(
        "SELECT period,status FROM release_status_evidence WHERE series='Current'")}
    data, meta = {}, {}
    sql = """SELECT period,index_centi,yoy_centi,weight_text,imputation,base_year
             FROM observation WHERE series='Current' AND geography_id=?
             AND sector_id=? AND category_code=? ORDER BY period"""
    for geography in ("Kerala", "Tamil Nadu", "All India"):
        for subject, code in CPI_ITEMS.items():
            rows = list(con.execute(sql, (geos[geography], sectors["Combined"], code)))
            # The frozen CPI file includes observations beginning in 2025 for the
            # Current series; exact item code avoids same-label subclass duplicates.
            values = {r["period"]: r["index_centi"] / 100 for r in rows}
            published_yoy = {r["period"]: (r["yoy_centi"] / 100 if r["yoy_centi"] is not None else None)
                             for r in rows}
            data[("cpi", geography, subject)] = values
            meta[("cpi", geography, subject)] = {
                "code": code, "label": labels[code]["label"], "level": labels[code]["level"],
                "base_year": 2024, "sector": "Combined", "measure": "CPI index, 2024=100",
                "unit": "index points", "frequency": "monthly",
                "published_yoy": published_yoy,
                "release_status": "; ".join(f"{p}={statuses[p]}" for p in sorted(statuses)
                                              if p in values and p >= "2026-01") or "not recorded",
            }
    con.close()
    return data, meta


def read_kerala() -> tuple[dict, dict]:
    data, meta = {}, {}
    with PRICE_CSV.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    for subject, item in KERALA_ITEMS.items():
        matching = [r for r in rows if r["Item"] == item and r["Interval"] == "MONTHLY"]
        values = {r["Month Begin Date"][:7]: float(r["Current Interval Average Price"])
                  for r in matching if r["Current Interval Average Price"]}
        data[("kerala_des", "Kerala", subject)] = values
        if "(Ltr" in item:
            unit = "Rs./litre inferred from item label; CSV Unit column says Rs."
        elif "(Kg" in item:
            unit = "Rs./kg inferred from item label; CSV Unit column says Rs."
        else:
            unit = "Rs.; item-specific denominator must be checked in label"
        meta[("kerala_des", "Kerala", subject)] = {
            "code": "dataset86 label: " + item, "label": item, "level": "item",
            "base_year": None, "sector": "not stated", "measure": "current interval average retail price",
            "unit": unit, "frequency": "monthly",
            "release_status": "unversioned export; Oct-2026 page state approved, no revision history",
        }
    return data, meta


def read_kerala_agriculture() -> tuple[dict, dict]:
    path = PHASE / "derived/kerala_agri_table15_selected_monthly.csv"
    data, meta = {}, {}
    with path.open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    for row in rows:
        subject = row["commodity_as_published"]
        key = ("kerala_agri", "Kerala", subject)
        if key not in data:
            data[key] = {}
            meta[key] = {
                "code": f"Table15 row {row['table_row']}", "label": subject,
                "level": "state farm average wholesale price; variety as published",
                "base_year": None, "sector": "agriculture year 2024-25",
                "measure": "Farm Average Wholesale Price",
                "unit": row["unit"], "frequency": "monthly; Jul-2024 through Jun-2025",
                "release_status": "annual PDF; published Oct-2026, no revision history identified",
            }
        if row["value"]:
            data[key][row["period"]] = float(row["value"])
    return data, meta


def read_wpi() -> tuple[dict, dict]:
    data, meta = {}, {}
    for subject, (item_code, filename) in WPI_ITEMS.items():
        payload = json.loads((WPI_DIR / filename).read_text())
        rows = payload.get("data", [])
        values = {f"{int(r['year']):04d}-{MONTH_NAMES[r['month']]:02d}": float(r["index_value"])
                  for r in rows if r.get("item")}
        data[("wpi", "All India", subject)] = values
        first = min(values) if values else None
        last = max(values) if values else None
        # The API omits vintage/status; public OEA October release establishes
        # October 2026 as provisional and August 2026 as final.
        meta[("wpi", "All India", subject)] = {
            "code": item_code, "label": subject, "level": "item", "base_year": "2022-23",
            "sector": "All India", "measure": "WPI item index, base 2022-23",
            "unit": "index points", "frequency": "monthly", "first_period": first,
            "last_period": last,
            "release_status": "item API has no vintage field; Oct-2026 is provisional per OEA release",
        }
    return data, meta


def read_ppac() -> tuple[dict, dict]:
    meta = json.loads(PPAC_META.read_text())
    if sha256(PPAC_PDF.read_bytes()).hexdigest() != meta.get("sha256"):
        raise RuntimeError("PPAC local PDF hash does not match source metadata")
    result = subprocess.run(["pdftotext", "-layout", str(PPAC_PDF), "-"],
                            capture_output=True, text=True, check=True)
    pattern = re.compile(
        r"^\s*(\d{1,2}-[A-Za-z]{3}-\d{2})\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)"
        r"\s+(\d{1,2}-[A-Za-z]{3}-\d{2})\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)\s*$",
        re.MULTILINE,
    )
    daily = {}
    for m in pattern.finditer(result.stdout):
        if m.group(1) != m.group(6):
            continue
        date = datetime.strptime(m.group(1), "%d-%b-%y").date().isoformat()
        daily[date] = {"petrol": float(m.group(4)), "diesel": float(m.group(9))}
    if not daily:
        raise RuntimeError("Could not parse PPAC source rows")
    monthly = {}
    for period in sorted({d[:7] for d in daily}):
        vals = [v for d, v in daily.items() if d.startswith(period)]
        year, month = map(int, period.split("-"))
        expected = monthrange(year, month)[1]
        if len(vals) == expected:
            monthly[period] = {k: statistics.mean(v[k] for v in vals) for k in ("petrol", "diesel")}
    result_meta = {
        "publisher": "PPAC, Ministry of Petroleum and Natural Gas",
        "source_url": meta.get("url"), "retrieved_at": meta.get("retrieved_at_utc"),
        "sha256": meta.get("sha256"), "posted_date": meta.get("posted_date"),
        "daily_rows": len(daily), "first_date": min(daily), "last_date": max(daily),
        "complete_calendar_months": len(monthly),
        "unit": "Rs./litre; Chennai city value from four-metro table",
    }
    return {("ppac", "Chennai", k): {p: v[k] for p, v in monthly.items()}
            for k in ("petrol", "diesel")}, result_meta


def monthly_changes(values: dict) -> dict:
    result = {}
    for period in sorted(values):
        year, month = map(int, period.split("-"))
        prev = f"{year - 1:04d}-12" if month == 1 else f"{year:04d}-{month - 1:02d}"
        if prev in values and values[prev] != 0:
            result[period] = 100 * (values[period] / values[prev] - 1)
    return result


def corr(x: list[float], y: list[float]) -> float | None:
    if len(x) < 3 or len(x) != len(y) or len(set(x)) < 2 or len(set(y)) < 2:
        return None
    return statistics.correlation(x, y)


def ranks(values: list[float]) -> list[float]:
    order = sorted(range(len(values)), key=values.__getitem__)
    result = [0.0] * len(values)
    i = 0
    while i < len(order):
        j = i + 1
        while j < len(order) and values[order[j]] == values[order[i]]:
            j += 1
        rank = ((i + 1) + j) / 2
        for k in range(i, j):
            result[order[k]] = rank
        i = j
    return result


def paired(values_x: dict, values_y: dict, lag: int = 0):
    # Positive lag means x at month t is aligned to y at month t+lag.
    xs, ys, periods = [], [], []
    y_changes = monthly_changes(values_y)
    for p, x in monthly_changes(values_x).items():
        if p not in PERIODS:
            continue
        yi = PERIODS.index(p)
        target_i = yi + lag
        if 0 <= target_i < len(PERIODS):
            q = PERIODS[target_i]
            if q in y_changes:
                xs.append(x); ys.append(y_changes[q]); periods.append((p, q))
    return xs, ys, periods


def relationship_row(x_id, y_id, values, lag, relationship_type, caveat, window="full"):
    xs, ys, periods = paired(values[x_id], values[y_id], lag)
    keep = list(range(len(periods)))
    if window == "early":
        keep = [i for i, (p, q) in enumerate(periods)
                if "2025-01" <= p <= "2025-10" and "2025-01" <= q <= "2025-10"]
    elif window == "late":
        keep = [i for i, (p, q) in enumerate(periods)
                if "2026-01" <= p <= "2026-09" and "2026-01" <= q <= "2026-09"]
    elif window == "exclude_provisional_october":
        keep = [i for i, (p, q) in enumerate(periods) if p != "2026-10" and q != "2026-10"]
    xs, ys = [xs[i] for i in keep], [ys[i] for i in keep]
    filtered_periods = [periods[i] for i in keep]
    p = [pair[0] for pair in filtered_periods]
    n = len(xs)
    pear = corr(xs, ys)
    spear = corr(ranks(xs), ranks(ys)) if n >= 3 else None
    return {
        "series_x": "/".join(x_id), "series_y": "/".join(y_id), "relation_type": relationship_type,
        "lag_months_x_leads_y": lag, "window": window, "n_monthly_changes": n,
        "first_x_change_period": min(p) if p else None, "last_x_change_period": max(p) if p else None,
        "pearson_r_monthly_pct_changes": round(pear, 4) if pear is not None else None,
        "spearman_rho_monthly_pct_changes": round(spear, 4) if spear is not None else None,
        "caveat": caveat,
    }


def mad_flags(series_id, values):
    changes = {p: v for p, v in monthly_changes(values).items() if "2025-01" <= p <= "2026-10"}
    vals = list(changes.values())
    if len(vals) < 8:
        return []
    med = statistics.median(vals)
    mad = statistics.median(abs(v - med) for v in vals)
    if mad == 0:
        return []
    out = []
    for period, value in changes.items():
        robust_z = 0.6745 * (value - med) / mad
        if abs(robust_z) >= 3.5:
            out.append({"series": series_id, "period": period,
                        "monthly_pct_change": round(value, 3), "median_change": round(med, 3),
                        "MAD": round(mad, 3), "robust_z": round(robust_z, 3),
                        "interpretation": "retrospective screen only; not event attribution or validated threshold"})
    return out


def agrimark_spatial_screen() -> list[dict]:
    rows = []
    for crop in CROP_IDS:
        maps = {}
        for date in ("2026-09-15", "2026-10-15"):
            filename = PHASE / f"samples/tn_agrimark_{date}_{crop}.json"
            if not filename.exists():
                continue
            payload = json.loads(filename.read_text())
            # Use only explicitly published min/max price fields. Do not infer
            # the meaning of quantity or the API-only modal field.
            maps[date] = {market: (float(rec["min"]), float(rec["max"]))
                          for market, rec in payload.items()
                          if rec.get("min") not in (None, "") and rec.get("max") not in (None, "")}
        if set(maps) != {"2026-09-15", "2026-10-15"}:
            continue
        common = sorted(set(maps["2026-09-15"]) & set(maps["2026-10-15"]))
        changes = {"min": [], "max": []}
        for market in common:
            for field, idx in (("min", 0), ("max", 1)):
                a, b = maps["2026-09-15"][market][idx], maps["2026-10-15"][market][idx]
                changes[field].append((b / a - 1) * 100 if a else 0.0)
        rows.append({
            "crop": crop, "sep_15_market_records": len(maps["2026-09-15"]),
            "oct_15_market_records": len(maps["2026-10-15"]), "market_names_in_both": len(common),
            "common_market_min_price_direction_up": sum(x > 0 for x in changes["min"]),
            "common_market_min_price_direction_down": sum(x < 0 for x in changes["min"]),
            "common_market_min_price_unchanged": sum(x == 0 for x in changes["min"]),
            "common_market_median_min_pct_change": round(statistics.median(changes["min"]), 3) if common else None,
            "common_market_median_max_pct_change": round(statistics.median(changes["max"]), 3) if common else None,
            "interpretation": "two single-day posted/set price snapshots, changing market coverage; not transaction-weighted or a monthly mean",
        })
    return rows


def main():
    values, meta = {}, {}
    cpi_data, cpi_meta = read_cpi(); values.update(cpi_data); meta.update(cpi_meta)
    kd, km = read_kerala(); values.update(kd); meta.update(km)
    ad, am = read_kerala_agriculture(); values.update(ad); meta.update(am)
    wd, wm = read_wpi(); values.update(wd); meta.update(wm)
    pd, pm = read_ppac(); values.update(pd)

    coverage_rows = []
    for series_id, vals in values.items():
        m = meta.get(series_id, {})
        periods = sorted(vals)
        if series_id[0] in ("cpi", "wpi"):
            expected = PERIODS
        elif series_id[0] == "kerala_des":
            expected = month_range("2024-05", "2026-11")
        elif series_id[0] == "kerala_agri":
            expected = month_range("2024-07", "2025-06")
        elif series_id[0] == "ppac":
            expected = month_range(periods[0], periods[-1]) if periods else []
        else:
            expected = []
        missing = [p for p in expected if p not in vals]
        target_missing = [p for p in PERIODS if p not in vals]
        coverage_rows.append({
            "series_id": "/".join(series_id), "publisher_or_dataset": series_id[0],
            "concept": series_id[-1], "geography": series_id[1],
            "statistical_grain": m.get("sector", "daily city pump series rolled to complete-calendar months"),
            "frequency": m.get("frequency", "monthly mean of complete daily calendar observations"),
            "measure": m.get("measure", "monthly city retail selling price"),
            "unit": m.get("unit", "Rs./litre"), "identifier": m.get("code", ""),
            "base_year": m.get("base_year", ""), "observations": len(vals),
            "first_period": periods[0] if periods else None, "last_period": periods[-1] if periods else None,
            "expected_periods_in_series_window": len(expected),
            "missing_periods_in_series_window": ";".join(missing),
            "expected_months_jan2025_oct2026": len(PERIODS),
            "missing_months_jan2025_oct2026": ";".join(target_missing),
            "release_status_or_vintage": m.get("release_status", "see source-specific metadata"),
        })
    write_csv(PHASE / "derived/series_coverage.csv", coverage_rows)

    compatibility = []
    pairs = [
        *(("Kerala DES vs Kerala CPI", ("kerala_des", "Kerala", k), ("cpi", "Kerala", k),
           "same state and label; price level versus item index; same month, different statistical collection")
          for k in ("Tomato", "Brinjal", "Potato")),
        *(("Kerala DES variety vs Kerala CPI", ("kerala_des", "Kerala", k), ("cpi", "Kerala", "Onion"),
           "state and month align; CPI onion is generic while DES separates bulb varieties; no weighting map")
          for k in ("Onion big", "Onion small")),
        *(("National WPI vs All-India CPI", ("wpi", "All India", w), ("cpi", "All India", c),
           "same broad concept and national monthly scope; different price stages, base years and construction")
          for w, c in (("Tomato", "Tomato"), ("Potato", "Potato"), ("Onion", "Onion"),
                       ("Brinjal", "Brinjal"), ("Milk", "Milk liquid"),
                       ("Rice, other than basmati", "Rice"),
                       ("Coconut oil", "Coconut oil"))),
        *(("Kerala DES brand/variety vs Kerala CPI", ("kerala_des", "Kerala", k), ("cpi", "Kerala", c),
           qualification)
          for k, c, qualification in (
              ("Coconut oil Kera (Ltr)", "Coconut oil", "brand-specific Kerala retail price vs broad CPI item basket; same state/month, not same price sample"),
              ("Coconut oil loose (Kg)", "Coconut oil", "loose oil price/kg vs broad CPI coconut-oil item; denominator differs and no conversion applied"),
              ("Coconut oil KLF (Ltr)", "Coconut oil", "brand-specific series with only 19/31 months; no coverage outside May-2024 to May-2026"),
              ("Milk Milma (Ltr)", "Milk liquid", "Milma brand-specific price vs broad CPI liquid-milk item"),
              ("Rice red Matta (Kg)", "Rice", "named Kerala rice variety vs broad CPI rice item"),
              ("Rice red Chamba (Kg)", "Rice", "named Kerala rice variety vs broad CPI rice item"),
              ("Rice white Palakkadan Jaya (Kg)", "Rice", "named Kerala rice variety vs broad CPI rice item"),
          )),
        ("Kerala farm coconut vs Kerala retail Kera oil", ("kerala_agri", "Kerala", "Coconut Medium Ripe Without Husk"), ("kerala_des", "Kerala", "Coconut oil Kera (Ltr)"),
         "12 shared months Jul-2024 to Jun-2025; raw coconut vs processed oil and quintal vs litre; level comparison invalid without processing/yield data"),
        ("Kerala farm coconut vs Kerala CPI coconut oil", ("kerala_agri", "Kerala", "Coconut Medium Ripe Without Husk"), ("cpi", "Kerala", "Coconut oil"),
         "six shared months Jan-2025 to Jun-2025; only five within-window changes; raw input vs processed retail basket, underpowered"),
        ("Kerala paddy wholesale vs Kerala CPI rice", ("kerala_agri", "Kerala", "Paddy Local - High Yielding"), ("cpi", "Kerala", "Rice"),
         "six shared months Jan-2025 to Jun-2025; paddy/rice transformation and mill yields absent; only five within-window changes"),
        ("Kerala farm brinjal vs Kerala CPI brinjal", ("kerala_agri", "Kerala", "Brinjal Local"), ("cpi", "Kerala", "Brinjal"),
         "only two farm price months in 2024-25 (Mar and Jun); not a usable time-series intersection"),
    ]
    for pair_name, a, b, qualification in pairs:
        ap, bp = set(values[a]), set(values[b])
        common = sorted(ap & bp)
        missing = [p for p in PERIODS if p not in ap or p not in bp]
        compatibility.append({
            "pair": pair_name, "series_a": "/".join(a), "series_b": "/".join(b),
            "common_months": len(common), "first_common_month": common[0] if common else None,
            "last_common_month": common[-1] if common else None,
            "missing_months_from_jan2025_oct2026": ";".join(missing),
            "compatibility_class": ("qualified descriptive comparison" if common else "unavailable"),
            "qualification": qualification,
        })
    # Explicit state-to-national and commodity-stage bridges. These rows are
    # intentionally labelled as context/compatibility evidence, not equivalent
    # price populations or directly comparable price levels.
    compatibility.extend([
        {"pair": "National WPI coconut oil vs Kerala CPI coconut oil",
         "series_a": "wpi/All India/Coconut oil", "series_b": "cpi/Kerala/Coconut oil",
         "common_months": 22, "first_common_month": "2025-01", "last_common_month": "2026-10",
         "missing_months_from_jan2025_oct2026": "", "compatibility_class": "contextual monthly co-movement only",
         "qualification": "national WPI vs state CPI; different geography, stage and bases; compare changes only, not levels or state input exposure"},
        {"pair": "Kerala coconut production vs Kerala coconut farm wholesale / retail oil",
         "series_a": "kerala_agri/Coconut area and production 2024-25", "series_b": "kerala_agri Table15 / DES dataset86",
         "common_months": 1, "first_common_month": "2024-07/2025-06 annual", "last_common_month": "2024-07/2025-06 annual",
         "missing_months_from_jan2025_oct2026": "not monthly; one annual crop year",
         "compatibility_class": "contextual annual production only",
         "qualification": "area 754162.11 ha and production 5149.25 million nuts are one annual estimate; not aligned monthly supply or cause evidence"},
    ])
    write_csv(PHASE / "derived/compatibility_matrix.csv", compatibility)

    relationships = []
    caveat_same = "At most 21 monthly changes; shared seasonality, trend, collection differences, and multiple comparisons remain; correlation is not causation."
    same_pairs = [
        *(("kerala_des", "Kerala", x, "cpi", "Kerala", y)
          for x, y in (("Tomato", "Tomato"), ("Brinjal", "Brinjal"), ("Potato", "Potato"),
                       ("Onion big", "Onion"), ("Onion small", "Onion"),
                       ("Coconut oil Kera (Ltr)", "Coconut oil"),
                       ("Coconut oil loose (Kg)", "Coconut oil"),
                       ("Coconut oil KLF (Ltr)", "Coconut oil"),
                       ("Milk Milma (Ltr)", "Milk liquid"),
                       ("Rice red Matta (Kg)", "Rice"),
                       ("Rice white Palakkadan Jaya (Kg)", "Rice"))),
        *(("wpi", "All India", x, "cpi", "All India", y)
          for x, y in (("Tomato", "Tomato"), ("Potato", "Potato"), ("Onion", "Onion"),
                       ("Brinjal", "Brinjal"), ("Milk", "Milk liquid"),
                       ("Rice, other than basmati", "Rice"),
                       ("Coconut oil", "Coconut oil"))),
        *(("wpi", "All India", x, "cpi", "Kerala", y)
          for x, y in (("Coconut oil", "Coconut oil"), ("Tomato", "Tomato"), ("Brinjal", "Brinjal"))),
        (("kerala_agri", "Kerala", "Coconut Medium Ripe Without Husk", "kerala_des", "Kerala", "Coconut oil Kera (Ltr)")),
        (("kerala_agri", "Kerala", "Coconut Medium Ripe Without Husk", "cpi", "Kerala", "Coconut oil")),
        (("kerala_agri", "Kerala", "Paddy Local - High Yielding", "cpi", "Kerala", "Rice")),
    ]
    for a0, ag, ax, b0, bg, by in same_pairs:
        a, b = (a0, ag, ax), (b0, bg, by)
        for lag in (0, 1, 2):
            if a0 == "kerala_des":
                relationship_type = "Kerala retail price vs Kerala CPI item"
            elif a0 == "wpi" and bg == "Kerala":
                relationship_type = "national WPI vs Kerala CPI item"
            elif a0 == "wpi":
                relationship_type = "national WPI vs national CPI item"
            else:
                relationship_type = "Kerala farm wholesale price vs consumer index/price"
            relationships.append(relationship_row(a, b, values, lag, relationship_type, caveat_same))
            relationships.append(relationship_row(a, b, values, lag, relationship_type,
                                                   caveat_same + " Excludes provisional Oct-2026 change.",
                                                   window="exclude_provisional_october"))
        for window in ("early", "late"):
            relationships.append(relationship_row(a, b, values, 0,
                                                   relationship_type,
                                                   caveat_same + " Split window is underpowered.", window=window))

    # Combinate systematic within-domain screens. These are lead discovery
    # candidates only, not graph assertions.
    domains = {
        "Kerala DES cross-commodity": [k for k in values if k[0] == "kerala_des"],
        "National WPI cross-commodity": [k for k in values if k[0] == "wpi" and k[-1] != "Crude petroleum"],
        "All-India CPI cross-commodity": [k for k in values if k[0] == "cpi" and k[1] == "All India" and k[-1] in
                                          ("Tomato", "Brinjal", "Potato", "Onion", "Rice", "Milk liquid", "Eggs", "Coconut oil")],
    }
    for domain, series in domains.items():
        for a, b in combinations(series, 2):
            row = relationship_row(a, b, values, 0, "within-domain cross-commodity co-movement",
                                   caveat_same + " No structural supply relationship is established.")
            row["screen_domain"] = domain
            relationships.append(row)

    energy_pairs = [
        (("wpi", "All India", "Crude petroleum"), ("ppac", "Chennai", "petrol"), "national crude WPI vs Chennai petrol RSP"),
        (("wpi", "All India", "Crude petroleum"), ("ppac", "Chennai", "diesel"), "national crude WPI vs Chennai diesel RSP"),
        (("ppac", "Chennai", "petrol"), ("cpi", "Tamil Nadu", "CPI petrol item"), "Chennai city petrol RSP vs Tamil Nadu CPI petrol item"),
        (("ppac", "Chennai", "diesel"), ("cpi", "Tamil Nadu", "CPI diesel item"), "Chennai city diesel RSP vs Tamil Nadu CPI diesel item"),
    ]
    # CPI fuel and transport group series are loaded as exact category codes
    # alongside CPI item series in read_cpi(); they remain distinct concepts.
    for x, y, name in energy_pairs:
        if y[0] == "cpi":
            relationships.append(relationship_row(x, y, values, 0, name,
                "The CPI item may use the same or overlapping price quotes as Chennai RSP; very high co-movement is measurement consistency, not independent causal confirmation; Chennai is not statewide."))
            continue
        for lag in (0, 1, 2):
            relationships.append(relationship_row(x, y, values, lag, name,
                "22-month change window; national WPI crude is a different product-stage series from Chennai RSP; no causal inference."))
    for fuel, item_name in (("petrol", "CPI petrol item"), ("diesel", "CPI diesel item")):
        for cpi_name in ("CPI fuel and lubricants", item_name,
                         "CPI passenger transport services", "CPI goods transport services", "CPI transport"):
            for lag in (0, 1, 2):
                relationships.append(relationship_row(("ppac", "Chennai", fuel),
                    ("cpi", "Tamil Nadu", cpi_name), values, lag, f"Chennai {fuel} vs Tamil Nadu {cpi_name}",
                    "City pump observations vs state CPI category; service basket is broader; small 21-change sample; correlation is not contribution or causation."))

    write_csv(PHASE / "derived/exploratory_relationship_screen.csv", relationships)
    flags = []
    for series_id, vals in values.items():
        if series_id[0] in ("kerala_des", "wpi", "ppac"):
            flags.extend(mad_flags("/".join(series_id), vals))
    write_csv(PHASE / "derived/robust_movement_flags.csv", flags)
    agrimark = agrimark_spatial_screen()
    write_csv(PHASE / "derived/tn_agrimark_two_date_spatial_screen.csv", agrimark)

    summary = {
        "scope": "descriptive exploratory screen only",
        "window": {"start": "2025-01", "end": "2026-10", "monthly_levels": 22,
                   "maximum_monthly_changes": 21},
        "cpi_database_sha256": sha256(CPI_DB.read_bytes()).hexdigest(),
        "kerala_csv_sha256": sha256(PRICE_CSV.read_bytes()).hexdigest(),
        "ppac": pm,
        "series_count": len(values), "screened_relationship_rows": len(relationships),
        "robust_movement_flag_count": len(flags), "tn_agrimark_spatial_rows": agrimark,
        "limits": [
            "Monthly price/index changes are used to reduce spurious level-trend correlations; this does not remove seasonality or confounding.",
            "Only 22 levels / at most 21 changes are available, less than two full annual cycles.",
            "Pairwise and lag screens involve multiple comparisons and are not confirmatory; no p-values or causal estimates are reported.",
            "2026-10 CPI is provisional; 2026-10 WPI item vintage is provisionally published by OEA.",
            "The Tamil Nadu Agrimark two-date screen is a comparison of single-day official posted/set min/max prices; market identity coverage changes and API qty/modal fields are not interpreted.",
            "Production, arrivals, freight quantities, rainfall, electricity tariff histories and household-energy price histories are not in the aligned local sample set.",
        ],
    }
    (PHASE / "derived/analysis_summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps({"outputs": [
        "derived/series_coverage.csv", "derived/compatibility_matrix.csv",
        "derived/exploratory_relationship_screen.csv", "derived/robust_movement_flags.csv",
        "derived/tn_agrimark_two_date_spatial_screen.csv", "derived/analysis_summary.json"],
        "series_count": len(values), "relationship_rows": len(relationships),
        "robust_movement_flags": len(flags), "agrimark_spatial": agrimark,
        "ppac": pm}, indent=2))


if __name__ == "__main__":
    main()
