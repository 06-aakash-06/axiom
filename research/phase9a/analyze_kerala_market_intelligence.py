#!/usr/bin/env python3
"""Analyze official Kerala DES Market Intelligence dataset 85 without changing Axiom.

Reads the frozen source CSV, existing E50 CSV, and read-only CPI database.
Writes coverage and correlation-screen summaries only under derived/; never writes
source price values. Statistics are exploratory and non-causal.
"""
from __future__ import annotations
import csv, json, statistics, sys
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PHASE = ROOT / "research" / "phase9a"
sys.path.insert(0, str(PHASE))
import analyze_feasibility as base

MI = PHASE / "samples/kerala_des_market_intelligence_85.csv"
E50 = PHASE / "samples/kerala_des_monthly_essential_prices_2026-12-09.csv"
OUT = PHASE / "derived"
FOCUS = [
    "Coconut Oil (Nadan) (Quintal)",
    "Coconut Oil (Pandy) (Quintal)",
    "Coconut Oil (Kochi Ready) (Quintal)",
    "Coconut Oil (Clean) (Quintal)",
    "Coconut Without Husk (W O H) (Quintal)",
    "Coconut without Husk(W O H)2 (Quintal)",
    "Coconut Without Husk (W O H) (1000 Nos)",
    "Coconut With Husk (W H) (1000 Nos)",
]


def read_panel(path, date_col, value_col, group_cols, item_col, item):
    panel = defaultdict(dict)
    with path.open(encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            if r[item_col] != item:
                continue
            period = r[date_col][:7]
            try: value = float(r[value_col])
            except (ValueError, TypeError): continue
            key = tuple(r[c].strip() for c in group_cols)
            panel[key][period] = value
    return panel


def changes(values):
    out = {}
    for p, v in sorted(values.items()):
        y, m = map(int, p.split("-"))
        prev = f"{y-1:04d}-12" if m == 1 else f"{y:04d}-{m-1:02d}"
        if prev in values and values[prev] != 0:
            out[p] = 100 * (v / values[prev] - 1)
    return out


def calc(x, y, start=None, end=None, omit=()):
    dx, dy = changes(x), changes(y)
    periods = sorted(set(dx) & set(dy))
    periods = [p for p in periods if (start is None or p >= start) and (end is None or p <= end) and p not in omit]
    xs, ys = [dx[p] for p in periods], [dy[p] for p in periods]
    pear = base.corr(xs, ys)
    spear = base.corr(base.ranks(xs), base.ranks(ys)) if len(xs) >= 3 else None
    return {"n_monthly_changes": len(periods), "first_period": periods[0] if periods else None,
            "last_period": periods[-1] if periods else None,
            "pearson_r": round(pear, 4) if pear is not None else None,
            "spearman_rho": round(spear, 4) if spear is not None else None}


def shift_month(period, offset):
    y, m = map(int, period.split("-"))
    index = y * 12 + m - 1 + offset
    return f"{index // 12:04d}-{index % 12 + 1:02d}"


def calc_lag(x, y, lag, start=None, end=None):
    dx, dy = changes(x), changes(y)
    pairs = []
    for p, xv in sorted(dx.items()):
        q = shift_month(p, lag)
        if q not in dy or (start and (p < start or q < start)) or (end and (p > end or q > end)):
            continue
        pairs.append((xv, dy[q]))
    xs, ys = [p[0] for p in pairs], [p[1] for p in pairs]
    pear = base.corr(xs, ys)
    return {"lag_months_x_leads_y": lag, "n_monthly_changes": len(pairs),
            "pearson_r": round(pear, 4) if pear is not None else None}


def summarize(values):
    v = list(values)
    return {"n_series": len(v), "pearson_positive": sum(x > 0 for x in v),
            "pearson_negative": sum(x < 0 for x in v),
            "pearson_median": round(statistics.median(v), 4) if v else None,
            "pearson_min": round(min(v), 4) if v else None,
            "pearson_max": round(max(v), 4) if v else None}


def main():
    with MI.open(encoding="utf-8-sig", newline="") as f: mi = list(csv.DictReader(f))
    all_months = sorted({r["Period Begin Date"][:7] for r in mi})
    coverage = []
    panels = {}
    for item in FOCUS:
        rows = [r for r in mi if r["Item"] == item]
        by_center = defaultdict(list)
        for r in rows: by_center[(r["District"].strip(), r["Centre"].strip())].append(r)
        month_sets = [set(r["Period Begin Date"][:7] for r in rr) for rr in by_center.values()]
        counts = Counter(map(len, month_sets))
        coverage.append({
            "item_as_published": item, "rows": len(rows), "districts": len({k[0] for k in by_center}),
            "centres": len(by_center), "first_month": min((r["Period Begin Date"][:7] for r in rows), default=""),
            "last_month": max((r["Period Begin Date"][:7] for r in rows), default=""),
            "centre_month_count_distribution": ";".join(f"{k}:{counts[k]} centres" for k in sorted(counts)),
            "all_centres_complete_47_months": bool(month_sets) and all(len(s) == 47 for s in month_sets),
            "unit_field_values": ";".join(sorted({r["Avg Price Unit"] for r in rows})),
            "published_denominator_in_item_label": item.rsplit("(",1)[-1].rstrip(")") if "(" in item else "not explicit",
            "qualification": "dataset reports monthly average prices; manual describes MI/wholesale collection generally, but CSV omits market price class P/S/T and quantities"
        })
        panels[item] = read_panel(MI, "Period Begin Date", "Avg Price", ["District", "Centre"], "Item", item)
    with (OUT / "kerala_market_intelligence_coverage.csv").open("w",newline="",encoding="utf-8") as f:
        w=csv.DictWriter(f,fieldnames=list(coverage[0])); w.writeheader(); w.writerows(coverage)

    e50 = {}
    with E50.open(encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            if r["Item"] == "Coconut oil(Loose) (Kg)" and r["Current Interval Average Price"]:
                e50[r["Month Begin Date"][:7]] = float(r["Current Interval Average Price"])
    cpi_data, _ = base.read_cpi()
    cpi = cpi_data[("cpi", "Kerala", "Coconut oil")]
    nadan = panels["Coconut Oil (Nadan) (Quintal)"]
    raw = panels["Coconut Without Husk (W O H) (Quintal)"]
    common = sorted(set(nadan) & set(raw))

    market_vs_e50, market_vs_cpi = [], []
    for center, series in sorted(nadan.items()):
        re = calc(series,e50)
        rc = calc(series,cpi)
        market_vs_e50.append({"district":center[0],"centre":center[1],**calc(series,e50,"2025-02","2026-10")})
        market_vs_cpi.append({"district":center[0],"centre":center[1],**calc(series,cpi,"2025-02","2026-10")})
    same_market_raw_oil=[]
    for center in common:
        same_market_raw_oil.append({"district":center[0],"centre":center[1],**calc(raw[center],nadan[center])})

    screens = {
        "source": {"dataset":85,"page_url":"https://ecostat.kerala.gov.in/dataset/85","csv_url":"https://ecostat.kerala.gov.in/dataset-download/85","page_version":"207fd484b7c2ceeff7800b8c8a11b3b6","captured_on":"2026-12-09","csv_bytes":MI.stat().st_size,"csv_sha256":sha256(MI.read_bytes()).hexdigest(),"rows":len(mi),"first_month":min(all_months),"last_month":max(all_months),"districts":len({r['District'] for r in mi}),"centres":len({r['Centre'] for r in mi}),"item_labels":len({r['Item'] for r in mi}),"interval_values":sorted({r['Interval'] for r in mi}),"unit_values":sorted({r['Avg Price Unit'] for r in mi})},
        "unit_and_market_stage": "CSV Avg Price Unit is Rs.; denominators appear in item labels, in Quintal or 1000 Nos for focus products. Official 2025 Price Manual discusses wholesale price/modal-price methods and P/S/T market classes, but dataset85 export omits the class and all quantity/arrival/dispatch fields. Treat price as monthly average at named market-information centre; do not assign producer/wholesaler/retailer stage or build margins.",
        "nadan_oil_market_vs_state_loose_oil_retail": {
            "caveat": "19 market series compared separately with one state E50 series; the 19 correlations are not independent samples. Nadan label vs generic loose retail item; quintal-to-kg conversion of levels is possible (100 kg/quintal) but no unit conversion is needed for percent changes. No market weights.",
            "full_feb2025_oct2026_changes": summarize([calc(s,e50,"2025-02","2026-10")["pearson_r"] for s in nadan.values() if calc(s,e50,"2025-02","2026-10")["pearson_r"] is not None]),
            "early_feb_oct2025_changes": summarize([calc(s,e50,"2025-02","2025-10")['pearson_r'] for s in nadan.values() if calc(s,e50,"2025-02","2025-10")['pearson_r'] is not None]),
            "late_jan_sep2026_changes": summarize([calc(s,e50,"2026-01","2026-09")['pearson_r'] for s in nadan.values() if calc(s,e50,"2026-01","2026-09")['pearson_r'] is not None]),
            "full_excluding_provisional_october": summarize([calc(s,e50,"2025-02","2026-10",omit=("2026-10",))["pearson_r"] for s in nadan.values() if calc(s,e50,"2025-02","2026-10",omit=("2026-10",))["pearson_r"] is not None]),
            "per_centre": market_vs_e50,
            "market_leads_state_retail_lag_screens": [summarize([calc_lag(s,e50,lag,"2025-02","2026-10")["pearson_r"] for s in nadan.values() if calc_lag(s,e50,lag,"2025-02","2026-10")["pearson_r"] is not None]) | {"lag_months_market_leads_retail":lag,"months_per_pair":calc_lag(next(iter(nadan.values())),e50,lag,"2025-02","2026-10")["n_monthly_changes"]} for lag in (0,1,2)],
        },
        "nadan_oil_market_vs_kerala_cpi_coconut_oil": {
            "caveat": "Same 19 market series are compared separately with a state Combined-sector CPI index, not CPI quote-level prices; correlations are not independent across markets. Nadan is not an exact CPI variety/quote match.",
            "full_feb2025_oct2026_changes": summarize([calc(s,cpi,"2025-02","2026-10")["pearson_r"] for s in nadan.values() if calc(s,cpi,"2025-02","2026-10")["pearson_r"] is not None]),
            "early_feb_oct2025_changes": summarize([calc(s,cpi,"2025-02","2025-10")['pearson_r'] for s in nadan.values() if calc(s,cpi,"2025-02","2025-10")['pearson_r'] is not None]),
            "late_jan_sep2026_changes": summarize([calc(s,cpi,"2026-01","2026-09")['pearson_r'] for s in nadan.values() if calc(s,cpi,"2026-01","2026-09")['pearson_r'] is not None]),
            "full_excluding_provisional_october": summarize([calc(s,cpi,"2025-02","2026-10",omit=("2026-10",))["pearson_r"] for s in nadan.values() if calc(s,cpi,"2025-02","2026-10",omit=("2026-10",))["pearson_r"] is not None]),
            "per_centre": market_vs_cpi,
        },
        "same_centre_raw_coconut_vs_nadan_oil": {
            "caveat": "Seven exact district/centre intersections; raw coconut without husk and Nadan oil are distinct products/stages with no extraction rates, quantities, farm-gate series or P/S/T class. Descriptive concurrent price-change association only, not a processing margin or causal relation.",
            "full_feb2023_nov2026_changes": summarize([r['pearson_r'] for r in same_market_raw_oil if r['pearson_r'] is not None]),
            "early_feb2023_dec2024_changes": summarize([calc(raw[(r['district'],r['centre'])],nadan[(r['district'],r['centre'])],"2023-02","2024-12")['pearson_r'] for r in same_market_raw_oil if calc(raw[(r['district'],r['centre'])],nadan[(r['district'],r['centre'])],"2023-02","2024-12")['pearson_r'] is not None]) | {"monthly_changes_per_pair":23},
            "recent_jan2025_nov2026_changes": summarize([calc(raw[(r['district'],r['centre'])],nadan[(r['district'],r['centre'])],"2025-01","2026-11")['pearson_r'] for r in same_market_raw_oil if calc(raw[(r['district'],r['centre'])],nadan[(r['district'],r['centre'])],"2025-01","2026-11")['pearson_r'] is not None]) | {"monthly_changes_per_pair":23},
            "common_district_centres": [" / ".join(x) for x in common],
            "per_centre": same_market_raw_oil,
            "raw_coconut_leads_nadan_oil_lag_screens": [summarize([calc_lag(raw[(r['district'],r['centre'])],nadan[(r['district'],r['centre'])],lag,"2023-02","2026-11")["pearson_r"] for r in same_market_raw_oil if calc_lag(raw[(r['district'],r['centre'])],nadan[(r['district'],r['centre'])],lag,"2023-02","2026-11")["pearson_r"] is not None]) | {"lag_months_raw_leads_oil":lag,"months_per_pair":calc_lag(raw[(same_market_raw_oil[0]['district'],same_market_raw_oil[0]['centre'])],nadan[(same_market_raw_oil[0]['district'],same_market_raw_oil[0]['centre'])],lag,"2023-02","2026-11")["n_monthly_changes"]} for lag in (0,1,2)],
        },
        "kerala_state_loose_retail_vs_cpi": {
            "caveat": "State monthly retail price vs state Combined-sector CPI item index; collection samples/weights differ and loose retail denominator is kg while CPI item is not quote-level identical.",
            "full_feb2025_oct2026_changes": calc(e50,cpi,"2025-02","2026-10"),
            "early_feb_oct2025_changes": calc(e50,cpi,"2025-02","2025-10"),
            "late_jan_sep2026_changes": calc(e50,cpi,"2026-01","2026-09"),
            "full_excluding_provisional_october": calc(e50,cpi,"2025-02","2026-10",omit=("2026-10",)),
        },
        "limitations": ["No p-values or significance claims", "Short monthly-change windows (up to 21 months) and repeated market-vs-one-state series", "Seasonality, trend/non-stationarity, common shocks, multiple tests, and source-sample overlap are unresolved", "October 2026 CPI provisional; excluding it is reported", "No causality, supply elasticity, market price margin, transport-cost, or production-trigger claim", "Market weights, quantities, arrivals, retail sampling frame, item equivalence and P/S/T codes unavailable"],
    }
    (OUT / "kerala_market_intelligence_screen.json").write_text(json.dumps(screens,indent=2,ensure_ascii=False)+"\n")
    print(json.dumps({k:v for k,v in screens.items() if k not in ("unit_and_market_stage", "limitations")},indent=2))

if __name__ == "__main__": main()
