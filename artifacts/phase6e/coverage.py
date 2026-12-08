"""Report observed catalogue coverage and verify the two DES extensions."""
from collections import Counter
from contextlib import closing
from html import unescape
import json
import re

from src.axiom.data import catalogue
from src.axiom.datasets import DES, FrozenDatasets, phase_capture
from src.axiom.semantic_ontology import DES_ADDITIONS
from src.discovery.fixtures import connect


def main():
    enumerated = catalogue()
    with closing(connect()) as db:
        scopes = db.execute("""
            SELECT COUNT(*), SUM(levels), SUM(rates),
                   SUM(levels > 0), SUM(rates > 0)
            FROM (
                SELECT COUNT(index_centi) AS levels, COUNT(yoy_centi) AS rates
                FROM observation WHERE series = 'Current'
                GROUP BY geography_id, sector_id, category_code
            )
        """).fetchone()
        spans = {name: db.execute(f"""
            SELECT MIN(period), MAX(period) FROM observation
            WHERE series = 'Current' AND {column} IS NOT NULL
        """).fetchone() for name, column in (("index", "index_centi"), ("yoy", "yoy_centi"))}

    capture, source = phase_capture("verified_kerala_monthly_essential_dataset_page4", "html")
    raw = unescape(capture.decode("utf-8"))
    rows, csv_source = FrozenDatasets().kerala
    extension = {}
    for code in DES_ADDITIONS.values():
        label, subject = DES[code]
        matches = [json.loads(match[0]) for match in re.finditer(r'\{"id":\d+,[^{}]+?\}', raw)
                   if f'"dim_2_name":{json.dumps(label)}' in match[0]]
        if not any(str(row["dim_2"]) == code and row["data_detail_id"] == 86
                   and row["dim_1_name"] == "MONTHLY" and row["measure_1_unit"] == "Rs."
                   for row in matches):
            raise ValueError(f"DES frozen metadata could not establish {code}.")
        dates = sorted(period for identity, period in rows if identity == code)
        if not dates or dates[0] != "2024-05" or dates[-1] != "2026-11" or len(dates) != 31:
            raise ValueError(f"DES frozen CSV coverage changed for {code}.")
        extension[code] = {"subject": subject, "label": label, "unit": "INR/kg",
                           "months": len(dates), "first": dates[0], "last": dates[-1]}
    report = {
        "cpi": {
            "levels_by_catalogue_kind": Counter(level for _, _, level in enumerated["categories"]),
            "geographies": len(enumerated["geographies"]), "population_designations": ["Combined", "Rural", "Urban"],
            "observed_scopes": scopes[0], "index_observations": scopes[1], "yoy_observations": scopes[2],
            "observed_index_scopes": scopes[3], "observed_yoy_scopes": scopes[4], "measure_spans": spans,
        },
        "des_extensions": extension, "des_metadata_sha256": source.digest, "des_csv_sha256": csv_source.digest,
    }
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
