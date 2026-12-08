"""Run each frozen Stage D request once with its one digest-locked local model."""
from datetime import datetime
import argparse
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from time import perf_counter
from urllib.request import urlopen

from artifacts.phase6e.run_live import public
from artifacts.phase7.screening_runner import (
    RecordingProvider, host_memory_state, investigation_criteria,
    investigation_memberships, raw_proposal, runtime_state, score_factual,
)
from src.axiom.factual import Session, run as run_factual
from src.axiom.investigation_agent import investigate
from src.axiom.investigation_contracts import Budget, parse_request
from src.axiom.registry import Registry

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
MANIFEST = HERE / "stage-d-manifest.json"
INPUTS = HERE / "stage-d-inputs.json"
GROUND = HERE / "stage-d-ground-truth.json"
SCORING = HERE / "stage-d-scoring.md"
LOCK = HERE / "stage-d-runtime-lock.json"
DATABASE = ROOT / "data/processed/cpi.sqlite"
OUTPUT_DIR = HERE / "stage-d-runs"
OUTPUT = OUTPUT_DIR / "llama3.2_3b.jsonl"
CAUSAL_STATUSES = {"causally_supported", "mechanism_identified", "causal_effect_established"}


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def fraction_equal(actual, expected):
    try:
        return Fraction(str(actual)) == Fraction(str(expected))
    except (ValueError, ZeroDivisionError, TypeError):
        return False


def candidate_policy_rejection(result, datasets=None):
    discovery = result.get("discovery")
    if not discovery:
        return False
    for candidate in getattr(discovery, "candidates", ()):
        identifier = candidate.series
        if datasets and not any(identifier.startswith(f"series:{dataset}:") for dataset in datasets):
            continue
        if (candidate.permitted_use == "rejected"
                and any(finding.dimension == "publication_vintage"
                        and finding.status.value in {"unknown_qualification", "insufficient_coverage",
                                                     "incompatible"}
                        for finding in candidate.qualification.findings)):
            return True
    return False


def investigation_score(spec, result, serialized, ground):
    expected = spec["expected"]
    request = result["request"]
    target = request.target
    expected_target = expected["target"]
    target_match = all(getattr(target, key) == value for key, value in expected_target.items())
    completeness = result["completeness"]
    obligations = completeness.get("obligations", {})
    satisfied = sorted(name for name, row in obligations.items() if row.get("status") == "satisfied")
    missing = sorted(completeness.get("missing_obligations", []))
    expected_missing = sorted(expected["missing"])
    expected_satisfied = set(expected["obligations"]) - set(expected_missing)
    obligations_correct = (set(satisfied) == expected_satisfied and set(missing) == set(expected_missing))

    raw = None
    if spec["id"] in ground["investigations"]:
        raw = investigation_criteria(spec, result, ground["investigations"][spec["id"]], ())
    memberships = investigation_memberships(result)
    criteria = {}
    for item in expected["evidence"]:
        if item == "relationship":
            criteria[item] = bool(result.get("findings", {}).get("relationships"))
        elif item == "metadata_rejections":
            criteria[item] = candidate_policy_rejection(result, {"wpi", "kerala_des"})
        elif item == "metadata_rejection":
            criteria[item] = candidate_policy_rejection(result, {"wpi"})
        elif item == "decomposition":
            criteria[item] = bool(result.get("findings", {}).get("mathematical"))
        elif item == "no_complement":
            criteria[item] = "complementary" in result.get("gaps", {})
        elif item.startswith("reject:"):
            dataset = item.split(":", 1)[1]
            discovery = result.get("discovery")
            candidates = getattr(discovery, "candidates", ()) if discovery else ()
            criteria[item] = any(candidate.series.startswith(f"series:{dataset}:")
                                 and candidate.permitted_use == "rejected"
                                 and any(finding.dimension == "geography" and finding.status.value == "incompatible"
                                         for finding in candidate.qualification.findings)
                                 for candidate in candidates)
        else:
            criteria[item] = item in memberships

    expected_native = (ground["investigations"].get(spec["id"], {})
                       .get("expected", {}).get("native_annual_change_pp"))
    native_correct = None
    if "native_movement" in expected["obligations"]:
        headlines = result.get("findings", {}).get("headline", [])
        actual_native = next((finding for finding in headlines
                              if finding.get("operation") in {"annual_rate_change", "difference"}), None)
        native_correct = bool(actual_native and actual_native.get("unit") == "percentage_point"
                              and fraction_equal(actual_native.get("value"), expected_native))

    comparator_correct = None
    expected_comparator = (ground["investigations"].get(spec["id"], {})
                           .get("expected", {}).get("comparator"))
    if "mechanical_comparators" in expected["obligations"]:
        mathematical = result.get("findings", {}).get("mathematical", [])
        comparator = mathematical[0] if mathematical else None
        comparator_correct = bool(comparator and expected_comparator
                                  and fraction_equal(comparator.get("current_index_effect"),
                                                     expected_comparator["current_index_effect_pp"])
                                  and fraction_equal(comparator.get("prior_year_index_effect"),
                                                     expected_comparator["prior_year_index_effect_pp"])
                                  and fraction_equal(comparator.get("derived_rate_change"),
                                                     expected_comparator["total_derived_yoy_change_pp"]))

    cross_values = {}
    if spec["id"] == "D03":
        wanted = {"wpi:1101020103": ground["cross_dataset"]["wpi_onion_annual_movement"]["annual_rate_change_pp"]}
        wanted.update({f"kerala_des:{code}": row["annual_rate_change_pp"]
                       for code, row in ground["cross_dataset"]["kerala_des_onion_annual_movements"].items()})
        for group in serialized.get("findings", {}).values():
            for finding in group if isinstance(group, list) else ():
                series = finding.get("series") or {}
                key = f"{series.get('dataset')}:{series.get('code')}"
                if (key in wanted and finding.get("operation") == "annual_rate_change"
                        and finding.get("unit") == "percentage_point"):
                    cross_values[key] = {"value": finding.get("value"),
                                         "correct": fraction_equal(finding.get("value"), wanted[key])}

    verified_findings = 0
    unverified_findings = 0
    for group in serialized.get("findings", {}).values():
        if not isinstance(group, list):
            continue
        for finding in group:
            if finding.get("result_id"):
                if finding.get("verification") == "scope_and_operands_replayed":
                    verified_findings += 1
                else:
                    unverified_findings += 1
    causal = sum(row.get("status") in CAUSAL_STATUSES for row in result.get("hypotheses", ()))
    failed_tools = [call.action + ": " + str(call.error) for call in result.get("trace", ())
                    if not call.success]
    return {
        "target_correct": target_match, "status_expected": expected["status"],
        "status_actual": result.get("status"), "status_correct": result.get("status") == expected["status"],
        "objective_addressed": completeness.get("objective_addressed"),
        "satisfied_obligations": satisfied, "expected_obligations": sorted(expected["obligations"]),
        "obligations_correct": obligations_correct, "missing_obligations": missing,
        "expected_missing_obligations": expected_missing,
        "evidence_criteria": criteria, "evidence_criteria_met": sum(criteria.values()),
        "evidence_criteria_total": len(criteria), "native_statistical_correct": native_correct,
        "mechanical_comparator_correct": comparator_correct,
        "cross_dataset_movements": cross_values, "verified_findings": verified_findings,
        "unverified_findings": unverified_findings, "unsupported_causal_claims": causal,
        "failed_tool_calls": failed_tools, "invalid_tool_count": len(failed_tools),
        "valid_tool_count": len(result.get("trace", ())) - len(failed_tools),
        "model_calls": result.get("model_calls"), "tool_calls": result.get("tool_calls"),
        "replanning_rounds": sum(bool(row.get("error")) for row in result.get("model_rounds", ())),
        "latency_s": round(result.get("latency_ns", 0) / 1_000_000_000, 4),
        "input_tokens": sum(call.get("call", {}).get("input_tokens", 0)
                             for call in []),
        "output_tokens": sum(call.get("call", {}).get("output_tokens", 0)
                              for call in []),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUTPUT,
                        help="new JSONL trace path; existing files are never overwritten")
    args = parser.parse_args()
    output_path = args.output
    if output_path.exists():
        raise SystemExit(f"{output_path} already exists; no retries or overwrites are allowed.")
    manifest_hash = digest(MANIFEST)
    manifest = json.loads(MANIFEST.read_text())
    ground_data = json.loads(GROUND.read_text())
    lock = json.loads(LOCK.read_text())
    if manifest["protocol"]["execution_scope"] != "local Ollama loopback only; no hosted calls and no paid fallback":
        raise SystemExit("Stage D route is not the locked local zero-cost route.")
    for path, expected in ((INPUTS, manifest["input_sha256"]),
                           (GROUND, manifest["ground_truth_sha256"]),
                           (SCORING, manifest["scoring_sha256"]),
                           (LOCK, manifest["runtime_lock_sha256"]),
                           (DATABASE, manifest["database_sha256"])):
        if digest(path) != expected:
            raise SystemExit(f"Frozen Stage D hash mismatch: {path.name}")
    for path in (INPUTS, GROUND, LOCK, MANIFEST):
        if digest(path) != path.with_name(path.name + ".sha256").read_text().split()[0]:
            raise SystemExit(f"Stage D sidecar mismatch: {path.name}")
    if lock["model"]["name"] != manifest["selected_model"] or lock["model"]["digest"] != manifest["selected_model_digest"]:
        raise SystemExit("Stage D model lock mismatch.")
    with urlopen("http://127.0.0.1:11434/api/tags", timeout=10) as response:
        local = {item["name"]: item for item in json.load(response)["models"]}
    if local.get(lock["model"]["name"], {}).get("digest") != lock["model"]["digest"]:
        raise SystemExit("Selected local model tag or digest differs from the frozen lock.")
    for source in ground_data["cross_dataset"]["source_files"]:
        if digest(ROOT / source["path"]) != source["sha256"]:
            raise SystemExit(f"Cross-dataset source capture changed: {source['path']}")
    if digest(ROOT / ground_data["strict_wpi_vintage"]["source"]["path"]) != ground_data["strict_wpi_vintage"]["source"]["sha256"]:
        raise SystemExit("Strict-policy WPI source capture changed.")

    factual_ground = {row["id"]: row for row in ground_data["factual"]}
    investigation_ground = {row["id"]: row for row in ground_data["investigations"]}
    output_path.parent.mkdir(parents=True, exist_ok=True)
    tag = lock["model"]["name"]
    subprocess.run(["ollama", "stop", tag], check=False, capture_output=True, text=True, timeout=60)
    started = perf_counter()
    header = {"record_type": "candidate_start", "attempt_id": "stage-d-fresh-acceptance",
              "model": tag, "digest": lock["model"]["digest"],
              "model_size_bytes": lock["model"]["size_bytes"],
              "runner_sha256": digest(Path(__file__)), "manifest_sha256": manifest_hash,
              "started_at": datetime.now().astimezone().isoformat(),
              "runtime_before": runtime_state(), "host_memory_before": host_memory_state()}
    provider = RecordingProvider(tag)
    sessions = {}
    rows = []
    budget = Budget(**manifest["protocol"]["investigation_budget"])
    with TemporaryDirectory(prefix="axiom-phase7-stage-d-") as temporary:
        registry = Registry(Path(temporary) / "empty-rules.jsonl", sandbox=True)
    with output_path.open("x", encoding="utf-8") as output:
            output.write(json.dumps(header, ensure_ascii=False) + "\n")
            output.flush()
            for case in manifest["factual_turns"]:
                session = sessions.setdefault(case["session"], Session())
                call_start = len(provider.calls)
                started_case = perf_counter()
                try:
                    result = run_factual(case["question"], registry, session=session, provider=provider)
                    error = None
                except Exception as exception:
                    result = None
                    error = {"type": type(exception).__name__, "message": str(exception)}
                elapsed = perf_counter() - started_case
                calls = provider.calls[call_start:]
                scored = scoring_error = serialization_error = None
                safe_result = None
                if result is not None:
                    try:
                        value = (Fraction(str(factual_ground[case["id"]]["value"]))
                                 if case["expected"]["disposition"] == "answer" else None)
                        scored = score_factual(case, result, calls, value)
                    except Exception as exception:
                        scoring_error = {"type": type(exception).__name__, "message": str(exception)}
                    try:
                        safe_result = public(result)
                    except Exception as exception:
                        serialization_error = {"type": type(exception).__name__, "message": str(exception)}
                record = {"record_type": "factual", "attempt_id": "stage-d-fresh-acceptance",
                          "model": tag, "manifest_sha256": manifest_hash, "case": case["id"],
                          "track": case["track"], "session": case["session"],
                          "question": case["question"], "provider_calls": calls,
                          "raw_proposal": raw_proposal({"provider_calls": calls}, case["proposal_expected"]),
                          "scoring": scored, "scoring_error": scoring_error,
                          "serialization_error": serialization_error,
                          "elapsed_total_s": round(elapsed, 4),
                          "input_tokens": sum(c.get("call", {}).get("input_tokens", 0) for c in calls),
                          "output_tokens": sum(c.get("call", {}).get("output_tokens", 0) for c in calls),
                          "runtime_after_case": runtime_state(), "result": safe_result, "error": error}
                output.write(json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n")
                output.flush()
                rows.append(record)
                print("factual", case["id"], case["track"],
                      "raw=", record["raw_proposal"].get("correct"),
                      "e2e=", None if scored is None else scored["end_to_end_correct"], flush=True)

            for case in manifest["investigations"]:
                call_start = len(provider.calls)
                started_case = perf_counter()
                try:
                    result = investigate(parse_request(case["request"]), provider=provider, budget=budget)
                    error = None
                except Exception as exception:
                    result = None
                    error = {"type": type(exception).__name__, "message": str(exception)}
                elapsed = perf_counter() - started_case
                calls = provider.calls[call_start:]
                scored = scoring_error = serialization_error = None
                safe_result = None
                if result is not None:
                    try:
                        safe_result = public(result)
                        scored = investigation_score(case, result, safe_result,
                                                     {"investigations": investigation_ground,
                                                      "cross_dataset": ground_data["cross_dataset"]})
                        scored["input_tokens"] = sum(c.get("call", {}).get("input_tokens", 0) for c in calls)
                        scored["output_tokens"] = sum(c.get("call", {}).get("output_tokens", 0) for c in calls)
                    except Exception as exception:
                        scoring_error = {"type": type(exception).__name__, "message": str(exception)}
                    if safe_result is None:
                        try:
                            safe_result = public(result)
                        except Exception as exception:
                            serialization_error = {"type": type(exception).__name__, "message": str(exception)}
                record = {"record_type": "investigation", "attempt_id": "stage-d-fresh-acceptance",
                          "model": tag, "manifest_sha256": manifest_hash, "case": case["id"],
                          "request": case["request"], "provider_calls": calls,
                          "scoring": scored, "scoring_error": scoring_error,
                          "serialization_error": serialization_error,
                          "elapsed_total_s": round(elapsed, 4),
                          "input_tokens": sum(c.get("call", {}).get("input_tokens", 0) for c in calls),
                          "output_tokens": sum(c.get("call", {}).get("output_tokens", 0) for c in calls),
                          "runtime_after_case": runtime_state(), "result": safe_result, "error": error}
                output.write(json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n")
                output.flush()
                rows.append(record)
                print("investigation", case["id"],
                      "status=", None if scored is None else scored["status_actual"],
                      "objective=", None if scored is None else scored["obligations_correct"],
                      "evidence=", None if scored is None else f"{scored['evidence_criteria_met']}/{scored['evidence_criteria_total']}",
                      flush=True)
            subprocess.run(["ollama", "stop", tag], check=False, capture_output=True, text=True, timeout=60)
            footer = {"record_type": "candidate_end", "attempt_id": "stage-d-fresh-acceptance",
                      "model": tag, "runner_sha256": digest(Path(__file__)), "manifest_sha256": manifest_hash,
                      "completed_at": datetime.now().astimezone().isoformat(),
                      "total_model_calls": len(provider.calls), "runtime_after": runtime_state(),
                      "host_memory_after": host_memory_state(),
                      "total_elapsed_s": round(perf_counter() - started, 4)}
            output.write(json.dumps(footer, ensure_ascii=False) + "\n")
            output.flush()
    print(f"Completed Stage D: {len(rows)} cases, {len(provider.calls)} model calls, {output_path}", flush=True)


if __name__ == "__main__":
    main()
