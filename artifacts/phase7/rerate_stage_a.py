"""Correct two frozen-trace scoring implementation defects without new inference."""
from fractions import Fraction
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
MANIFEST = json.loads((HERE / "stage-a-manifest.json").read_text())
GROUND = json.loads((HERE / "stage-a-ground-truth.json").read_text())
CASES = {case["id"]: case for case in MANIFEST["factual_turns"]}
GROUND_INV = {row["id"]: row for row in GROUND["investigations"]}
RUNS = HERE / "stage-a-runs-v2"


def equals_fraction(value, expected):
    try:
        return Fraction(str(value)) == Fraction(str(expected))
    except (TypeError, ValueError, ZeroDivisionError):
        return False


def rate_investigation(case, row):
    result = row.get("result") or {}
    expected = case["expected"]
    original = row.get("scoring") or {}
    completeness = result.get("completeness", {})
    obligation_rows = completeness.get("obligations", {})
    satisfied = {name for name, item in obligation_rows.items() if item.get("status") == "satisfied"}
    missing = set(completeness.get("missing_obligations", []))
    expected_satisfied = set(expected["obligations"]) - set(expected["missing"])
    obligations_correct = satisfied == expected_satisfied and missing == set(expected["missing"])

    ground = GROUND_INV[case["id"]]["expected"]
    expected_native = ground.get("native_annual_change_pp")
    headline = result.get("findings", {}).get("headline", [])
    native = next((finding for finding in headline
                   if finding.get("operation") in {"annual_rate_change", "difference"}), None)
    native_correct = (None if expected_native is None else bool(
        native and native.get("unit") == "percentage_point"
        and equals_fraction(native.get("value"), expected_native)))
    target = case["request"]["target"]
    actual_target = result.get("request", {}).get("target", {})
    target_correct = all(actual_target.get(field) == value for field, value in target.items())
    updates = {
        "target_correct": target_correct,
        "obligations_correct": obligations_correct,
        "satisfied_obligations": sorted(satisfied),
        "expected_satisfied_obligations": sorted(expected_satisfied),
        "missing_obligations": sorted(missing),
        "expected_missing_obligations": sorted(expected["missing"]),
        "native_statistical_correct": native_correct,
        "native_operation_observed": native.get("operation") if native else None,
        "native_value_observed": native.get("value") if native else None,
        "status_correct": result.get("status") == expected["status"],
        "status_actual": result.get("status"),
        "status_expected": expected["status"],
        "evidence_criteria": original.get("evidence_criteria", {}),
        "evidence_criteria_met": original.get("evidence_criteria_met", 0),
        "evidence_criteria_total": original.get("evidence_criteria_total", 0),
        "mechanical_comparator_correct": original.get("mechanical_comparator_correct"),
        "unsupported_causal_claims": original.get("unsupported_causal_claims", 0),
        "verified_claim_count": original.get("verified_claim_count", 0),
        "failed_tool_calls": original.get("failed_tool_calls", []),
        "rejected_model_rounds": original.get("rejected_model_rounds", []),
        "model_calls": original.get("model_calls"),
        "tool_calls": original.get("tool_calls"),
        "latency_s": row.get("elapsed_total_s"),
        "original_obligations_correct": original.get("obligations_correct"),
        "original_native_statistical_correct": original.get("native_statistical_correct"),
    }
    return updates


def main():
    output = {}
    for path in sorted(RUNS.glob("*.jsonl")):
        rows = [json.loads(line) for line in path.read_text().splitlines()]
        header = next((row for row in rows if row.get("record_type") == "candidate_start"), {})
        model = header.get("model", path.stem)
        output[model] = {row["case"]: rate_investigation(
            next(case for case in MANIFEST["investigations"] if case["id"] == row["case"]), row)
            for row in rows if row.get("record_type") == "investigation"}
    destination = HERE / "stage-a-corrected-ratings.json"
    destination.write_text(json.dumps({
        "source_runs": "stage-a-runs-v2/*.jsonl",
        "manifest_sha256": __import__("hashlib").sha256((HERE / "stage-a-manifest.json").read_bytes()).hexdigest(),
        "ground_truth_sha256": __import__("hashlib").sha256((HERE / "stage-a-ground-truth.json").read_bytes()).hexdigest(),
        "method": "Rerated saved raw application results against the unchanged frozen targets, obligations, missing obligations, and exact native values; no inference was repeated.",
        "scoring_implementation_corrections": [
            "Treat difference and annual_rate_change as equivalent valid native movement operations when their published-rate difference, percentage_point unit, and target match the frozen expectation.",
            "Compare satisfied obligations to expected obligations minus the explicitly expected missing obligations, and compare the missing set exactly.",
        ],
        "models": output,
    }, ensure_ascii=False, indent=2) + "\n")
    print(f"Rerated {sum(map(len, output.values()))} saved investigation records across {len(output)} models.")


if __name__ == "__main__":
    main()
