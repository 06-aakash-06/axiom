#!/usr/bin/env python3
"""Reproduce the Kerala state-price versus frozen CPI comparison.

Reads the public Ecostat CSV and CPI SQLite snapshot in read-only mode. It
uses only Python's standard library and writes one derived JSON artifact.
"""
from decimal import Decimal, ROUND_HALF_UP
from hashlib import sha256
from pathlib import Path
from html import unescape
import csv
import json
import re
import sqlite3

ROOT = Path(__file__).resolve().parents[2]
PHASE = ROOT / "research" / "phase6a"
PRICE_NAME = "verify2_kerala_monthly_essential_dataset_download.csv"
PRICE_META = "verify2_kerala_monthly_essential_dataset_download.json"
PRICE_URL = "https://ecostat.kerala.gov.in/dataset-download/86"
WPI_PATH = PHASE / "samples" / "mospi_wpi_onion_2025_26.json"
WPI_META_PATH = PHASE / "metadata" / "mospi_wpi_onion_2025_26.json"
CPI_DB = ROOT / "data" / "processed" / "cpi.sqlite"
PERIODS = ("2025-09", "2025-10", "2026-09", "2026-10")
PRICE_ITEMS = ("Onion big (Kg.)", "Onion small (Kg.)", "Brinjal (Kg.)")
CPI_ITEMS = ("Onion", "Brinjal")


def dec(value):
    return None if value in (None, "") else Decimal(str(value))


def pct(current, prior):
    return None if not current or not prior else (current / prior - Decimal(1)) * Decimal(100)


def fmt(value, places=4):
    if value is None:
        return None
    return str(value.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP))


def load_prices():
    path = PHASE / "samples" / PRICE_NAME
    meta = json.loads((PHASE / "metadata" / PRICE_META).read_text())
    body = path.read_bytes()
    digest = sha256(body).hexdigest()
    if digest != meta.get("sha256"):
        raise ValueError("Ecostat CSV SHA-256 does not match its retrieval metadata")
    with path.open(newline="", encoding="utf-8-sig") as stream:
        rows = list(csv.DictReader(stream))
    return rows, {"url": PRICE_URL, "retrieved_at_utc": meta.get("requested_at_utc"),
                  "http_status": meta.get("http_status"), "bytes": len(body), "sha256": digest,
                  "path": str(path.relative_to(ROOT))}


def load_page_records(name):
    sample = PHASE / "samples" / f"{name}.html"
    metadata = json.loads((PHASE / "metadata" / f"{name}.json").read_text())
    text = unescape(sample.read_text(errors="replace"))
    match = re.search(r'"dataTable"\s*:\s*\{"current_page"\s*:\s*(\d+)\s*,\s*"data"\s*:', text)
    if not match:
        return [], {"url": metadata.get("request_url"), "page": None,
                    "http_status": metadata.get("http_status"), "sha256": metadata.get("sha256")}
    rows, _ = json.JSONDecoder().raw_decode(text, text.index("[", match.end()))
    return rows, {"url": metadata.get("request_url"), "page": int(match.group(1)),
                  "http_status": metadata.get("http_status"), "sha256": metadata.get("sha256"),
                  "retrieved_at_utc": metadata.get("requested_at_utc")}


def load_cpi():
    uri = f"file:{CPI_DB.as_posix()}?mode=ro"
    con = sqlite3.connect(uri, uri=True)
    con.row_factory = sqlite3.Row
    integrity = con.execute("PRAGMA integrity_check").fetchone()[0]
    if integrity != "ok":
        con.close()
        raise ValueError(f"CPI database integrity check failed: {integrity}")
    observations = {}
    sql = """SELECT o.period, o.base_year, o.series, g.source_label AS geography,
                    s.source_label AS sector, k.code AS category_code,
                    k.label AS category, o.index_centi, o.yoy_centi, o.weight_text,
                    o.imputation
             FROM observation o
             JOIN geography g ON g.geo_id=o.geography_id
             JOIN sector s ON s.sector_id=o.sector_id
             JOIN category k ON k.code=o.category_code
             WHERE o.series='Current' AND g.source_label='Kerala'
               AND s.source_label='Combined' AND o.period IN (?, ?, ?, ?)
               AND k.label IN ('Onion','Brinjal')"""
    for row in con.execute(sql, PERIODS):
        observations[(row["category"], row["period"])] = row
    releases = {row["period"]: row["status"] for row in con.execute(
        "SELECT period,status FROM release_status_evidence WHERE series='Current' AND period IN (?,?)",
        ("2026-09", "2026-10"))}
    con.close()
    return observations, releases


def load_all_india_onion_cpi():
    uri = f"file:{CPI_DB.as_posix()}?mode=ro"
    con = sqlite3.connect(uri, uri=True)
    con.row_factory = sqlite3.Row
    integrity = con.execute("PRAGMA integrity_check").fetchone()[0]
    if integrity != "ok":
        con.close()
        raise ValueError(f"CPI database integrity check failed: {integrity}")
    sql = """SELECT o.period, o.index_centi, o.yoy_centi, o.base_year,
                    o.series, s.source_label AS sector, k.code AS category_code
             FROM observation o
             JOIN geography g ON g.geo_id=o.geography_id
             JOIN sector s ON s.sector_id=o.sector_id
             JOIN category k ON k.code=o.category_code
             WHERE o.series='Current' AND g.source_label='All India'
               AND s.source_label='Combined' AND k.label='Onion'
               AND o.period IN (?, ?, ?, ?)"""
    rows = {row["period"]: row for row in con.execute(sql, PERIODS)}
    con.close()
    return rows


def load_wpi_onion():
    body = WPI_PATH.read_bytes()
    meta = json.loads(WPI_META_PATH.read_text())
    digest = sha256(body).hexdigest()
    if digest != meta.get("sha256"):
        raise ValueError("WPI onion sample SHA-256 does not match retrieval metadata")
    data = json.loads(body.decode("utf-8"))["data"]
    month_codes = {"September": "09", "October": "10"}
    by_period = {f"{int(r['year']):04d}-{month_codes[r['month']]}": r
                 for r in data if r.get("item") == "Onion" and r.get("month") in month_codes}
    observations = {period: by_period.get(period) for period in PERIODS}
    return observations, {
        "url": meta.get("request_url"), "retrieved_at_utc": meta.get("requested_at_utc"),
        "http_status": meta.get("http_status"), "sha256": digest,
        "path": str(WPI_PATH.relative_to(ROOT)),
    }


def compare_national_cpi_and_wpi():
    cpi = load_all_india_onion_cpi()
    wpi, wpi_source = load_wpi_onion()
    cpi_observations = {}
    for period, row in cpi.items():
        cpi_observations[period] = {
            "index": fmt(Decimal(row["index_centi"]) / 100, 2),
            "published_yoy_inflation_pct": fmt(Decimal(row["yoy_centi"]) / 100, 2) if row["yoy_centi"] is not None else None,
            "base_year": row["base_year"], "sector": row["sector"],
            "category_code": row["category_code"],
        }
    wpi_observations = {period: {
        "index": row["index_value"], "base_year": row["base_year"],
        "item_code": "1101020103", "item": row["item"],
    } for period, row in wpi.items() if row}
    cpi_sep = Decimal(cpi["2026-09"]["index_centi"])
    cpi_oct = Decimal(cpi["2026-10"]["index_centi"])
    cpi_yoy_sep = Decimal(cpi["2026-09"]["yoy_centi"])
    cpi_yoy_oct = Decimal(cpi["2026-10"]["yoy_centi"])
    wpi_sep = dec(wpi["2026-09"]["index_value"])
    wpi_oct = dec(wpi["2026-10"]["index_value"])
    wpi_yoy_sep = pct(wpi_sep, dec(wpi["2025-09"]["index_value"]))
    wpi_yoy_oct = pct(wpi_oct, dec(wpi["2025-10"]["index_value"]))
    return {
        "geographies": {"cpi": "All India", "wpi": "India"},
        "cpi_observations": cpi_observations,
        "wpi_observations": wpi_observations,
        "wpi_source": wpi_source,
        "cpi_sep_to_oct_2026_index_change_pct": fmt(pct(cpi_oct, cpi_sep), 2),
        "cpi_sep_to_oct_2026_reported_yoy_change_pp": fmt((cpi_yoy_oct - cpi_yoy_sep) / 100, 2),
        "cpi_sep_to_oct_2025_index_change_pct": fmt(pct(Decimal(cpi["2025-10"]["index_centi"]), Decimal(cpi["2025-09"]["index_centi"])), 2),
        "wpi_sep_to_oct_2026_index_change_pct": fmt(pct(wpi_oct, wpi_sep)),
        "wpi_september_2026_yoy_change_pct": fmt(wpi_yoy_sep),
        "wpi_october_2026_yoy_change_pct": fmt(wpi_yoy_oct),
        "wpi_october_minus_september_yoy_change_pp": fmt(wpi_yoy_oct - wpi_yoy_sep),
        "interpretation": "National wholesale and consumer indices moved in different directions in this adjacent-month comparison; descriptive only, not evidence of a causal pass-through effect.",
    }


def main():
    price_rows, price_source = load_prices()
    onion_page_rows, onion_page_meta = load_page_records("verify2_kerala_monthly_essential_search_onion")
    brinjal_page_rows, brinjal_page_meta = load_page_records("verify2_kerala_monthly_essential_search_brinjal")
    cpi_rows, release_status = load_cpi()
    all_dates = sorted({r["Month Begin Date"] for r in price_rows if r.get("Month Begin Date")})
    items = sorted({r["Item"] for r in price_rows if r.get("Item")})
    coverage = {}
    for item in PRICE_ITEMS:
        by_date = {r["Month Begin Date"]: r for r in price_rows if r.get("Item") == item}
        dates = sorted(by_date)
        expected = []
        if dates:
            y, m = map(int, dates[0][:7].split("-"))
            end_y, end_m = map(int, dates[-1][:7].split("-"))
            while (y, m) <= (end_y, end_m):
                expected.append(f"{y:04d}-{m:02d}-01")
                m += 1
                if m == 13:
                    y, m = y + 1, 1
        coverage[item] = {"rows": len(dates), "first_period": dates[0] if dates else None,
                          "last_period": dates[-1] if dates else None,
                          "missing_periods": [p for p in expected if p not in by_date]}

    price_compare = {}
    for item in PRICE_ITEMS:
        by_period = {r["Month Begin Date"][:7]: r for r in price_rows if r.get("Item") == item}
        records = {}
        for period in PERIODS:
            row = by_period.get(period)
            if row:
                records[period] = {
                    "price_per_kg_rs": row["Current Interval Average Price"],
                    "previous_interval_price_rs": row["Prev Interval Average Price"],
                    "previous_year_same_interval_price_rs": row["Prev Yr Interval Average Price"],
                    "unit_label": row["Current Interval Average Price Unit"],
                    "interval": row["Interval"],
                }
        sep, oct_ = by_period.get("2026-09"), by_period.get("2026-10")
        sep_p, oct_p = (dec(sep["Current Interval Average Price"]), dec(oct_["Current Interval Average Price"])) if sep and oct_ else (None, None)
        sep_yoy = pct(dec(sep["Current Interval Average Price"]), dec(sep["Prev Yr Interval Average Price"])) if sep else None
        oct_yoy = pct(dec(oct_["Current Interval Average Price"]), dec(oct_["Prev Yr Interval Average Price"])) if oct_ else None
        price_compare[item] = {
            "period_observations": records,
            "sep_to_oct_2026_price_change_pct": fmt(pct(oct_p, sep_p)),
            "september_2026_yoy_price_change_pct": fmt(sep_yoy),
            "october_2026_yoy_price_change_pct": fmt(oct_yoy),
            "october_minus_september_yoy_price_change_pp": fmt(oct_yoy - sep_yoy) if oct_yoy is not None and sep_yoy is not None else None,
        }

    internal_ids = {}
    for label, item_id, rows in (("Onion big (Kg.)", "Onion big", onion_page_rows),
                                 ("Onion small (Kg.)", "Onion small", onion_page_rows),
                                 ("Brinjal (Kg.)", "Brinjal", brinjal_page_rows)):
        row = next((r for r in rows if r.get("date") == "2026-10-01" and r.get("dim_2_name") == label), None)
        internal_ids[label] = ({"internal_dimension_id": row.get("dim_2"),
                                "row_updated_at_utc": row.get("updated_at"),
                                "approved_flag": row.get("approved")}
                               if row else None)

    cpi_compare = {}
    for item in CPI_ITEMS:
        period_rows = {}
        for period in PERIODS:
            row = cpi_rows.get((item, period))
            if row:
                period_rows[period] = {
                    "index": fmt(Decimal(row["index_centi"]) / 100, 2),
                    "published_yoy_inflation_pct": fmt(Decimal(row["yoy_centi"]) / 100, 2) if row["yoy_centi"] is not None else None,
                    "weight_text": row["weight_text"], "category_code": row["category_code"],
                    "imputation": row["imputation"], "series": row["series"], "base_year": row["base_year"],
                    "sector": row["sector"],
                }
        sep, oct_ = cpi_rows.get((item, "2026-09")), cpi_rows.get((item, "2026-10"))
        index_sep = Decimal(sep["index_centi"]) if sep else None
        index_oct = Decimal(oct_["index_centi"]) if oct_ else None
        yoy_sep = Decimal(sep["yoy_centi"]) if sep and sep["yoy_centi"] is not None else None
        yoy_oct = Decimal(oct_["yoy_centi"]) if oct_ and oct_["yoy_centi"] is not None else None
        base_sep = cpi_rows.get((item, "2025-09"))
        base_oct = cpi_rows.get((item, "2025-10"))
        cpi_compare[item] = {
            "period_observations": period_rows,
            "sep_to_oct_2026_index_change_pct": fmt(pct(index_oct, index_sep), 2),
            "sep_to_oct_2026_reported_yoy_change_pp": fmt((yoy_oct - yoy_sep) / 100, 2) if yoy_oct is not None and yoy_sep is not None else None,
            "sep_to_oct_2025_index_change_pct": fmt(pct(Decimal(base_oct["index_centi"]), Decimal(base_sep["index_centi"])), 2) if base_sep and base_oct else None,
        }

    cpi_hash = sha256(CPI_DB.read_bytes()).hexdigest()
    national_comparison = compare_national_cpi_and_wpi()
    output = {
        "analysis_date": "2026-12-07",
        "price_source": price_source,
        "cpi_source": {"path": str(CPI_DB.relative_to(ROOT)), "sha256": cpi_hash,
                       "sqlite_open_mode": "read-only", "integrity_check": "ok"},
        "price_dataset_coverage": {"rows": len(price_rows), "distinct_items": len(items),
                                   "first_period": all_dates[0], "last_period": all_dates[-1],
                                   "filter_items": {i: [x for x in items if i.split(" ")[0].lower() in x.lower()] for i in ("Onion", "Brinjal")},
                                   "target_item_coverage": coverage},
        "source_page_item_identifiers_and_update_timestamps": {
            "onion_search_page": onion_page_meta,
            "brinjal_search_page": brinjal_page_meta,
            "october_2026_rows": internal_ids,
            "note": "Internal page-state dimension IDs and row timestamps are present on the public HTML page; the exported CSV exposes item labels, not these internal IDs."
        },
        "release_status": release_status,
        "ecostat_price_observations_and_calculations": price_compare,
        "frozen_cpi_observations_and_calculations": cpi_compare,
        "national_onion_wpi_cpi_comparison": national_comparison,
        "interpretation_limits": [
            "The CPI item Onion has no demonstrated one-to-one mapping to Ecostat Onion big or Onion small.",
            "Ecostat prices are state-level average-price observations; they are not the CPI item index or inflation rate.",
            "The monthly co-movement is descriptive and does not establish a causal effect or an upstream supply mechanism.",
            "October 2026 CPI release is provisional in the frozen snapshot; September 2026 is final.",
        ],
    }
    out = PHASE / "derived" / "kerala_prices_vs_cpi.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(output, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps({"output": str(out.relative_to(ROOT)),
                      "price_rows": len(price_rows), "item_count": len(items),
                      "period_span": [all_dates[0], all_dates[-1]],
                      "price_calculations": {k: {n: v[n] for n in ("sep_to_oct_2026_price_change_pct","september_2026_yoy_price_change_pct","october_2026_yoy_price_change_pct","october_minus_september_yoy_price_change_pp")} for k,v in price_compare.items()},
                      "cpi_calculations": {k: {n: v[n] for n in ("sep_to_oct_2026_index_change_pct","sep_to_oct_2026_reported_yoy_change_pp","sep_to_oct_2025_index_change_pct")} for k,v in cpi_compare.items()},
                      "national_onion_wpi_cpi": {k: national_comparison[k] for k in ("cpi_sep_to_oct_2026_index_change_pct","cpi_sep_to_oct_2026_reported_yoy_change_pp","cpi_sep_to_oct_2025_index_change_pct","wpi_sep_to_oct_2026_index_change_pct","wpi_september_2026_yoy_change_pct","wpi_october_2026_yoy_change_pct","wpi_october_minus_september_yoy_change_pp")}}, ensure_ascii=False))


if __name__ == "__main__":
    main()
