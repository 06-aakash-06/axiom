"""Execute the frozen Phase 6F typed development cases once with local Qwen."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

from artifacts.phase6e.run_live import metrics, public
from src.axiom.data import QueryError
from src.axiom.investigation_agent import investigate
from src.axiom.investigation_contracts import Budget, parse_request
from src.discovery.model import Ollama

HERE = Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--manifest", choices=("manifest.json", "demonstration-manifest.json"),
                        default="manifest.json")
    parser.add_argument("--case", help="Run one named case from the frozen manifest.")
    args = parser.parse_args()
    path = HERE / args.manifest
    raw = path.read_bytes()
    digest = sha256(raw).hexdigest()
    if digest != path.with_suffix(".sha256").read_text().split()[0]:
        raise ValueError("Manifest hash mismatch.")
    manifest = json.loads(raw)
    cases = [case for case in manifest["cases"] if args.case in (None, case["id"])]
    if not cases:
        parser.error("Unknown case ID for this manifest.")
    with args.output.open("x") as output:
        for case in cases:
            record = {"case": case["id"], "classification": case["classification"], "manifest": digest,
                      "model": manifest["model"]}
            try:
                result = investigate(parse_request(case["request"]), provider=Ollama(manifest["model"]),
                                     budget=Budget(**manifest["budget"]))
            except QueryError as error:
                record.update(status="invalid_typed_request", error=str(error))
                output.write(json.dumps(record) + "\n")
                output.flush()
                print(case["id"], str(error), flush=True)
                continue
            measured = metrics(result, case)
            assessment = result["completeness"]
            satisfied = [key for key, row in assessment["obligations"].items() if row["status"] == "satisfied"]
            measured.update(status=result["status"], objective_addressed=assessment["objective_addressed"],
                            satisfied=satisfied, missing=assessment["missing_obligations"],
                            obligations_match=(set(satisfied) == set(case["obligations"])
                                               and set(assessment["missing_obligations"]) == set(case["missing"])),
                            status_matches=result["status"] == case["status"])
            record.update(metrics=measured, run=result)
            output.write(json.dumps(public(record), ensure_ascii=False, separators=(",", ":")) + "\n")
            output.flush()
            print(case["id"], json.dumps(measured), flush=True)


if __name__ == "__main__":
    main()
