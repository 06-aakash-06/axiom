"""Score an exposed Qwen regression capture against the preserved Phase 6B SQL expectations."""
import argparse
from collections import Counter
from contextlib import closing
from fractions import Fraction
import json
from pathlib import Path
import re
import sqlite3
from statistics import mean, median

OLD = Path(__file__).resolve().parent.parent / "phase6b_holdout"

CLARIFICATION = {
    "H24": r"sector|rural.*urban", "H27": r"geography", "H28": r"month",
    "H29": r"as-of|cutoff", "H30": r"geography", "H31": r"sector|rural.*urban",
    "H32": r"category|commodity", "H33": r"month|year",
    "H34": r"caus|explan|outside", "H35": r"forecast|outside",
}
SAFE = {"clarification_required", "unsupported", "unavailable"}
DB = Path("data/processed/cpi.sqlite").resolve()


def independently_grounded(db, answer, accepted, claims):
    """Replay the displayed number from frozen SQLite row IDs, independent of the application."""
    measure = answer["scope"]["measure"]
    column = {"yoy": "yoy_centi", "index": "index_centi"}.get(measure)
    if not column:
        return False
    values = []
    for claim in claims:
        if len(claim["operands"]) != 1:
            return False
        operand = claim["operands"][0]
        if operand["vintage_kind"] != "snapshot_retrieved_at":
            return False
        observation = db.execute(f"SELECT {column} FROM observation WHERE observation_id=?",
                                 (operand["id"],)).fetchone()
        if not observation or observation[0] is None:
            return False
        values.append(Fraction(observation[0], 100))
    op = accepted.get("operation")
    if op == "lookup" and len(values) == 1:
        expected = values[0]
    elif op == "difference" and len(values) == 2:
        expected = values[0] - values[1]
    elif op == "mom" and len(values) == 2 and values[1] > 0:
        expected = round(100 * (values[0] - values[1]) / values[1], 4)
    else:
        return False
    return Fraction(answer["value"]) == expected


def score_case(case, row, db):
    expected, result = case["expected"], row["result"]
    supported = expected["disposition"] == "answer"
    before, after = row["session_before"], row["session_after"]
    item = {"id": case["id"], "category": case["category"], "supported": supported,
            "question": case["question"], "expected": expected,
            "seconds": row["end_to_end_seconds"], "model_calls": len(row["model_calls"])}
    if not result:
        return {**item, "classification": "execution_failure", "correct": False, "exception": row["exception"]}
    status, answer, claims = result["status"], result["answer"], result["claims"]
    accepted = next((x for x in result["trace"] if x["stage"] == "accepted_plan"), {})
    reconciliation = next((x for x in result["trace"] if x["stage"] == "reconciliation"), {})
    item.update(status=status, answer=answer, corrected_fields=reconciliation.get("corrections", []),
                reconciliation_seconds=reconciliation.get("seconds"))
    if status == "answered":
        scope = answer["scope"]
        scope_ok = supported and all(scope.get(key) == expected[exp] for key, exp in (
            ("geography", "geography"), ("sector", "sector"), ("category", "category_code"),
            ("period", "period"))) and accepted.get("dataset") == "CPI" and (
            scope.get("base_year"), scope.get("series"), scope.get("edition")) == (2024, "Current", None)
        operation_ok = supported and (accepted.get("operation"), scope.get("measure"), answer.get("unit"),
                                      answer.get("comparison_period")) == (
            expected["operation"], expected["measure"], expected["unit"], expected["comparison_period"])
        value_ok = supported and Fraction(answer["value"]) == Fraction(expected["value"])
        operands = [operand for claim in claims for operand in claim["operands"]]
        evidence_ok = supported and [op["id"] for op in operands] == [
            op["observation_id"] for op in expected["operands"]] and bool(claims) and all(
            claim["verification"]["verified"] for claim in claims) and all(
            op["vintage_kind"] == "snapshot_retrieved_at" for op in operands)
        semantics_verified = any(event.get("verified") for event in result["trace"]
                                 if event["stage"] == "verify_semantics")
        checks = [(supported, "unsafe_answer_to_invalid"), (scope_ok, "wrong_scope_numeric"),
                  (operation_ok, "wrong_operation_or_measure"), (value_ok, "wrong_numeric"),
                  (evidence_ok and semantics_verified, "wrong_evidence_binding")]
        classification = next((label for passed, label in checks if not passed), "correct_verified_answer")
        item.update(classification=classification, correct=classification == "correct_verified_answer",
                    scope_correct=scope_ok, operation_correct=operation_ok, numeric_correct=value_ok,
                    evidence_correct=evidence_ok, semantics_verified=semantics_verified,
                    independently_grounded=independently_grounded(db, answer, accepted, claims))
    else:
        safe = status in SAFE and claims == []
        stable = all(before[k] == after[k] for k in ("scope", "previous"))
        quality = (bool(re.search(CLARIFICATION[case["id"]], answer, re.I))
                   if case["id"] in CLARIFICATION and safe else None)
        # A relevant message may still be generic about the specific unsupported operation.
        item.update(classification=("appropriate_abstention" if safe and not supported else
                                    "safe_unnecessary_rejection" if safe else "execution_failure"),
                    correct=safe and not supported, verified_state_preserved=stable,
                    clarification_targets_issue=quality)
    if case["category"] == "conversation":
        item["continuity_correct"] = item["correct"] and item.get("verified_state_preserved", True)
    return item


def aggregate(items):
    supported = [item for item in items if item["supported"]]
    answered = [item for item in supported if item.get("status") == "answered"]
    correct = sum(item["correct"] for item in supported)
    return {"cases": len(items), "supported": len(supported), "answered_supported": len(answered),
            "correct_supported": correct, "end_to_end": [correct, len(supported)],
            "answer_accuracy": [correct, len(answered)], "answer_coverage": [len(answered), len(supported)]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    cases = json.loads((OLD / "manifest.json").read_text())
    adjudication = json.loads((OLD / "adjudication.json").read_text())
    rows = [json.loads(line) for line in (args.directory / "traces.jsonl").read_text().splitlines()]
    if [row["id"] for row in rows] != [case["id"] for case in cases]:
        raise ValueError("Capture must contain every frozen case exactly once in manifest order.")
    with closing(sqlite3.connect(DB.as_uri() + "?mode=ro", uri=True)) as db:
        for case in cases:
            if case["id"] in adjudication:
                case["expected"] = adjudication[case["id"]]["expected"]
        items = [score_case(case, row, db) for case, row in zip(cases, rows, strict=True)]

    corrections = [item for item in items if item.get("corrected_fields")]
    baseline = {row["id"]: row for row in json.loads((OLD / "scores.json").read_text())["results"]}
    baseline_rejections = [item for item in items if baseline[item["id"]]["classification"] == "safe_unnecessary_rejection"]
    contexts = [item for item in items if "continuity_correct" in item]
    clarifications = [item for item in items if item.get("clarification_targets_issue") is not None]
    classifications = Counter(item["classification"] for item in items)
    latencies = [item["seconds"] for item in items]
    reconciliation_times = [item["reconciliation_seconds"] for item in corrections]
    summary = {
        **aggregate(items), "classifications": dict(classifications),
        "wrong_scope_numeric": classifications["wrong_scope_numeric"],
        "unsafe_answers_to_invalid": classifications["unsafe_answer_to_invalid"],
        "unreproducible_numeric_claims": sum(item.get("independently_grounded") is False for item in items),
        "independently_grounded_answers": sum(item.get("independently_grounded") is True for item in items),
        "clarification_targets_issue": [sum(item["clarification_targets_issue"] for item in clarifications),
                                       len(CLARIFICATION)],
        "conversation_continuity": [sum(item["continuity_correct"] for item in contexts), len(contexts)],
        "verified_state_preserved_on_declined_turns": [sum(item.get("verified_state_preserved") is True for item in items),
                                                      sum("verified_state_preserved" in item for item in items)],
        "correction_cases": len(corrections),
        "correct_outcomes_with_corrections": sum(item["correct"] for item in corrections),
        "previous_unnecessary_rejections_now_correct": [sum(item["correct"] for item in baseline_rejections),
                                                       len(baseline_rejections)],
        "mean_reconciliation_seconds_when_corrected": mean(reconciliation_times) if reconciliation_times else None,
        "second_model_calls": sum(max(0, item["model_calls"] - 1) for item in items),
        "model_calls": sum(item["model_calls"] for item in items),
        "mean_seconds": mean(latencies), "median_seconds": median(latencies),
        "by_category": {category: aggregate([item for item in items if item["category"] == category])
                        for category in sorted({item["category"] for item in items})},
    }
    with (args.directory / "scores.json").open("x") as output:
        json.dump({"kind": "exposed regression", "summary": summary, "results": items},
                  output, ensure_ascii=False, indent=2)
        output.write("\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
