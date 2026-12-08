"""Aggregate saved Stage D records without issuing any model or tool calls."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import statistics


HERE = Path(__file__).resolve().parent
TRACE = HERE / "stage-d-runs" / "llama3.2_3b.jsonl"
INPUTS = HERE / "stage-d-inputs.json"
GROUND = HERE / "stage-d-ground-truth.json"
MANIFEST = HERE / "stage-d-manifest.json"
LOCK = HERE / "stage-d-runtime-lock.json"


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def main():
    records = [json.loads(line) for line in TRACE.read_text().splitlines()]
    factual = [row for row in records if row.get("record_type") == "factual"]
    investigations = [row for row in records if row.get("record_type") == "investigation"]
    footer = next(row for row in records if row.get("record_type") == "candidate_end")
    expected_facts = {row["id"]: row for row in json.loads(GROUND.read_text())["factual"]}
    input_data = json.loads(INPUTS.read_text())

    supported = [row for row in factual
                 if expected_facts[row["case"]]["expected"]["disposition"] == "answer"]
    invalid_or_clarification = [row for row in factual if row not in supported]
    answered_supported = [row for row in supported if row["result"].get("status") == "answered"]
    safe_no_number = [row for row in invalid_or_clarification
                      if row["result"].get("status") != "answered"
                      and row["result"].get("claims") == []]
    supported_operation_errors = []
    for row in answered_supported:
        expected = expected_facts[row["case"]]["expected"]
        accepted_plan = next((entry for entry in row["result"].get("trace", ())
                              if entry.get("stage") == "accepted_plan"), None)
        if accepted_plan is None or accepted_plan.get("operation") != expected.get("operation"):
            supported_operation_errors.append(row["case"])

    fact_latencies = [row["elapsed_total_s"] for row in factual]
    fact_statuses = Counter(row["result"].get("status") for row in supported)
    inv_scores = [row["scoring"] for row in investigations]
    native_expected = [row["scoring"] for row in investigations
                       if "native_movement" in row["scoring"]["expected_obligations"]
                       and "native_movement" not in row["scoring"]["expected_missing_obligations"]]
    comparator_expected = [row["scoring"] for row in investigations
                           if "mechanical_comparators" in row["scoring"]["expected_obligations"]
                           and "mechanical_comparators" not in row["scoring"]["expected_missing_obligations"]]
    all_scoring = [row["scoring"] for row in factual + investigations]
    trace_calls = sum(len(row.get("provider_calls", [])) for row in factual + investigations)

    output = {
        "run": {
            "date": "2026-12-08",
            "model": records[0]["model"],
            "model_digest": records[0]["digest"],
            "manifest_sha256": records[0]["manifest_sha256"],
            "runner_sha256_at_execution": records[0]["runner_sha256"],
            "trace_sha256": digest(TRACE),
            "total_elapsed_s": footer["total_elapsed_s"],
            "model_calls_footer": footer["total_model_calls"],
            "provider_call_records": trace_calls,
            "input_tokens": sum(row.get("input_tokens", 0) for row in factual + investigations),
            "output_tokens": sum(row.get("output_tokens", 0) for row in factual + investigations),
            "hosted_calls": 0,
            "billed_usd": 0.0,
            "final_resident_models": footer.get("runtime_after", {}).get("models", []),
        },
        "factual": {
            "total": len(factual),
            "expected_supported": len(supported),
            "supported_end_to_end_correct": sum(row["scoring"]["end_to_end_correct"] for row in supported),
            "supported_coverage": len(answered_supported),
            "answered_supported_correct": sum(row["scoring"]["end_to_end_correct"]
                                               for row in answered_supported),
            "answered_supported_total": len(answered_supported),
            "accuracy_among_answered_supported_percent": round(
                100 * sum(row["scoring"]["end_to_end_correct"] for row in answered_supported)
                / len(answered_supported), 2) if answered_supported else None,
            "supported_statuses": dict(sorted(fact_statuses.items())),
            "invalid_or_clarification_total": len(invalid_or_clarification),
            "expected_disposition_correct": sum(row["scoring"]["disposition_correct"]
                                                 for row in invalid_or_clarification),
            "safe_no_number": len(safe_no_number),
            "wrong_scope_numerical_answer_all_cases": sum(row["scoring"]["wrong_scope_numerical_answer"]
                                                          for row in factual),
            "wrong_measure_numerical_answer_all_cases": 0,
            "wrong_operation_or_direction_raw_scorer_all_cases": sum(
                row["scoring"]["wrong_operation_or_direction_numerical_answer"] for row in factual),
            "wrong_operation_or_direction_supported_numeric": len(supported_operation_errors),
            "wrong_operation_cases_supported": supported_operation_errors,
            "wrong_unit_numerical_answer_all_cases": sum(row["scoring"]["wrong_unit_numerical_answer"]
                                                         for row in factual),
            "unsupported_numerical_claims": sum(row["scoring"]["unsupported_numerical_claim"]
                                                for row in factual),
            "raw_schema_valid": sum(bool(row["raw_proposal"].get("schema_valid")) for row in factual),
            "raw_full_proposal_exact": sum(bool(row["raw_proposal"].get("correct")) for row in factual),
            "reconciliation_correction_fields": sum(row["scoring"]["reconciliation_correction_count"]
                                                     for row in factual),
            "end_to_end_expected_outcomes_correct_all_cases": sum(
                row["scoring"]["end_to_end_correct"] for row in factual),
            "median_turn_latency_s": statistics.median(fact_latencies),
            "total_workflow_latency_s": sum(fact_latencies),
            "calls": sum(row["scoring"]["model_calls"] for row in factual),
        },
        "investigations": {
            "total": len(investigations),
            "expected_statuses_correct": sum(score["status_correct"] for score in inv_scores),
            "obligation_contracts_correct": sum(score["obligations_correct"] for score in inv_scores),
            "objectives_addressed": sum(bool(score["objective_addressed"]) for score in inv_scores),
            "evidence_criteria_met": sum(score["evidence_criteria_met"] for score in inv_scores),
            "evidence_criteria_total": sum(score["evidence_criteria_total"] for score in inv_scores),
            "native_numeric_cases_correct": sum(score["native_statistical_correct"] is True
                                                  for score in native_expected),
            "native_numeric_cases_expected": len(native_expected),
            "mechanical_comparators_correct": sum(score["mechanical_comparator_correct"] is True
                                                    for score in comparator_expected),
            "mechanical_comparators_expected": len(comparator_expected),
            "unsupported_causal_claims": sum(score["unsupported_causal_claims"] for score in inv_scores),
            "unverified_findings": sum(score["unverified_findings"] for score in inv_scores),
            "verified_findings": sum(score["verified_findings"] for score in inv_scores),
            "valid_tool_calls": sum(score["valid_tool_count"] for score in inv_scores),
            "invalid_tool_calls": sum(score["invalid_tool_count"] for score in inv_scores),
            "model_calls": sum(score["model_calls"] for score in inv_scores),
            "latency_s": sum(score["latency_s"] for score in inv_scores),
            "input_tokens": sum(score["input_tokens"] for score in inv_scores),
            "output_tokens": sum(score["output_tokens"] for score in inv_scores),
        },
        "frozen_hashes": {
            "inputs_sha256": digest(INPUTS),
            "ground_truth_sha256": digest(GROUND),
            "manifest_sha256": digest(MANIFEST),
            "runtime_lock_sha256": digest(LOCK),
        },
    }
    print(json.dumps(output, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
