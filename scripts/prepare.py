"""Build the local CPI research dataset from the byte-verified cached pages."""

import gzip
import hashlib
import json
import sqlite3
from decimal import Decimal, InvalidOperation

from openpyxl import load_workbook

from src.releases import RELEASES, vintages
from src.sources import PROCESSED, RAW, level

SCHEMA = """
CREATE TABLE source_page (
    page_id INTEGER PRIMARY KEY, raw_path TEXT UNIQUE NOT NULL,
    request_url TEXT NOT NULL, retrieved_at TEXT NOT NULL, sha256 TEXT NOT NULL,
    total_records INTEGER NOT NULL, page_number INTEGER NOT NULL, row_count INTEGER NOT NULL
);
CREATE TABLE geography (geo_id INTEGER PRIMARY KEY, source_label TEXT UNIQUE);
CREATE TABLE sector (sector_id INTEGER PRIMARY KEY, source_label TEXT UNIQUE);
CREATE TABLE category (
    code TEXT PRIMARY KEY, level TEXT NOT NULL, label TEXT NOT NULL,
    parent_code TEXT, division TEXT, "group" TEXT, "class" TEXT, sub_class TEXT, item TEXT
);
CREATE TABLE filter_category (
    level TEXT, filter_id INTEGER, source_label TEXT, parent_level TEXT, parent_filter_id INTEGER,
    PRIMARY KEY (level, filter_id)
);
CREATE TABLE observation (
    observation_id INTEGER PRIMARY KEY,
    page_id INTEGER NOT NULL REFERENCES source_page, source_row INTEGER NOT NULL,
    base_year INTEGER NOT NULL, series TEXT NOT NULL, period TEXT NOT NULL,
    geography_id INTEGER REFERENCES geography, sector_id INTEGER REFERENCES sector,
    category_code TEXT REFERENCES category, index_centi INTEGER, yoy_centi INTEGER,
    weight_text TEXT, imputation TEXT,
    source_geography TEXT NOT NULL, source_sector TEXT NOT NULL,
    UNIQUE (page_id, source_row)
);
CREATE TABLE issue (
    page_id INTEGER NOT NULL, source_row INTEGER NOT NULL, field TEXT NOT NULL,
    source_value TEXT, reason TEXT NOT NULL
);
CREATE TABLE published_item_weight (
    worksheet_row INTEGER PRIMARY KEY, workbook_state_code TEXT, geography_label TEXT,
    workbook_sector_code TEXT, item_label TEXT, item_code TEXT, subclass_code TEXT,
    subclass_label TEXT, class_code TEXT, class_label TEXT, group_code TEXT, group_label TEXT,
    division_code TEXT, division_label TEXT, all_india_share TEXT, within_state_share TEXT
);
CREATE TABLE release_observation (
    published_on TEXT, period TEXT, status TEXT, geography TEXT, sector TEXT, category TEXT,
    index_text TEXT, yoy_text TEXT, document TEXT, pdf_page INTEGER, section TEXT,
    PRIMARY KEY(published_on, period, geography, sector, category)
);
CREATE TABLE release_status_evidence (
    series TEXT, period TEXT, status TEXT, evidence_scope TEXT, document TEXT, pdf_page INTEGER,
    PRIMARY KEY(series, period)
);
CREATE VIEW cpi AS
SELECT o.observation_id, o.base_year, o.series, o.period,
       o.geography_id, o.source_geography AS geography,
       o.sector_id, o.source_sector AS sector, c.code, c.level, c.label AS category,
       o.index_centi, o.yoy_centi, o.index_centi / 100.0 AS index_value,
       o.yoy_centi / 100.0 AS yoy_percent, o.weight_text, o.imputation,
       COALESCE(s.status, 'unknown') AS release_status, s.evidence_scope,
       s.document AS status_document, p.raw_path, o.source_row
FROM observation o JOIN category c ON o.category_code=c.code
JOIN source_page p USING (page_id)
LEFT JOIN release_status_evidence s ON o.series=s.series AND o.period=s.period;
"""


def centi(value):
    if value is None or value == "":
        return None
    number = Decimal(str(value)) * 100
    if not number.is_finite() or number != number.to_integral_value():
        raise ValueError(f"Unexpected published precision: {value!r}")
    return int(number)


def normalized_label(value):
    return " ".join(value.casefold().split())


def process():
    scope = json.loads((RAW / "coverage.json").read_text())
    if scope["errors"]:
        raise ValueError(scope["errors"])
    metadata = json.loads((RAW / "metadata/current_filters.json").read_text())["data"][0]
    geography = {normalized_label(row["state_name"]): row["state_code"] for row in metadata["state"]}
    sectors = {normalized_label(row["sector_name"]): row["sector_code"] for row in metadata["sector"]}
    months = {row["month_code"]: row["month_name"] for row in metadata["month"]}
    category_levels = ("division", "group", "class", "sub_class", "item")
    PROCESSED.mkdir(exist_ok=True)
    target = PROCESSED / "cpi.sqlite"
    temporary = PROCESSED / "cpi.build.sqlite"
    temporary.unlink(missing_ok=True)
    categories = {}
    db = sqlite3.connect(temporary)
    db.executescript(SCHEMA)
    db.executemany("INSERT INTO geography VALUES (?, ?)",
                   ((row["state_code"], row["state_name"]) for row in metadata["state"]))
    db.executemany("INSERT INTO sector VALUES (?, ?)",
                   ((row["sector_code"], row["sector_name"]) for row in metadata["sector"]))
    for i, name in enumerate(category_levels):
        parent = category_levels[i - 1] if i else None
        db.executemany("INSERT INTO filter_category VALUES (?,?,?,?,?)", (
            (name, row[name + "_code"], row[name + "_name"], parent,
             row.get(parent + "_code") if parent else None)
            for row in metadata["Class" if name == "class" else name]
        ))
    with (RAW / "publications/weights.xlsx").open("rb") as workbook_file:
        workbook = load_workbook(workbook_file, read_only=True, data_only=True)
        sheet = workbook["5.3d"]
        weight_rows = ((number, *row[:13], *(None if v is None else str(v) for v in row[13:]))
                       for number, row in enumerate(sheet.iter_rows(min_row=5, values_only=True), 5)
                       if row[0] is not None)
        db.executemany("INSERT INTO published_item_weight VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                       weight_rows)
        workbook.close()
    release_rows = list(vintages())
    db.executemany("INSERT INTO release_observation VALUES (?,?,?,?,?,?,?,?,?,?,?)", release_rows)
    national = [row for row in release_rows if row[3:6] == ("All India", "Combined", "CPI (General)")]
    for period in RELEASES:
        best = max((row for row in national if row[1] == period), key=lambda row: row[0])
        db.execute("INSERT INTO release_status_evidence VALUES (?,?,?,?,?,?)", (
            "Current", period, best[2], "Monthly release; status explicit for national headline/CFPI",
            best[8], best[9],
        ))


    for folder, target_count in scope["counts"].items():
        rows_loaded = 0
        for p in sorted((RAW / folder).glob("*.json.gz")):
            sidecar = json.loads(p.with_name(p.name + ".http.json").read_text())
            body = gzip.decompress(p.read_bytes())
            if hashlib.sha256(body).hexdigest() != sidecar["sha256"]:
                raise ValueError(f"Raw hash mismatch: {p}")
            result = json.loads(body)
            rows = result["data"]
            page_stats = result["meta_data"]
            page_id = db.execute(
                "INSERT INTO source_page VALUES (NULL,?,?,?,?,?,?,?)",
                (str(p.relative_to(RAW)), sidecar["request_url"], sidecar["retrieved_at_utc"],
                 sidecar["sha256"], page_stats["totalRecords"], page_stats["page"], len(rows)),
            ).lastrowid
            batch = []
            issues = []
            for i, row in enumerate(rows, 1):
                def issue(field, reason):
                    issues.append((page_id, i, field, row.get(field), reason))

                geo = geography.get(normalized_label(row["state"]))
                sector = sectors.get(normalized_label(row["sector"]))
                if geo is None:
                    issue("state", "No match in CPI 2024 geography metadata")
                if sector is None:
                    issue("sector", "No match in sector metadata")
                kind = level(row)
                code = row["code"] or "GENERAL"
                parent = None if kind == "general" else ("GENERAL" if kind == "division" else code.rsplit(".", 2 if kind == "item" else 1)[0])
                label = row["division" if kind == "general" else kind]
                definition = (code, kind, label, parent, *(row[k] for k in category_levels))
                if code not in categories:
                    categories[code] = definition
                    db.execute("INSERT INTO category VALUES (?,?,?,?,?,?,?,?,?)", definition)
                elif categories[code] != definition:
                    issue("code", "Category code has differing source label or hierarchy; inspect raw row")
                month = int(row["month_code"])
                if months.get(month) != row["month"]:
                    issue("month", "Month label disagrees with metadata")
                measures = []
                for key in ("index", "inflation"):
                    try:
                        measures.append(centi(row[key]))
                    except (ValueError, InvalidOperation):
                        issue(key, "Non-numeric or unsupported published precision")
                        measures.append(None)
                weight = row["weight"]
                if weight is not None:
                    try:
                        if not Decimal(weight).is_finite():
                            raise ValueError(weight)
                    except (ValueError, InvalidOperation):
                        issue("weight", "Non-numeric weight preserved as text")
                batch.append(
                    (page_id, i, int(row["base_year"]), row["series"], f"{row['year']}-{month:02}",
                     geo, sector, code, *measures, weight, row["imputation"], row["state"], row["sector"])
                )
            db.executemany("INSERT INTO observation VALUES (NULL,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", batch)
            db.executemany("INSERT INTO issue VALUES (?,?,?,?,?)", issues)
            rows_loaded += len(rows)
        if rows_loaded != target_count:
            raise ValueError((folder, rows_loaded, target_count))
    db.executescript("""
    CREATE INDEX observation_series_key ON observation
        (series, period, geography_id, sector_id, category_code);
    CREATE INDEX observation_timeseries ON observation
        (series, geography_id, sector_id, category_code, period);
    """)
    db.commit()
    result = db.execute("PRAGMA integrity_check").fetchone()[0]
    db.close()
    if result != "ok":
        raise ValueError(result)
    temporary.replace(target)


if __name__ == "__main__":
    process()
