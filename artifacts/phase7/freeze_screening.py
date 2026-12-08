"""Freeze Stage A inputs and derive independent ground truth from read-only SQL."""
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_EVEN
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
from hashlib import file_digest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
INPUTS = HERE / "screening-inputs.json"
MANIFEST = HERE / "stage-a-manifest.json"
GROUND = HERE / "stage-a-ground-truth.json"
DB = ROOT / "data/processed/cpi.sqlite"


def digest_file(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def money(cents):
    return format(Decimal(cents) / Decimal(100), ".2f")


def row(db, case, period):
    query = """SELECT o.index_centi, o.yoy_centi FROM observation o
               JOIN geography g ON g.geo_id=o.geography_id
               JOIN sector s ON s.sector_id=o.sector_id
               WHERE o.base_year=2024 AND o.series='Current' AND o.category_code=?
                 AND g.source_label=? AND s.source_label=? AND o.period=?"""
    rows = db.execute(query, (case["category_code"], case["geography"], case["sector"], period)).fetchall()
    if len(rows) != 1:
        raise ValueError(f"Expected exactly one SQLite row for {case['id']} at {period}; got {len(rows)}")
    return {"index_centi": rows[0][0], "yoy_centi": rows[0][1]}


def shift_period(period, delta):
    year, month = map(int, period.split("-"))
    serial = year * 12 + month - 1 + delta
    shifted_year, shifted_month = divmod(serial, 12)
    return f"{shifted_year:04d}-{shifted_month + 1:02d}"


def investigation_row(db, target, period):
    actual = db.execute("""SELECT o.index_centi, o.yoy_centi FROM observation o
        JOIN geography g ON g.geo_id=o.geography_id JOIN sector s ON s.sector_id=o.sector_id
        WHERE o.base_year=2024 AND o.series='Current' AND o.category_code=?
          AND g.source_label=? AND s.source_label=? AND o.period=?""",
        (target["code"], target["geography"], target["population"], period)).fetchall()
    if len(actual) != 1:
        raise ValueError(f"Expected exactly one investigation operand for {target} at {period}; got {len(actual)}")
    return {"period": period, "index_centi": actual[0][0], "yoy_centi": actual[0][1]}


def independent_comparator(rows):
    # Exact Fraction arithmetic, independent of the application's comparator implementation.
    a, a_lag, b, b_lag = (Fraction(item["index_centi"], 100) for item in rows)
    start = 100 * (a / a_lag - 1)
    intermediate = 100 * (b / a_lag - 1)
    end = 100 * (b / b_lag - 1)
    return {
        "baseline_derived_yoy": str(start),
        "reference_derived_yoy": str(end),
        "current_index_effect_pp": str(intermediate - start),
        "prior_year_index_effect_pp": str(end - intermediate),
        "total_derived_yoy_change_pp": str(end - start),
        "convention": "numerator_first"
    }


def target_data(db, spec):
    targets = []
    for period in dict.fromkeys((spec["period"], spec.get("comparison_period"))):
        if not period:
            continue
        item = row(db, spec, period)
        key = "index_centi" if spec["measure"] == "index" else "yoy_centi"
        if item[key] is None:
            raise ValueError(f"Missing independent {spec['measure']} operand for {spec['id']} at {period}")
        targets.append({"period": period, "index_centi": item["index_centi"], "yoy_centi": item["yoy_centi"]})
    return targets


def release_data(db, spec):
    category = db.execute("SELECT label FROM category WHERE code=?", (spec["category_code"],)).fetchone()
    if not category:
        raise ValueError(f"Missing category label for {spec['id']}")
    releases = db.execute("""SELECT published_on, status, index_text, yoy_text FROM release_observation
        WHERE period=? AND geography=? AND sector=? AND category=? AND status=?
        ORDER BY published_on""", (spec["period"], spec["geography"], spec["sector"], category[0], spec["edition"])).fetchall()
    if not releases:
        raise ValueError(f"No matching as-issued edition for {spec['id']}")
    release = releases[-1]
    return [{"period": spec["period"], "published_on": release[0], "status": release[1],
             "index_text": release[2], "yoy_text": release[3]}]


def value_for(case, operands, db):
    if case["edition"]:
        releases = release_data(db, case)
        if not releases:
            raise ValueError(f"No matching as-issued edition for {case['id']}")
        text = releases[0]["index_text" if case["measure"] == "index" else "yoy_text"]
        if text is None:
            raise ValueError(f"Missing release measure for {case['id']}")
        return text
    measure_key = "index_centi" if case["measure"] == "index" else "yoy_centi"
    values = {item["period"]: item[measure_key] for item in operands}
    reference = Decimal(values[case["period"]]) / Decimal(100)
    if case["operation"] == "lookup":
        return format(reference, ".2f")
    baseline = Decimal(values[case["comparison_period"]]) / Decimal(100)
    if case["operation"] == "difference":
        return format(reference - baseline, ".2f")
    if case["operation"] == "mom":
        result = ((reference / baseline) - Decimal(1)) * Decimal(100)
        return format(result.quantize(Decimal("0.0001"), rounding=ROUND_HALF_EVEN), ".4f")
    raise ValueError(f"Unexpected operation {case['operation']}")


def main():
    if MANIFEST.exists() or GROUND.exists():
        raise SystemExit("Frozen Stage A files already exist; refusing to overwrite.")
    source = json.loads(INPUTS.read_text())
    facts = []
    connection = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    try:
        for spec in source["factual_turns"]:
            expected = spec["expected"]
            record = {"id": spec["id"], "expected": expected}
            if expected["disposition"] == "answer":
                operands = release_data(connection, expected) if expected["edition"] else target_data(connection, expected)
                record["operands"] = operands
                record["value"] = value_for(expected, operands, connection)
            facts.append(record)
        investigation_facts = []
        for spec in source["investigations"]:
            request = spec["request"]
            target = request["target"]
            baseline, reference = request["baseline"], target["period"]
            rows = [investigation_row(connection, target, period) for period in (baseline, reference)]
            lag_rows = [investigation_row(connection, target, shift_period(period, -12))
                        for period in (baseline, reference)]
            comparator_rows = [rows[0], lag_rows[0], rows[1], lag_rows[1]]
            expected = {
                "native_annual_change_pp": str(Fraction(rows[1]["yoy_centi"] - rows[0]["yoy_centi"], 100)),
                "comparator": independent_comparator(comparator_rows),
                **spec["expected"]
            }
            investigation_facts.append({"id": spec["id"], "target": target,
                                        "native_operands": rows, "comparator_operands": comparator_rows,
                                        "expected": expected})
    finally:
        connection.close()
    ground = {"frozen_at": datetime.now(timezone.utc).isoformat(),
              "facts_source": "read-only SQLite; independent decimal/Fraction arithmetic",
              "factual": facts, "investigations": investigation_facts}
    ground_bytes = (json.dumps(ground, ensure_ascii=False, indent=2) + "\n").encode()
    manifest = {
        "title": "Axiom Phase 7 Stage A screening benchmark",
        "frozen_at": ground["frozen_at"],
        "input_manifest": INPUTS.name,
        "input_sha256": digest_file(INPUTS),
        "ground_truth_file": GROUND.name,
        "ground_truth_sha256": sha256(ground_bytes).hexdigest(),
        "database_path": "data/processed/cpi.sqlite",
        "database_sha256": digest_file(DB),
        "scoring_definitions": "stage-a-scoring.md",
        "scoring_sha256": digest_file(HERE / "stage-a-scoring.md"),
        "candidate_ids": [
            "qwen2.5:7b-instruct-q4_K_M", "llama3.2:3b", "llama3.1:8b",
            "qwen3:8b-q4_K_M", "phi4-mini:3.8b-q4_K_M",
            "ministral-3:8b-instruct-2512-q4_K_M", "gemma4:e2b-it-q4_K_M"
        ],
        "factual_turns": source["factual_turns"],
        "investigations": source["investigations"],
        "protocol": source["protocol"]
    }
    for path, content in ((GROUND, ground), (MANIFEST, manifest)):
        path.write_text(json.dumps(content, ensure_ascii=False, indent=2) + "\n")
    for path in (MANIFEST, GROUND):
        print(f"{path.name} sha256={sha256(path.read_bytes()).hexdigest()}")
    print(f"factual turns={len(facts)}; investigations={len(investigation_facts)}; inference calls=0")


if __name__ == "__main__":
    main()
