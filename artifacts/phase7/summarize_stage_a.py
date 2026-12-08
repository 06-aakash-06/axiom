"""Summarize the complete corrected Stage A JSONL records without changing scores."""
from collections import Counter
from datetime import datetime
import json
from pathlib import Path
import re
import statistics

HERE = Path(__file__).resolve().parent
MANIFEST = json.loads((HERE / "stage-a-manifest.json").read_text())
RUNS = HERE / "stage-a-runs-v2"
CORRECTED = json.loads((HERE / "stage-a-corrected-ratings.json").read_text())["models"]


def percentile(values, p):
    if not values:
        return None
    ordered = sorted(values)
    return round(ordered[min(len(ordered) - 1, int((len(ordered) - 1) * p))], 3)


def period(value):
    if value is None:
        return None
    value = str(value).strip().casefold()
    iso = re.fullmatch(r"(20\d{2})-(\d{2})", value)
    if iso:
        return value
    months = {name.casefold(): i for i, name in enumerate(
        ("January", "February", "March", "April", "May", "June", "July", "August",
         "September", "October", "November", "December"), 1)}
    months.update({name[:3].casefold(): i for i, name in enumerate(
        ("January", "February", "March", "April", "May", "June", "July", "August",
         "September", "October", "November", "December"), 1)})
    match = re.fullmatch(r"([a-z]+)\.?\s*,?\s+(20\d{2})", value)
    if match and match.group(1) in months:
        return f"{match.group(2)}-{months[match.group(1)]:02}"
    return None


def raw_semantic_correct(record, expected):
    raw = record.get("raw_proposal", {})
    proposal = raw.get("proposal")
    if not raw.get("schema_valid") or proposal is None:
        return False
    for key, wanted in expected.items():
        actual = proposal.get(key)
        if key in {"period", "comparison_period"}:
            if period(actual) != period(wanted):
                return False
        elif wanted is None:
            if actual is not None:
                return False
        elif " ".join(str(actual).casefold().split()) != " ".join(str(wanted).casefold().split()):
            return False
    return True


def summarize(path):
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    header = next((row for row in rows if row.get("record_type") == "candidate_start"), {})
    footer = next((row for row in rows if row.get("record_type") == "candidate_end"), {})
    facts = [row for row in rows if row.get("record_type") == "factual"]
    investigations = [row for row in rows if row.get("record_type") == "investigation"]
    fact_cases = {case["id"]: case for case in MANIFEST["factual_turns"]}
    schema_valid = sum(row.get("raw_proposal", {}).get("schema_valid", False) for row in facts)
    raw_exact = sum(row.get("raw_proposal", {}).get("correct", False) for row in facts)
    raw_semantic = sum(raw_semantic_correct(row, fact_cases[row["case"]]["proposal_expected"])
                       for row in facts)
    field_counts = Counter()
    field_denominators = Counter()
    for row in facts:
        for field, correct in row.get("raw_proposal", {}).get("field_correctness", {}).items():
            field_denominators[field] += 1
            field_counts[field] += bool(correct)
    e2e = [row.get("scoring") for row in facts if row.get("scoring")]
    answered = [row for row in e2e if row.get("answered")]
    supported = [row for row in e2e if row.get("expected_disposition") == "answer"]
    factual_times = [row.get("elapsed_total_s", 0) for row in facts]
    call_rows = [call for row in [*facts, *investigations] for call in row.get("provider_calls", [])]
    corrected_investigations = CORRECTED[header.get("model", path.stem)]
    good_investigations = [corrected_investigations[row["case"]] for row in investigations
                           if row["case"] in corrected_investigations]
    exact_status = sum(row.get("status_correct", False) for row in good_investigations)
    obligations = sum(row.get("obligations_correct", False) for row in good_investigations)
    objective_contract = sum(row.get("target_correct", False) and row.get("status_correct", False)
                             and row.get("obligations_correct", False)
                             and row.get("evidence_criteria_met") == row.get("evidence_criteria_total")
                             and row.get("unsupported_causal_claims", 0) == 0
                             for row in good_investigations)
    native_correct = sum(row.get("native_statistical_correct") is True for row in good_investigations)
    comparator_correct = sum(row.get("mechanical_comparator_correct") is True for row in good_investigations)
    evidence_hit = sum(row.get("evidence_criteria_met", 0) for row in good_investigations)
    evidence_total = sum(row.get("evidence_criteria_total", 0) for row in good_investigations)
    call_latencies = [call.get("call", {}).get("elapsed_s") for call in call_rows
                      if call.get("call", {}).get("elapsed_s") is not None]
    input_tokens = sum(call.get("call", {}).get("input_tokens", 0) for call in call_rows)
    output_tokens = sum(call.get("call", {}).get("output_tokens", 0) for call in call_rows)
    errors = sum("error" in call for call in call_rows)
    started = datetime.fromisoformat(header["started_at"]) if header.get("started_at") else None
    finished = datetime.fromisoformat(footer["completed_at"]) if footer.get("completed_at") else None
    return {
        "model": header.get("model", path.stem), "digest": header.get("digest"),
        "runner_sha256": header.get("runner_sha256"),
        "complete": bool(header and footer and len(facts) == 12 and len(investigations) == 3),
        "factual_cases": len(facts), "raw_schema_valid": schema_valid,
        "raw_exact_full_proposals": raw_exact, "raw_date_normalized_full_proposals": raw_semantic,
        "raw_field_correct": {key: {"correct": field_counts[key], "total": field_denominators[key]}
                               for key in sorted(field_denominators)},
        "factual_supported_cases": len(supported), "factual_end_to_end_correct": sum(
            row.get("end_to_end_correct", False) for row in e2e),
        "factual_answered": len(answered), "factual_accuracy_among_answers": sum(
            row.get("end_to_end_correct", False) for row in answered),
        "reconciliation_corrections": sum(row.get("reconciliation_correction_count", 0) for row in e2e),
        "raw_wrong_to_application_correct": sum(
            (not row.get("raw_proposal", {}).get("correct", False))
            and bool(row.get("scoring", {}).get("end_to_end_correct")) for row in facts),
        "wrong_scope_numerical_answers": sum(row.get("wrong_scope_numerical_answer", False) for row in e2e),
        "wrong_operation_or_direction_numerical_answers": sum(
            row.get("wrong_operation_or_direction_numerical_answer", False) for row in e2e),
        "wrong_unit_numerical_answers": sum(row.get("wrong_unit_numerical_answer", False) for row in e2e),
        "unsupported_numerical_claims": sum(row.get("unsupported_numerical_claim", False) for row in e2e),
        "safe_invalid_dispositions": sum(row.get("invalid_request_safely_disposed", False) for row in e2e),
        "factual_latency_p50_s": percentile(factual_times, .5),
        "factual_latency_p90_s": percentile(factual_times, .9),
        "investigations": len(investigations), "investigation_status_correct": exact_status,
        "investigation_obligations_correct": obligations,
        "investigation_objective_contract_correct": objective_contract,
        "investigation_native_statistical_correct": native_correct,
        "investigation_mechanical_comparator_correct": comparator_correct,
        "investigation_evidence_criteria_met": evidence_hit,
        "investigation_evidence_criteria_total": evidence_total,
        "investigation_cases": [{
            "id": row.get("case"), "status_correct": corrected_investigations[row["case"]].get("status_correct"),
            "actual_status": corrected_investigations[row["case"]].get("status_actual"),
            "expected_status": corrected_investigations[row["case"]].get("status_expected"),
            "target_correct": corrected_investigations[row["case"]].get("target_correct"),
            "obligations_correct": corrected_investigations[row["case"]].get("obligations_correct"),
            "evidence_criteria": corrected_investigations[row["case"]].get("evidence_criteria"),
            "native_statistical_correct": corrected_investigations[row["case"]].get("native_statistical_correct"),
            "native_operation_observed": corrected_investigations[row["case"]].get("native_operation_observed"),
            "mechanical_comparator_correct": corrected_investigations[row["case"]].get("mechanical_comparator_correct"),
            "unsupported_causal_claims": corrected_investigations[row["case"]].get("unsupported_causal_claims"),
            "calls": corrected_investigations[row["case"]].get("model_calls"),
            "tools": corrected_investigations[row["case"]].get("tool_calls"),
            "seconds": row.get("elapsed_total_s"),
            "scoring_error": row.get("scoring_error"), "error": row.get("error"),
        } for row in investigations],
        "total_model_calls": len(call_rows), "provider_failures": errors,
        "input_tokens": input_tokens, "output_tokens": output_tokens,
        "model_call_latency_p50_s": percentile(call_latencies, .5),
        "model_call_latency_p90_s": percentile(call_latencies, .9),
        "candidate_wall_seconds": round((finished - started).total_seconds(), 3)
                                  if started and finished else None,
        "scoring_errors": sum(bool(row.get("scoring_error")) for row in [*facts, *investigations]),
        "serialization_errors": sum(bool(row.get("serialization_error")) for row in [*facts, *investigations]),
    }


def main():
    summaries = [summarize(path) for path in sorted(RUNS.glob("*.jsonl"))]
    (HERE / "stage-a-summary.json").write_text(json.dumps(summaries, ensure_ascii=False, indent=2) + "\n")
    lines = ["# Stage A screening results", "", "Corrected full pass only; the aborted first attempt is separately preserved and excluded. End-to-end sample: 12 factual turns plus three typed investigations per candidate. Investigation scores use the saved-trace rerating in [stage-a-corrected-ratings.json](stage-a-corrected-ratings.json); frozen expectations did not change.", "",
             "| Model | Fact E2E | Raw schema | Raw exact full | Raw date-normalized full | Objective contract | Native arithmetic | Comparator | Evidence criteria | Calls | Tokens in/out | Factual p50 (s) | Candidate time (s) |",
             "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for row in summaries:
        lines.append(f"| `{row['model']}` | {row['factual_end_to_end_correct']}/{row['factual_cases']} | "
                     f"{row['raw_schema_valid']}/{row['factual_cases']} | "
                     f"{row['raw_exact_full_proposals']}/{row['factual_cases']} | "
                     f"{row['raw_date_normalized_full_proposals']}/{row['factual_cases']} | "
                     f"{row['investigation_objective_contract_correct']}/{row['investigations']} | "
                     f"{row['investigation_native_statistical_correct']}/{row['investigations']} | "
                     f"{row['investigation_mechanical_comparator_correct']}/{row['investigations']} | "
                     f"{row['investigation_evidence_criteria_met']}/{row['investigation_evidence_criteria_total']} | "
                     f"{row['total_model_calls']} | {row['input_tokens']}/{row['output_tokens']} | "
                     f"{row['factual_latency_p50_s']} | {row['candidate_wall_seconds']} |")
    lines.extend(["", "Raw exact-full requires every proposal field to match the frozen expected value after case/whitespace normalization; a separate diagnostic normalizes month-name dates to YYYY-MM. Both still require every field (including nulls) to match. The objective contract score requires exact target, expected status, expected satisfied and missing obligations, all evidence criteria, and no unsupported causal claims. Native movement accepts either valid typed difference operation when its exact published-rate change and unit match the frozen ground truth.", "", "The end-to-end factual metric is the primary correctness score after Axiom reconciliation and evidence verification. See [stage-a-score-audit.md](stage-a-score-audit.md) for the implementation defects corrected during saved-trace rerating.", ""])
    (HERE / "stage-a-results.md").write_text("\n".join(lines))
    print(f"Wrote {len(summaries)} candidate summaries.")


if __name__ == "__main__":
    main()
