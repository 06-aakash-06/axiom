"""Profile the complete frozen CPI dataset and export deterministic diagnostics."""

from decimal import Decimal, ROUND_HALF_UP
from datetime import datetime
import csv
import json
import sqlite3

from scripts.bridge import read_legacy
from src.sources import PROCESSED, RAW, save_json


def explore():
    db = sqlite3.connect(f"file:{PROCESSED / 'cpi.sqlite'}?mode=ro", uri=True)
    db.row_factory = sqlite3.Row

    def rows(sql, params=()):
        return [dict(row) for row in db.execute(sql, params)]

    def scalar(sql):
        return db.execute(sql).fetchone()[0]

    report = {
        "table_rows": {name: scalar(f"SELECT COUNT(*) FROM {name}") for name in
                       ("observation", "source_page", "geography", "sector", "category",
                        "filter_category", "published_item_weight", "release_observation", "issue")},
        "coverage": rows("""
            SELECT series, level, MIN(period) AS first, MAX(period) AS last,
                   COUNT(DISTINCT period) AS months, COUNT(*) AS observations,
                   COUNT(DISTINCT geography_id) AS geographies, COUNT(DISTINCT sector_id) AS sectors,
                   COUNT(DISTINCT code) AS categories, COUNT(index_centi) AS indices,
                   COUNT(yoy_centi) AS yoy_rates, COUNT(weight_text) AS weights
            FROM cpi GROUP BY series, level ORDER BY series, level
        """),
        "months": rows("""
            SELECT series, period, COUNT(*) AS records, COUNT(index_centi) AS indices,
                   COUNT(yoy_centi) AS rates, COUNT(DISTINCT geography_id) AS geographies
            FROM observation GROUP BY series, period ORDER BY series, period
        """),
        "field_types": rows("PRAGMA table_info(observation)"),
        "release_status": rows("SELECT series, release_status, COUNT(*) AS rows FROM cpi GROUP BY 1,2"),
        "duplicate_keys": rows("""
            SELECT COUNT(*) AS groups, COALESCE(SUM(n-1),0) AS extra_rows
            FROM (SELECT COUNT(*) n FROM observation
                  GROUP BY series, period, geography_id, sector_id, category_code HAVING n>1)
        """)[0],
        "duplicate_examples": rows("""
            SELECT series, period, geography_id, sector_id, category_code, COUNT(*) AS n,
                   MIN(observation_id) AS first_id, MAX(observation_id) AS last_id
            FROM observation GROUP BY 1,2,3,4,5 HAVING n>1 LIMIT 25
        """),
        "issues": rows("SELECT field, reason, COUNT(*) AS rows FROM issue GROUP BY 1, 2"),
        "missing_parents": rows("""
            SELECT c.code, c.label, c.parent_code FROM category c LEFT JOIN category p ON p.code=c.parent_code
            WHERE c.parent_code IS NOT NULL AND p.code IS NULL
        """),
        "lookup_name_collisions": rows("""
            SELECT level, LOWER(TRIM(label)) AS lookup, COUNT(*) AS codes, GROUP_CONCAT(code) AS candidates
            FROM category GROUP BY 1,2 HAVING codes>1 ORDER BY 1,2
        """),
        "geography_name_variants": rows("""
            SELECT geography_id, GROUP_CONCAT(DISTINCT source_geography) AS labels,
                   COUNT(DISTINCT source_geography) AS distinct_labels
            FROM observation GROUP BY geography_id HAVING distinct_labels>1 OR geography_id IS NULL
        """),
        "absent_geography_sector": rows("""
            SELECT g.source_label AS geography, s.source_label AS sector
            FROM geography g CROSS JOIN sector s
            WHERE NOT EXISTS (SELECT 1 FROM observation o WHERE series='Current'
                    AND o.geography_id=g.geo_id AND o.sector_id=s.sector_id AND category_code='GENERAL')
        """),
        "series_key_coverage": rows("""
            WITH spans AS (
                SELECT geography_id, sector_id, category_code, COUNT(DISTINCT period) AS months
                FROM observation WHERE series='Current' GROUP BY 1,2,3
            )
            SELECT months, COUNT(*) AS keys FROM spans GROUP BY months ORDER BY months
        """),
        "weight_variation": rows("""
            SELECT COUNT(*) AS series_keys, SUM(n>1) AS differing_text,
                   SUM(maximum-minimum>1e-10) AS differing_beyond_float_noise
            FROM (SELECT COUNT(DISTINCT weight_text) AS n,
                         MAX(CAST(weight_text AS REAL)) AS maximum, MIN(CAST(weight_text AS REAL)) AS minimum
                  FROM observation WHERE series='Current' GROUP BY geography_id, sector_id, category_code)
        """)[0],
        "imputation": rows("""
            SELECT series, level, imputation, COUNT(*) AS rows FROM cpi GROUP BY 1, 2, 3 ORDER BY 1,2,3
        """),
        "extrema": rows("""
            SELECT series, level, MIN(index_value) AS min_index, MAX(index_value) AS max_index,
                   MIN(yoy_percent) AS min_yoy, MAX(yoy_percent) AS max_yoy,
                   SUM(index_centi <= 0) AS nonpositive_index, SUM(yoy_centi <= -10000) AS at_or_below_minus_100
            FROM cpi GROUP BY series, level
        """),
        "yoy_rounding_check": rows("""
            WITH compare AS (
                SELECT a.series, c.level, a.index_centi AS current, b.index_centi AS prior, a.yoy_centi AS published
                FROM observation a JOIN observation b
                  ON a.series=b.series AND a.geography_id=b.geography_id AND a.sector_id=b.sector_id
                  AND a.category_code=b.category_code AND b.period=printf('%04d%s',
                        CAST(substr(a.period, 1, 4) AS INTEGER)-1, substr(a.period, 5))
                JOIN category c ON c.code=a.category_code
                WHERE a.yoy_centi IS NOT NULL AND a.index_centi>0 AND b.index_centi>0
            ) SELECT series, level, COUNT(*) AS comparable,
                SUM((2*current+1)*20000 < (19999+2*published)*(2*prior-1)
                 OR (2*current-1)*20000 > (20001+2*published)*(2*prior+1)) AS outside_rounding
              FROM compare GROUP BY 1,2
        """),
        "revisions": rows("""
            SELECT a.period,a.geography,a.sector,a.category,a.published_on AS provisional_release,
                   b.published_on AS final_release,a.index_text AS provisional_index,b.index_text AS final_index,
                   a.yoy_text AS provisional_yoy,b.yoy_text AS final_yoy
            FROM release_observation a JOIN release_observation b USING(period,geography,sector,category)
            WHERE a.status='provisional' AND b.status='final'
              AND b.published_on=(SELECT MIN(c.published_on) FROM release_observation c
                  WHERE c.status='final' AND c.period=b.period AND c.category=b.category
                    AND c.geography=b.geography AND c.sector=b.sector)
            ORDER BY 1,2,3,4
        """),
        "cpi_linking_overlap": rows("""
            SELECT period, sector, index_value, yoy_percent FROM cpi
            WHERE series='Back' AND period BETWEEN '2024-01' AND '2024-12' ORDER BY period, sector
        """),
    }
    legacy_rows = read_legacy()
    linked_rows = {(r["period"], r["sector"]): r for r in rows(
        "SELECT period,sector,index_centi,yoy_centi FROM cpi WHERE series='Back'"
    )}
    factors = {"Rural": Decimal("0.5222"), "Urban": Decimal("0.5320"), "Combined": Decimal("0.5267")}
    bridge = {"legacy_rows": len(legacy_rows), "linked_rows": len(linked_rows),
              "indices_reproduced_to_one_decimal": 0, "unchanged_non_null_rates": 0,
              "both_rates_null": 0, "rate_differences": []}
    for old in legacy_rows:
        month = datetime.strptime(old["month"], "%B").month
        period = f"{old['year']}-{month:02}"
        matched = linked_rows[period, old["sector"]]
        linked = Decimal(matched["index_centi"]) / 100
        converted = (Decimal(old["index"]) * factors[old["sector"]]).quantize(
            Decimal("0.1"), rounding=ROUND_HALF_UP)
        bridge["indices_reproduced_to_one_decimal"] += linked == converted
        previous_rate = None if old["inflation"] is None else Decimal(old["inflation"])
        current_rate = None if matched["yoy_centi"] is None else Decimal(matched["yoy_centi"]) / 100
        if previous_rate != current_rate:
            bridge["rate_differences"].append({
                "period": period, "sector": old["sector"], "legacy_status": old["status"],
                "old_rate": None if previous_rate is None else str(previous_rate),
                "back_rate": None if current_rate is None else str(current_rate),
            })
        elif previous_rate is not None:
            bridge["unchanged_non_null_rates"] += 1
        else:
            bridge["both_rates_null"] += 1
    report["legacy_bridge_test"] = bridge
    report["release_snapshot_reconciliation"] = rows("""
        SELECT a.category, COUNT(*) AS compared,
               SUM(CAST(a.index_text AS REAL)<>c.index_value OR CAST(a.yoy_text AS REAL)<>c.yoy_percent)
                   AS disagreements
        FROM release_observation a JOIN cpi c ON a.period=c.period AND a.geography=c.geography
           AND a.sector=c.sector AND (a.category=c.category OR (a.category='CFPI' AND c.code='01.1'))
        WHERE c.series='Current' AND (a.status='final' OR a.period='2026-10')
        GROUP BY a.category
    """)
    report["series_key_domain"] = rows("""
        WITH grid AS (
          SELECT COUNT(*) AS scopes FROM observation
          WHERE series='Current' AND period='2026-10' AND category_code='GENERAL'
        )
        SELECT level,COUNT(DISTINCT code) AS category_count,grid.scopes AS eligible_geo_sector,
               COUNT(*) AS observed, grid.scopes*COUNT(DISTINCT code)-COUNT(*) AS absent_from_grid
        FROM cpi CROSS JOIN grid WHERE period='2026-10' AND series='Current' GROUP BY level
    """)
    report["extreme_current_items"] = rows("""
        SELECT period,geography,sector,category,code,index_value,yoy_percent,imputation,raw_path,source_row
        FROM cpi WHERE series='Current' AND level='item' AND yoy_centi IS NOT NULL
        ORDER BY abs(yoy_centi) DESC LIMIT 8
    """)
    ordinary = json.loads((RAW / "probes/current_ordinary.json").read_text())
    ordinary_total = ordinary["meta_data"]["totalRecords"]
    current_total = sum(x["observations"] for x in report["coverage"] if x["series"] == "Current")
    report["pagination"] = {
        "ordinary_current_total": ordinary_total, "bulk_current_total": current_total,
        "reconciled": ordinary_total == current_total,
        "pages": report["table_rows"]["source_page"],
    }
    report["outlier_examples"] = rows("""
        SELECT period, geography, sector, code, category, index_value, yoy_percent, imputation,
               raw_path, source_row
        FROM cpi WHERE period='2026-10' AND level='item' AND yoy_centi IS NOT NULL
        ORDER BY abs(yoy_centi) DESC LIMIT 15
    """)

    weights = rows("""
        SELECT COUNT(*) AS workbook_rows,
               SUM(o.weight_text IS NOT NULL) AS matched_october_rows,
               SUM(ABS(CAST(w.all_india_share AS REAL)-CAST(o.weight_text AS REAL))>1e-8) AS different
        FROM published_item_weight w LEFT JOIN geography g ON
            LOWER(TRIM(w.geography_label))=LOWER(TRIM(g.source_label))
        LEFT JOIN observation o ON o.series='Current' AND o.period='2026-10' AND o.geography_id=g.geo_id
            AND o.sector_id=CAST(w.workbook_sector_code AS INTEGER) AND o.category_code=w.item_code
    """)[0]
    weights["explicit_workbook_edges_conflicting_with_code_prefix"] = scalar("""
        SELECT COUNT(DISTINCT c.code) FROM category c JOIN published_item_weight w ON c.code=w.item_code
        WHERE c.parent_code<>w.subclass_code
    """)
    report["workbook_weight_check"] = weights

    contributions = []
    for month in range(1, 11):
        period, lag = f"2026-{month:02}", f"2025-{month:02}"
        obs = rows("""
            SELECT n.code,n.category,n.weight_text,n.index_centi,p.index_centi AS prior
            FROM cpi n JOIN cpi p ON n.series=p.series AND n.geography_id=p.geography_id
              AND n.sector_id=p.sector_id AND n.code=p.code
            WHERE n.series='Current' AND n.geography_id=1 AND n.sector_id=3 AND n.level='division'
              AND n.period=? AND p.period=? ORDER BY n.code
        """, (period, lag))
        head = db.execute("""
            SELECT index_value, yoy_percent FROM cpi WHERE series='Current' AND geography_id=1
              AND sector_id=3 AND code='GENERAL' AND period=?
        """, (period,)).fetchone()
        if len(obs) != 12 or any(x[k] is None for x in obs for k in ('weight_text','index_centi','prior')):
            raise ValueError(f"Incomplete disjoint partition: {period}")
        denominator = sum(Decimal(x["weight_text"]) * x["prior"] for x in obs)
        total_weight = sum(Decimal(x["weight_text"]) for x in obs)
        if abs(total_weight - 100) > Decimal("0.000001") or denominator <= 0:
            raise ValueError(f"Invalid weights for {period}")
        estimates = []
        for row in obs:
            weight = Decimal(row["weight_text"])
            points = 100 * weight * (row["index_centi"] - row["prior"]) / denominator
            estimates.append(points)
            contributions.append({"period": period, "lag": lag, "code": row["code"],
                                  "category": row["category"], "weight_all_india_share": str(weight),
                                  "contribution_pp_approx": str(points.quantize(Decimal(".000001")))})
        weighted_index = sum(Decimal(x["weight_text"]) * x["index_centi"] for x in obs) / total_weight / 100
        report.setdefault("headline_decomposition", []).append({
            "period": period, "computed_index": str(weighted_index.quantize(Decimal(".000001"))),
            "published_index": head[0], "sum_contributions_pp": str(sum(estimates).quantize(Decimal(".000001"))),
            "published_yoy": head[1],
        })
    with (PROCESSED / "division_contributions.csv").open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=contributions[0])
        writer.writeheader()
        writer.writerows(contributions)

    report["october_parent_reconciliation"] = rows("""
        WITH children AS (
            SELECT o.geography_id AS g, o.sector_id AS s, c.parent_code AS parent,
                   SUM(CAST(o.weight_text AS REAL)) AS w,
                   SUM(CAST(o.weight_text AS REAL)*o.index_centi) AS numerator
            FROM observation o JOIN category c ON c.code=o.category_code
            WHERE o.series='Current' AND o.period='2026-10' AND c.parent_code IS NOT NULL
            GROUP BY 1,2,3
        )
        SELECT c.level, COUNT(*) AS parent_rows,
               SUM(ABS(x.w-CAST(o.weight_text AS REAL))>1e-9) AS weight_mismatches,
               SUM(ABS(x.numerator/x.w-o.index_centi)>1.000001) AS outside_rounding,
               ROUND(MAX(ABS(x.numerator/x.w-o.index_centi))/100,6) AS max_index_gap
        FROM children x JOIN observation o ON o.series='Current' AND o.period='2026-10'
              AND o.geography_id=x.g AND o.sector_id=x.s AND o.category_code=x.parent
        JOIN category c ON c.code=o.category_code WHERE x.w>0 GROUP BY c.level
    """)
    report["october_national_reconciliation"] = {
        "states": rows("""
            SELECT sector, COUNT(*) AS geographic_components, SUM(CAST(weight_text AS REAL)) AS total_weight,
                   SUM(CAST(weight_text AS REAL)*index_value)/SUM(CAST(weight_text AS REAL)) AS weighted_index
            FROM cpi WHERE series='Current' AND period='2026-10' AND geography_id<>1 AND code='GENERAL'
            GROUP BY sector ORDER BY sector
        """),
        "national_sectors": rows("""
            SELECT COUNT(*) AS components, SUM(CAST(weight_text AS REAL)) AS total_weight,
                   SUM(CAST(weight_text AS REAL)*index_value)/SUM(CAST(weight_text AS REAL)) AS weighted_index
            FROM cpi WHERE series='Current' AND period='2026-10' AND geography_id=1
              AND sector IN ('Rural','Urban') AND code='GENERAL'
         """)[0],
    }
    save_json(PROCESSED / "quality.json", report)
    print(json.dumps({key: report[key] for key in (
        "table_rows", "pagination", "duplicate_keys", "issues", "yoy_rounding_check",
        "workbook_weight_check", "october_national_reconciliation")}, indent=2))
    if not report["pagination"]["reconciled"] or report["duplicate_keys"]["groups"]:
        raise SystemExit("Completeness or key uniqueness failed. See quality.json.")


if __name__ == "__main__":
    explore()
