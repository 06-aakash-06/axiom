"""Reacquire pinned public data and build a deliberately small real-data checkout."""
import argparse
import hashlib
import json
import os
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime, timezone
from decimal import Decimal
import sqlite3
from time import perf_counter
from urllib.request import Request, urlopen

from scripts.prepare import SCHEMA, centi
from src.axiom.data import Plan
from src.axiom.factual import structured_lookup
from src.axiom.registry import DEFAULT, Registry
from src.axiom.semantic_bridge import FUEL_QUESTION, build_frame, investigate
from src.axiom.semantic_projection import project
from src.axiom.semantic_store import latest_projection
from src.releases import references_from_pdf, vintages
from src.sources import PROCESSED, RAW, ROOT, level, put, save_json

MANIFEST = ROOT / "artifacts/final-bridge/public-inputs.json"
SEMANTIC_STORE = ROOT / ".axiom/compact-reviewer/semantic.sqlite"
OPTIONAL_APIS = {"validation/division_9.json", "validation/division_10.json"}
API_LEVELS = ("division", "group", "class", "sub_class", "item")


def _verify_bytes(source, raw):
    if len(raw) != source["bytes"] or hashlib.sha256(raw).hexdigest() != source["sha256"]:
        raise ValueError(f"Official bytes changed for {source['path']}. The pinned edition was preserved.")


def _public_source(source):
    path = RAW / source["path"]
    sidecar = path.with_name(path.name + ".http.json")
    if path.exists():
        _verify_bytes(source, path.read_bytes())
        meta = json.loads(sidecar.read_text())
        if meta["source_url"] != source["url"] or meta["sha256"] != source["sha256"]:
            raise ValueError(f"Local provenance differs for {source['path']}.")
        return source, meta
    request = Request(source["url"], headers={"User-Agent": "Axiom CPI compact reviewer/1.0"})
    with urlopen(request, timeout=35) as response:
        raw = response.read(source["bytes"] + 1)
        if response.status != 200 or response.geturl() != source["url"]:
            raise ValueError(f"Unexpected publisher HTTP origin or status for {source['path']}.")
    _verify_bytes(source, raw)
    meta = {
        "source_url": source["url"], "request_url": source["url"],
        "sha256": source["sha256"], "status": 200,
        "retrieved_at_utc": datetime.now(timezone.utc).isoformat(),
    }
    put(path, raw)
    save_json(sidecar, meta)
    return source, meta


def _capture(source, *, archive_only):
    optional_api = source["path"].endswith(".json")
    if optional_api and archive_only:
        return source, None, "archive-only mode selected"
    try:
        _, meta = _public_source(source)
        return source, meta, None
    except (OSError, ValueError, KeyError) as error:
        if not optional_api:
            raise
        return source, None, str(error)


def _build_cpi(pages, target, manifest_digest):
    releases = list(vintages("october.pdf"))
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(f"cpi.compact-{os.getpid()}.sqlite")
    try:
        with closing(sqlite3.connect(tmp)) as db, db:
            db.executescript(SCHEMA)
            db.execute("CREATE TABLE compact_provenance (manifest_sha256 TEXT NOT NULL)")
            db.execute("INSERT INTO compact_provenance VALUES (?)", (manifest_digest,))
            db.executemany("INSERT INTO release_observation VALUES (?,?,?,?,?,?,?,?,?,?,?)", releases)
            release_status = {(row[1], row[2]): row for row in releases
                              if row[3:6] == ("All India", "Combined", "CPI (General)")}
            for (period, status), row in release_status.items():
                db.execute("INSERT INTO release_status_evidence VALUES (?,?,?,?,?,?)",
                           ("Current", period, status, "As-issued national headline", row[8], row[9]))
            db.execute("INSERT INTO category VALUES (?,?,?,?,?,?,?,?,?)",
                       ("GENERAL", "general", "CPI (General)", None, "CPI (General)", None, None, None, None))
            for row in releases:
                db.execute("INSERT OR IGNORE INTO geography(source_label) VALUES (?)", (row[3],))
                db.execute("INSERT OR IGNORE INTO sector(source_label) VALUES (?)", (row[4],))
                if row[5] == "Food and beverages":
                    db.execute("INSERT OR IGNORE INTO category VALUES (?,?,?,?,?,?,?,?,?)",
                               ("01", "division", row[5], "GENERAL", row[5], None, None, None, None))
            for source, meta in pages:
                data = json.loads((RAW / source["path"]).read_text())
                rows = data["data"]
                if (not data.get("statusCode") or data["meta_data"]["totalPages"] != 1
                        or data["meta_data"]["totalRecords"] != len(rows) or not rows):
                    raise ValueError(f"Incomplete public response for {source['path']}.")
                page_id = db.execute(
                    "INSERT INTO source_page VALUES (NULL,?,?,?,?,?,?,?)",
                    (source["path"], source["url"], meta["retrieved_at_utc"], source["sha256"],
                     len(rows), 1, len(rows)),
                ).lastrowid
                for ordinal, row in enumerate(rows, 1):
                    if (row["base_year"], row["series"]) != ("2024", "Current"):
                        raise ValueError("Unexpected native CPI vintage in compact response.")
                    geography, sector = row["state"], row["sector"]
                    db.execute("INSERT OR IGNORE INTO geography(source_label) VALUES (?)", (geography,))
                    db.execute("INSERT OR IGNORE INTO sector(source_label) VALUES (?)", (sector,))
                    kind = level(row)
                    code = row["code"] or "GENERAL"
                    if kind != "general":
                        native_parts = code.split(".")
                        parent = "GENERAL"
                        for index, tier in enumerate(API_LEVELS[:API_LEVELS.index(kind) + 1]):
                            ancestor_code = ".".join(native_parts[:index + 1]) if tier != "item" else code
                            labels = [row[name] if pos <= index else None
                                      for pos, name in enumerate(API_LEVELS)]
                            db.execute("INSERT OR IGNORE INTO category VALUES (?,?,?,?,?,?,?,?,?)",
                                       (ancestor_code, tier, row[tier], parent, *labels))
                            parent = ancestor_code
                    db.execute(
                        """INSERT INTO observation VALUES
                           (NULL,?,?,2024,'Current',?,
                            (SELECT geo_id FROM geography WHERE source_label=?),
                            (SELECT sector_id FROM sector WHERE source_label=?),
                            ?,?,?,?,?,?,?)""",
                        (page_id, ordinal, f"{row['year']}-{int(row['month_code']):02}", geography,
                         sector, code, centi(row["index"]), centi(row["inflation"]), row["weight"],
                         row["imputation"], geography, sector))
        os.link(tmp, target)
    finally:
        tmp.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive-only", action="store_true",
                        help="exercise the publisher PDFs independently of changing API pages")
    args = parser.parse_args()
    start = perf_counter()
    sources = json.loads(MANIFEST.read_text())
    manifest_digest = hashlib.sha256(MANIFEST.read_bytes()).hexdigest()
    target = PROCESSED / "cpi.sqlite"
    if target.exists():
        with closing(sqlite3.connect(f"{target.resolve().as_uri()}?mode=ro", uri=True)) as db:
            table = db.execute("SELECT 1 FROM sqlite_master WHERE name='compact_provenance'").fetchone()
            digest = db.execute("SELECT manifest_sha256 FROM compact_provenance").fetchone() if table else None
            if not digest or digest[0] != manifest_digest:
                raise ValueError("Run compact setup in a fresh checkout. The existing CPI database was preserved.")
    with ThreadPoolExecutor(max_workers=3) as pool:
        captured = list(pool.map(lambda item: _capture(item, archive_only=args.archive_only), sources))
    if not target.exists():
        _build_cpi([(item, meta) for item, meta, _ in captured
                    if meta and item["path"].endswith(".json")], target, manifest_digest)
    with closing(sqlite3.connect(f"{target.resolve().as_uri()}?mode=ro", uri=True)) as db:
        built_pages = {row[0] for row in db.execute("SELECT raw_path FROM source_page")}
    available_api = {item["path"] for item, meta, _ in captured
                     if meta and item["path"] in OPTIONAL_APIS} & built_pages
    registry = Registry(DEFAULT)
    refs = []
    for (period, geography, label), values in references_from_pdf().items():
        if label == "CFPI":
            continue
        category = "GENERAL" if label == "CPI (General)" else "01"
        for measure, expected in zip(("index", "yoy"), values):
            source_page = f"validation/division_{int(period[-2:])}.json"
            check_api = source_page in available_api
            for edition in ("latest:2026-11-12", None) if check_api else ("latest:2026-11-12",):
                result = structured_lookup(Plan("fact", period, geography, "Combined", category, measure,
                                                edition=edition), registry)
                if (result["status"] != "answered" or not result["claims"][0]["verification"]["verified"]
                        or Decimal(result["claims"][0]["result"]["published"]) != expected):
                    raise ValueError(f"Source mismatch in {geography}, {period}, {category}, {measure}.")
            refs.append({"period": period, "geography": geography, "category": category,
                         "measure": measure, "value": str(expected), "archive_replayed": True,
                         "api_replayed": check_api})
    if len(refs) != 8:
        raise ValueError("The compact capture did not cover four complete mandatory reference pairs.")
    if not SEMANTIC_STORE.exists() or not latest_projection(SEMANTIC_STORE):
        project(path=SEMANTIC_STORE)
    semantic_mode = "publisher documents and PPAC archive available"
    semantic_tools = 0
    if "validation/fuel-items-sep.json" in built_pages:
        frame = build_frame(FUEL_QUESTION, "evidence", path=SEMANTIC_STORE)
        walkthrough = investigate(frame, path=SEMANTIC_STORE)
        if walkthrough["disposition"] != "evidence_workspace" or len(walkthrough.get("evidence", ())) != 4:
            raise ValueError("Compact Semantic Studio did not retrieve four bound source cards.")
        semantic_mode = "methodology evidence, zero calls"
        semantic_tools = walkthrough["tool_calls"]
    verified = [item for item, meta, _ in captured if meta]
    rejected = {item["path"]: reason for item, _, reason in captured if reason}
    print(json.dumps({"source_bytes": sum(item["bytes"] for item in verified), "files": len(verified),
                      "manifest_sha256": manifest_digest, "seconds": round(perf_counter() - start, 3),
                      "reference_replays": refs, "semantic_mode": semantic_mode,
                      "semantic_tools": semantic_tools, "unavailable_api_pages": rejected}, indent=2))


if __name__ == "__main__":
    main()
