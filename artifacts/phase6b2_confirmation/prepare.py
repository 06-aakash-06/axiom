"""Create the independent SQL ground truth and pre-run freeze for the new manifest."""
from contextlib import closing
from decimal import Decimal, ROUND_HALF_EVEN
import hashlib
import json
from datetime import datetime, timezone
import platform
from pathlib import Path
import sqlite3
import subprocess
import sys
import urllib.request

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
BASELINE = "4ca899575600deac62ddfb7abb5451e841a4989b"
APPLICATION = (
    "src/axiom/factual.py", "src/axiom/factual_semantics.py", "src/axiom/data.py",
    "src/axiom/runtime.py", "src/axiom/verifier.py", "src/axiom/registry.py",
    "src/discovery/model.py",
)
DEPENDENCIES = ("requirements.lock", "requirements-phase2-rdf.lock", ".python-version")
MODEL = "qwen2.5:7b-instruct-q4_K_M"


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def query_row(db, exp, period):
    row = db.execute(
        """SELECT observation_id,base_year,series,period,geography,sector,code,category,
                  level,index_centi,yoy_centi,release_status,raw_path
           FROM cpi
           WHERE base_year=2024 AND series='Current' AND period=? AND geography=?
             AND sector=? AND code=?""",
        (period, exp["geography"], exp["sector"], exp["category_code"]),
    ).fetchall()
    if len(row) != 1:
        raise ValueError(f"Expected one independent SQL observation for {exp} at {period}, got {len(row)}")
    return dict(zip(
        ("observation_id","base_year","series","period","geography","sector","code","category",
         "level","index_centi","yoy_centi","release_status","raw_path"), row[0], strict=True))


def number(cents):
    return str((Decimal(cents) / Decimal(100)).quantize(Decimal("0.01")))


def rounded_fraction(numerator, denominator):
    return str((Decimal(numerator) / Decimal(denominator)).quantize(
        Decimal("0.0001"), rounding=ROUND_HALF_EVEN))


def build_ground_truth(cases, db):
    output, evidence_paths = [], set()
    maximum = db.execute("SELECT MAX(period) FROM observation WHERE series='Current'").fetchone()[0]
    for case in cases:
        expected = dict(case["expected"])
        item = {"id":case["id"],"kind":case["kind"],"session":case["session"],
                "disposition":expected["disposition"]}
        if expected["disposition"] == "answer":
            periods = [expected["period"]]
            if expected["operation"] in ("difference","mom"):
                periods.append(expected["comparison_period"])
            operands = [query_row(db, expected, period) for period in periods]
            measure_key = "index_centi" if expected["measure"] == "index" else "yoy_centi"
            values = [row[measure_key] for row in operands]
            if any(value is None for value in values):
                raise ValueError(f"Missing requested measure for {case['id']}")
            operation = expected["operation"]
            if operation == "lookup":
                result_value = number(values[0])
                output_unit = "index_point" if expected["measure"] == "index" else "percent_yoy"
            elif operation == "difference":
                result_value = number(values[0] - values[1])
                output_unit = "index_point" if expected["measure"] == "index" else "percentage_point"
            else:
                if values[1] <= 0:
                    raise ValueError(f"Nonpositive month-on-month baseline for {case['id']}")
                result_value = rounded_fraction(100 * (values[0] - values[1]), values[1])
                output_unit = "percent_mom"
            edition = expected.get("edition")
            if edition:
                rows = db.execute(
                    """SELECT published_on,period,status,geography,sector,category,index_text,yoy_text,
                              document,pdf_page,section
                       FROM release_observation
                       WHERE period=? AND geography=? AND sector=? AND category=? AND status=?""",
                    (expected["period"],expected["geography"],expected["sector"],
                     "CPI (General)",edition),
                ).fetchall()
                if len(rows) != 1:
                    raise ValueError(f"Expected one archived release row for {case['id']}, got {len(rows)}")
                row = dict(zip(("published_on","period","status","geography","sector","category",
                                "index_text","yoy_text","document","pdf_page","section"),rows[0],strict=True))
                result_value = row["yoy_text"]
                output_unit = "percent_yoy"
                item["edition_record"] = row
                item["edition_observation_id"] = "|".join(
                    (row["published_on"],row["period"],row["geography"],row["sector"],row["category"]))
                evidence_paths.add(ROOT / "data/raw/publications" / row["document"])
            item.update({k:expected[k] for k in (
                "operation","geography","sector","category_code","period","comparison_period",
                "measure","edition") if k in expected})
            item["category"] = operands[0]["category"]
            item["category_level"] = operands[0]["level"]
            item["scope"] = {"base_year":2024,"series":"Current","geography":expected["geography"],
                             "sector":expected["sector"],"category_code":expected["category_code"],
                             "category":operands[0]["category"],"category_level":operands[0]["level"],
                             "measure":expected["measure"],"period":expected["period"],
                             "edition":edition}
            item["operator"] = {"lookup":"identity","difference":"subtract",
                                "mom":"relative_change"}[operation]
            item["unit"] = output_unit
            item["value"] = result_value
            if edition:
                edition_row = item["edition_record"]
                item["operands"] = [{
                    "role":"reference","observation_id":item["edition_observation_id"],
                    "period":edition_row["period"],"value":edition_row["yoy_text"],
                    "measure":"yoy","release_status":edition_row["status"],
                    "published_on":edition_row["published_on"],
                    "raw_path":"data/raw/publications/"+edition_row["document"]}]
            else:
                item["operands"] = [
                    {"role":"reference" if i==0 else "baseline",
                     "observation_id":row["observation_id"],"period":row["period"],
                     "value":number(row[measure_key]),"measure":expected["measure"],
                     "release_status":row["release_status"],"raw_path":row["raw_path"]}
                    for i,row in enumerate(operands)]
            evidence_paths.update(ROOT / "data/raw" / row["raw_path"] for row in operands)
        else:
            item.update({k:expected[k] for k in expected if k not in ("disposition",)})
            if case["id"] in ("S07","S08"):
                periods = expected.get("candidate_periods")
                if not periods:
                    periods = [expected["baseline_period"],expected["reference_period"]]
                operands = [query_row(db,expected,period) for period in periods]
                key="index_centi"
                first,second=(row[key] for row in operands)
                item["candidate_values"] = {
                    "index_point_difference":number(second-first),
                    "relative_percent_change":rounded_fraction(100*(second-first),first),
                    "observation_ids":[row["observation_id"] for row in operands]}
                evidence_paths.update(ROOT / "data/raw" / row["raw_path"] for row in operands)
            if case["id"] == "P03":
                candidate_rows=[]
                for geography in expected["geographies"]:
                    candidate=dict(expected,geography=geography)
                    row=query_row(db,candidate,expected["period"])
                    candidate_rows.append({
                        "observation_id":row["observation_id"],"period":row["period"],
                        "geography":row["geography"],"sector":row["sector"],
                        "category_code":row["code"],"index_value":number(row["index_centi"]),
                        "raw_path":row["raw_path"]})
                    evidence_paths.add(ROOT / "data/raw" / row["raw_path"])
                item["candidate_observations"]=candidate_rows
            if case["id"] == "P04":
                item["latest_current_period"] = maximum
                item["requested_scope"] = {k:expected[k] for k in (
                    "geography","sector","category_code","period","measure")}
        output.append(item)
    return output,evidence_paths


def main():
    if subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip() != BASELINE:
        raise RuntimeError("Run preparation at the pinned clean repository baseline.")
    cases = json.loads((HERE / "manifest.json").read_text())
    assert len(cases)==24
    assert [c["id"] for c in cases] == (
        [f"F{i:02}" for i in range(1,5)] + [f"S{i:02}" for i in range(1,9)]
        + [f"C{i:02}" for i in range(1,9)] + [f"P{i:02}" for i in range(1,5)])
    assert {k:sum(c["kind"]==k for c in cases) for k in ("standalone","statistical","conversation","publication")} == {
        "standalone":4,"statistical":8,"conversation":8,"publication":4}
    dbpath=ROOT / "data/processed/cpi.sqlite"
    with closing(sqlite3.connect(dbpath.as_uri()+"?mode=ro",uri=True)) as db:
        db.execute("PRAGMA query_only=ON")
        if db.execute("PRAGMA quick_check").fetchone() != ("ok",):
            raise ValueError("Frozen CPI database integrity check failed")
        truth,evidence=build_ground_truth(cases,db)
        latest_current=db.execute(
            "SELECT MAX(period) FROM observation WHERE series='Current'").fetchone()[0]
    (HERE/"ground_truth.json").write_text(json.dumps(truth,indent=2,ensure_ascii=False)+"\n")
    (HERE/"snapshot.sha256").write_text(f"{sha(dbpath)}  data/processed/cpi.sqlite\n")
    current_evidence = set()
    expanded_evidence=set()
    for path in evidence:
        if not path.is_file():
            raise FileNotFoundError(path)
        expanded_evidence.add(path)
        sidecar=Path(str(path)+".http.json")
        if sidecar.is_file():
            expanded_evidence.add(sidecar)
    current_evidence=expanded_evidence
    raw_lines=[f"{sha(path)}  {path.relative_to(ROOT)}" for path in sorted(current_evidence)]
    (HERE/"raw-evidence.sha256").write_text("\n".join(raw_lines)+"\n")
    ledger=ROOT/".axiom/reviews.jsonl"
    (HERE/"ledger.sha256").write_text(f"{sha(ledger)}  .axiom/reviews.jsonl\n")

    current_sources=[]
    for name in APPLICATION:
        path=ROOT/name
        current_sources.append(f"{sha(path)}  {name}")
    (HERE/"application.sha256").write_text("\n".join(current_sources)+"\n")
    dep_lines=[f"{sha(ROOT/name)}  {name}" for name in DEPENDENCIES]
    (HERE/"dependencies.sha256").write_text("\n".join(dep_lines)+"\n")
    freeze = {
        "baseline_commit":BASELINE,
        "repository":"06-aakash-06/axiom",
        "branch":"main",
        "manifest_sha256":sha(HERE/"manifest.json"),
        "ground_truth_sha256":sha(HERE/"ground_truth.json"),
        "snapshot_sha256":sha(dbpath),
        "ledger_sha256":sha(ledger),
        "frozen_at_utc":datetime.now(timezone.utc).isoformat(),
        "python":sys.version,
        "platform":platform.platform(),
        "model":MODEL,
        "latest_current_period":latest_current,
    }
    with urllib.request.urlopen("http://127.0.0.1:11434/api/tags") as response:
        models=json.load(response)["models"]
    selected=next(model for model in models if model["name"]==MODEL)
    with urllib.request.urlopen("http://127.0.0.1:11434/api/version") as response:
        ollama_version=json.load(response)["version"]
    freeze["model_digest"]=selected["digest"]
    freeze["ollama_version"]=ollama_version
    freeze["model_parameters"]={"temperature":0,"seed":719,"num_predict":180,"num_ctx":4096}
    (HERE/"configuration.json").write_text(json.dumps(freeze,indent=2)+"\n")
    pip = subprocess.check_output([str(ROOT/".venv313/bin/python"),"-m","pip","freeze"],cwd=ROOT,text=True)
    (HERE/"dependencies.txt").write_text(pip)
    docs = ("README.md","artifacts/phase6b2/handover.md",
            "artifacts/phase6b2/decisions.md","artifacts/phase6b2/evaluation.md")
    (HERE/"documentation.sha256").write_text("\n".join(
        f"{sha(ROOT/name)}  {name}" for name in docs)+"\n")
    runtime_files = (
        "manifest.json","ground_truth.json","protocol.json","configuration.json",
        "application.sha256","documentation.sha256","snapshot.sha256","raw-evidence.sha256",
        "ledger.sha256","dependencies.sha256","dependencies.txt","prepare.py","run.py",
        "score.py","check_preservation.py","manifest.sha256",
    )
    (HERE/"manifest.sha256").write_text(f"{sha(HERE/'manifest.json')}  manifest.json\n")
    lines=[f"{sha(HERE/name)}  {name}" for name in runtime_files if (HERE/name).is_file()]
    (HERE/"freeze.sha256").write_text("\n".join(lines)+"\n")
    print(f"Frozen {len(cases)} cases and {len(truth)} ground-truth records.")
    print(f"Frozen {len(current_evidence)} raw evidence files.")
    print(f"Model {MODEL} {selected['digest']} via Ollama {ollama_version}.")
    print(f"Latest Current CPI period {latest_current}; frozen snapshot SHA-256 {freeze['snapshot_sha256']}.")


if __name__=="__main__":
    main()
