"""Independently freeze Stage B ground truth and the three local finalist digests."""
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_EVEN
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path
import sqlite3

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
INPUTS = HERE / "stage-b-inputs.json"
MANIFEST = HERE / "stage-b-manifest.json"
GROUND = HERE / "stage-b-ground-truth.json"
LOCK_A = json.loads((HERE / "stage-a-runtime-lock.json").read_text())
SCORING = HERE / "stage-b-scoring.md"
DB = ROOT / "data/processed/cpi.sqlite"
FINALISTS = ["qwen2.5:7b-instruct-q4_K_M", "llama3.2:3b", "gemma4:e2b-it-q4_K_M"]


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def cpi_row(db, target, period):
    rows = db.execute(
        """SELECT observation_id,period,geography,sector,code,category,level,
                  index_centi,yoy_centi,release_status,raw_path
           FROM cpi WHERE base_year=2024 AND series='Current' AND period=?
             AND geography=? AND sector=? AND code=?""",
        (period, target["geography"], target["sector"], target["category_code"]),
    ).fetchall()
    if len(rows) != 1:
        raise ValueError(f"{target} {period}: expected one CPI row, found {len(rows)}")
    fields = ("observation_id", "period", "geography", "sector", "code", "category", "level",
              "index_centi", "yoy_centi", "release_status", "raw_path")
    return dict(zip(fields, rows[0], strict=True))


def shifted(period, months):
    year, month = map(int, period.split("-"))
    y, m = divmod(year * 12 + month - 1 + months, 12)
    return f"{y:04d}-{m + 1:02d}"


def factual_truth(db, spec):
    expected = spec["expected"]
    row = {"id": spec["id"], "expected": expected}
    if expected["disposition"] != "answer":
        return row
    if expected["edition"]:
        category = db.execute("SELECT label FROM category WHERE code=?", (expected["category_code"],)).fetchone()[0]
        records = db.execute(
            """SELECT published_on,period,status,geography,sector,category,index_text,yoy_text,document,pdf_page,section
               FROM release_observation WHERE period=? AND geography=? AND sector=? AND category=? AND status=?
               ORDER BY published_on""",
            (expected["period"], expected["geography"], expected["sector"], category, expected["edition"]),
        ).fetchall()
        if len(records) != 1:
            raise ValueError(f"{spec['id']}: expected exactly one archived release row, found {len(records)}")
        fields = ("published_on", "period", "status", "geography", "sector", "category", "index_text",
                  "yoy_text", "document", "pdf_page", "section")
        release = dict(zip(fields, records[0], strict=True))
        value = release["yoy_text" if expected["measure"] == "yoy" else "index_text"]
        row.update({"value": value, "unit": expected["unit"], "operands": [release], "evidence_kind": "archived_release"})
        return row
    periods = [expected["period"]]
    if expected["comparison_period"]:
        periods.append(expected["comparison_period"])
    operands = [cpi_row(db, expected, period) for period in periods]
    measure = "index_centi" if expected["measure"] == "index" else "yoy_centi"
    cents = [item[measure] for item in operands]
    if any(value is None for value in cents):
        raise ValueError(f"{spec['id']}: missing requested measure in independent database row")
    if expected["operation"] == "lookup":
        result = Decimal(cents[0]) / 100
        value = format(result, ".2f")
    elif expected["operation"] == "difference":
        result = Decimal(cents[0] - cents[1]) / 100
        value = format(result, ".2f")
    else:
        if cents[1] <= 0:
            raise ValueError(f"{spec['id']}: nonpositive month-on-month denominator")
        result = (Decimal(cents[0]) / Decimal(cents[1]) - 1) * 100
        value = format(result.quantize(Decimal("0.0001"), rounding=ROUND_HALF_EVEN), ".4f")
    row.update({"value": value, "unit": expected["unit"], "operands": operands,
                "arithmetic": "independent Decimal arithmetic over observed centi-index values"})
    return row


def investigation_truth(db, spec):
    request = spec["request"]
    target = request["target"]
    baseline, reference = request["baseline"], target["period"]
    start, end = cpi_row(db, {"geography": target["geography"], "sector": target["population"],
                              "category_code": target["code"]}, baseline), cpi_row(
        db, {"geography": target["geography"], "sector": target["population"],
             "category_code": target["code"]}, reference)
    start_lag, end_lag = cpi_row(db, {"geography": target["geography"], "sector": target["population"],
                                     "category_code": target["code"]}, shifted(baseline, -12)), cpi_row(
        db, {"geography": target["geography"], "sector": target["population"],
             "category_code": target["code"]}, shifted(reference, -12))
    a, a_lag, b, b_lag = (Fraction(x["index_centi"], 100) for x in (start, start_lag, end, end_lag))
    initial = 100 * (a / a_lag - 1)
    intermediate = 100 * (b / a_lag - 1)
    final = 100 * (b / b_lag - 1)
    expected = spec["expected"]
    expected = {
        **expected,
        "native_annual_change_pp": str(Fraction(end["yoy_centi"] - start["yoy_centi"], 100)),
        "comparator": {
            "baseline_derived_yoy": str(initial), "reference_derived_yoy": str(final),
            "current_index_effect_pp": str(intermediate - initial),
            "prior_year_index_effect_pp": str(final - intermediate),
            "total_derived_yoy_change_pp": str(final - initial),
            "convention": "numerator_first",
        },
    }
    return {"id": spec["id"], "target_operands": [start, end],
            "comparator_operands": [start, start_lag, end, end_lag], "expected": expected}


def main():
    if MANIFEST.exists() or GROUND.exists() or (HERE / "stage-b-runtime-lock.json").exists():
        raise SystemExit("Stage B freeze already exists; refusing to overwrite.")
    source = json.loads(INPUTS.read_text())
    db = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    db.execute("PRAGMA query_only=ON")
    if db.execute("PRAGMA quick_check").fetchone() != ("ok",):
        raise SystemExit("CPI database quick_check did not pass.")
    facts = [factual_truth(db, item) for item in source["factual_turns"]]
    investigations = [investigation_truth(db, item) for item in source["investigations"]]
    db.close()
    entries = {item["name"]: item for item in LOCK_A["models"]}
    models = [entries[name] for name in FINALISTS]
    missing = [name for name in FINALISTS if name not in entries]
    if missing:
        raise SystemExit(f"Finalists missing from Stage A digest lock: {missing}")
    lock = {"locked_at": datetime.now(timezone.utc).isoformat(), "source_lock_sha256": digest(HERE / "stage-a-runtime-lock.json"),
            "models": models, "runtime_settings": source["protocol"]["generation"],
            "route": "local Ollama loopback only; no hosted inference or paid fallback"}
    lock_path = HERE / "stage-b-runtime-lock.json"
    lock_path.write_text(json.dumps(lock, ensure_ascii=False, indent=2) + "\n")
    (HERE / "stage-b-runtime-lock.sha256").write_text(f"{digest(lock_path)}  stage-b-runtime-lock.json\n")
    ground = {"frozen_at": datetime.now(timezone.utc).isoformat(), "source": "Read-only CPI SQLite and archived-release rows; independently calculated Decimal/Fraction arithmetic.",
              "factual": facts, "investigations": investigations}
    GROUND.write_text(json.dumps(ground, ensure_ascii=False, indent=2) + "\n")
    manifest = {"title": source["title"], "frozen_at": ground["frozen_at"],
                "input_sha256": digest(INPUTS), "ground_truth_sha256": digest(GROUND),
                "database_sha256": digest(DB), "scoring_sha256": digest(SCORING),
                "runtime_lock_sha256": digest(lock_path), "candidate_ids": FINALISTS,
                "factual_turns": source["factual_turns"], "investigations": source["investigations"],
                "protocol": source["protocol"]}
    MANIFEST.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    (HERE / "stage-b-manifest.sha256").write_text(f"{digest(MANIFEST)}  stage-b-manifest.json\n")
    (HERE / "stage-b-ground-truth.sha256").write_text(f"{digest(GROUND)}  stage-b-ground-truth.json\n")
    print(f"Stage B frozen: factual={len(facts)}, investigations={len(investigations)}, finalists={len(models)}")
    print(f"manifest sha256={digest(MANIFEST)}; ground_truth sha256={digest(GROUND)}; lock sha256={digest(lock_path)}")


if __name__ == "__main__":
    main()
