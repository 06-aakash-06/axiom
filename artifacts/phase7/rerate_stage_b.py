"""Rescore saved Stage B traces after hardening the answer-type guard."""
from fractions import Fraction
import json
from pathlib import Path

from screening_runner import score_factual

HERE = Path(__file__).resolve().parent
MANIFEST = json.loads((HERE / "stage-b-manifest.json").read_text())
GROUND = json.loads((HERE / "stage-b-ground-truth.json").read_text())


def main():
    cases = {row["id"]: row for row in MANIFEST["factual_turns"]}
    factual_gold = {row["id"]: row for row in GROUND["factual"]}
    investigation_gold = {row["id"]: row for row in GROUND["investigations"]}
    rated = []
    for path in sorted((HERE / "stage-b-runs").glob("*.jsonl")):
        rows = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
        if not rows or rows[0].get("record_type") != "candidate_start":
            raise SystemExit(f"Incomplete candidate trace: {path.name}")
        header, footer = rows[0], rows[-1]
        candidate = {"trace_file": path.name, "model": header["model"],
                     "digest": header["digest"], "model_size_bytes": header["model_size_bytes"],
                     "runner_sha256": header["runner_sha256"],
                     "completed_at": footer["completed_at"],
                     "total_model_calls": footer["total_model_calls"],
                     "memory_before": header.get("host_memory_before"),
                     "memory_after": footer.get("host_memory_after"),
                     "cases": []}
        for row in rows[1:-1]:
            record = {"case": row["case"], "record_type": row["record_type"],
                      "elapsed_total_s": row["elapsed_total_s"],
                      "input_tokens": row["input_tokens"],
                      "output_tokens": row["output_tokens"],
                      "provider_calls": len(row.get("provider_calls", [])),
                      "provider_failures": sum("error" in call for call in row.get("provider_calls", [])),
                      "error": row.get("error"),
                      "original_scoring_error": row.get("scoring_error")}
            if row["record_type"] == "factual":
                gold = factual_gold[row["case"]]
                value = None if "value" not in gold else Fraction(str(gold["value"]))
                record["raw_proposal"] = row.get("raw_proposal")
                if row.get("result") is None:
                    record["scoring"] = None
                    record["rerating_error"] = "application produced no result"
                else:
                    record["scoring"] = score_factual(cases[row["case"]], row["result"],
                                                       row.get("provider_calls", []), value)
            else:
                record["scoring"] = row.get("scoring")
                if row.get("scoring_error"):
                    record["rerating_error"] = row["scoring_error"]
            candidate["cases"].append(record)
        rated.append(candidate)
    output = HERE / "stage-b-corrected-ratings.json"
    output.write_text(json.dumps({"rerating_version": 1, "source": "saved Stage B traces only; no new model calls",
                                  "candidates": rated}, ensure_ascii=False, indent=2) + "\n")
    print(f"Wrote {output.name}: {len(rated)} candidates, "
          f"{sum(len(candidate['cases']) for candidate in rated)} scored case records")


if __name__ == "__main__":
    main()
