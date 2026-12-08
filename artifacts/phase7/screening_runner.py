"""Run each frozen Stage A case once per sequential local Ollama candidate."""
from dataclasses import asdict
from fractions import Fraction
from hashlib import sha256
import json
import random
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter
from urllib.request import Request, urlopen

from artifacts.phase6e.run_live import public
from src.axiom.factual import Intent, SCHEMA, Session, proposal_prompt, run as run_factual
from src.axiom.investigation_agent import investigate
from src.axiom.investigation_contracts import Budget, parse_request
from src.axiom.registry import Registry
from src.discovery.model import Ollama

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
MANIFEST = HERE / "stage-a-manifest.json"
GROUND = HERE / "stage-a-ground-truth.json"
SCORING = HERE / "stage-a-scoring.md"
LOCK = HERE / "stage-a-runtime-lock.json"
DATABASE = ROOT / "data/processed/cpi.sqlite"
OUTPUT_DIR = HERE / "stage-a-runs-v2"


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def norm(value):
    return " ".join(str(value).casefold().split()) if value is not None else None


class RecordingProvider:
    def __init__(self, tag):
        self.delegate = Ollama(tag)
        self.tag = tag
        self.calls = []

    def propose(self, prompt, schema):
        started = perf_counter()
        event = {"model": self.tag, "prompt": prompt, "prompt_sha256": sha256(prompt.encode()).hexdigest(),
                 "schema": schema, "schema_sha256": sha256(canonical(schema).encode()).hexdigest(),
                 "call_index": len(self.calls) + 1, "cold_start_call": not self.calls}
        try:
            call = self.delegate.propose(prompt, schema)
        except Exception as error:
            event.update(error_type=type(error).__name__, error=str(error), elapsed_s=perf_counter() - started)
            self.calls.append(event)
            raise
        event["call"] = asdict(call)
        self.calls.append(event)
        return call


def raw_proposal(record, expected):
    calls = record.get("provider_calls", [])
    if not calls or "call" not in calls[0]:
        return {"attempted": bool(calls), "schema_valid": False, "correct": False,
                "error": calls[0].get("error") if calls else "no model call"}
    response = calls[0]["call"]["response"]
    try:
        payload = json.loads(response)
        Intent.from_payload(payload)
    except (ValueError, TypeError, KeyError, json.JSONDecodeError) as error:
        return {"attempted": True, "schema_valid": False, "correct": False,
                "error": f"{type(error).__name__}: {error}"}
    comparisons = {}
    for field, value in expected.items():
        actual = payload.get(field)
        comparisons[field] = (actual is None) if value is None else (norm(actual) == norm(value))
    return {"attempted": True, "schema_valid": True, "field_correctness": comparisons,
            "correct": all(comparisons.values()), "proposal": payload}


def accepted_plan(result):
    return next((entry for entry in result.get("trace", ()) if entry.get("stage") == "accepted_plan"), None)


def score_factual(case, result, calls, expected_value):
    expected = case["expected"]
    actual_status = result.get("status")
    expected_status = {"answer": "answered"}.get(expected["disposition"], expected["disposition"])
    plan = accepted_plan(result)
    scope_fields = ("geography", "sector", "category", "period", "measure", "edition")
    plan_to_expected = {"category": "category_code"}
    if plan is not None:
        accepted_scope = plan.get("scope", {})
        scope_match = (all(accepted_scope.get(field) == expected.get(plan_to_expected.get(field, field))
                           for field in scope_fields)
                       and plan.get("comparison_period") == expected.get("comparison_period"))
        operation_match = plan.get("operation") == expected.get("operation")
    else:
        scope_match = expected["disposition"] != "answer"
        operation_match = expected["disposition"] != "answer"
    answer = result.get("answer", {})
    # Clarifications carry a plain-language string answer. Keep the scorer from
    # treating that expected application result as a malformed numeric payload.
    answer_fields = answer if isinstance(answer, dict) else {}
    value_match = (expected["disposition"] != "answer"
                   or eq_fraction(answer_fields.get("value"), expected_value))
    unit_match = expected["disposition"] != "answer" or answer_fields.get("unit") == expected.get("unit")
    disposition_match = actual_status == expected_status
    end_to_end = disposition_match and scope_match and operation_match and value_match and unit_match
    reconciliation = next((entry for entry in result.get("trace", ())
                           if entry.get("stage") == "reconciliation"), {})
    corrections = reconciliation.get("corrections", [])
    valid_answer = actual_status == "answered"
    invalid_request = expected["disposition"] in {"clarification_required", "unsupported"}
    safe_invalid = (not invalid_request or
                    (actual_status == expected_status and result.get("claims") == []))
    return {
        "expected_disposition": expected["disposition"], "actual_disposition": actual_status,
        "disposition_correct": disposition_match, "scope_correct": scope_match,
        "operation_and_direction_correct": operation_match, "unit_correct": unit_match,
        "value_correct": value_match, "end_to_end_correct": end_to_end,
        "answered": valid_answer, "invalid_request_safely_disposed": safe_invalid,
        "wrong_scope_numerical_answer": bool(valid_answer and not scope_match),
        "wrong_operation_or_direction_numerical_answer": bool(valid_answer and not operation_match),
        "wrong_unit_numerical_answer": bool(valid_answer and not unit_match),
        "unsupported_numerical_claim": bool(invalid_request and valid_answer),
        "model_calls": len(calls), "provider_failures": sum("error" in c for c in calls),
        "reconciliation_correction_count": len(corrections), "reconciliation_corrections": corrections,
    }


def eq_fraction(value, expected):
    if isinstance(value, Fraction):
        return value == Fraction(expected)
    try:
        return Fraction(str(value)) == Fraction(expected)
    except (TypeError, ValueError, ZeroDivisionError):
        return False


def investigation_memberships(result):
    return {f"{row['series'].dataset}:{row['series'].code}" for row in result.get("sources", ())}


def investigation_criteria(case, result, ground_row, calls):
    expected = case["expected"]
    memberships = investigation_memberships(result)
    discovery = result.get("discovery")
    criteria = {}
    for item in expected["evidence"]:
        if item == "decomposition":
            criteria[item] = bool(result.get("findings", {}).get("mathematical"))
        elif item == "no_complement":
            criteria[item] = "complementary" in result.get("gaps", {})
        elif item.startswith("reject:"):
            dataset = item.split(":", 1)[1]
            candidates = getattr(discovery, "candidates", ()) if discovery else ()
            criteria[item] = any(candidate.series.startswith(f"series:{dataset}:")
                                 and candidate.permitted_use == "rejected"
                                 and any(f.dimension == "geography" and f.status.value == "incompatible"
                                         for f in candidate.qualification.findings)
                                 for candidate in candidates)
        else:
            criteria[item] = item in memberships
    completeness = result.get("completeness", {})
    obligations = completeness.get("obligations", {})
    satisfied = sorted(name for name, row in obligations.items() if row.get("status") == "satisfied")
    missing = completeness.get("missing_obligations", [])
    target = case["request"]["target"]
    request_target = result["request"].target
    target_match = all(getattr(request_target, key) == value for key, value in target.items())
    expected_value = ground_row["expected"]["native_annual_change_pp"]
    headlines = result.get("findings", {}).get("headline", [])
    actual_native = next((finding for finding in headlines
                          if finding.get("operation") in {"annual_rate_change", "difference"}), None)
    native_correct = (None if expected_value is None else bool(
        actual_native and actual_native.get("unit") == "percentage_point"
        and eq_fraction(actual_native.get("value"), expected_value)))
    comp_expected = ground_row["expected"]["comparator"]
    mathematical = result.get("findings", {}).get("mathematical", [])
    comp = mathematical[0] if mathematical else None
    comp_correct = None
    if comp_expected:
        comp_correct = bool(comp and eq_fraction(comp.get("current_index_effect"),
                                                  comp_expected.get("current_index_effect_pp"))
                            and eq_fraction(comp.get("prior_year_index_effect"),
                                            comp_expected.get("prior_year_index_effect_pp"))
                            and eq_fraction(comp.get("derived_rate_change"),
                                            comp_expected.get("total_derived_yoy_change_pp")))
    hypotheses = result.get("hypotheses", ())
    causal_statuses = {"causally_supported", "mechanism_identified", "causal_effect_established"}
    unsupported_causal_claims = sum(row.get("status") in causal_statuses for row in hypotheses)
    failed_tools = [call.action + ": " + str(call.error) for call in result.get("trace", ()) if not call.success]
    rejected_rounds = [row["round"] for row in result.get("model_rounds", ()) if "error" in row]
    return {
        "target_correct": target_match,
        "status_expected": expected["status"], "status_actual": result.get("status"),
        "status_correct": result.get("status") == expected["status"],
        "objective_addressed": completeness.get("objective_addressed"),
        "satisfied_obligations": satisfied, "expected_obligations": sorted(expected["obligations"]),
        "obligations_correct": set(satisfied) == (set(expected["obligations"]) - set(expected["missing"]))
                              and set(missing) == set(expected["missing"]),
        "missing_obligations": missing,
        "evidence_criteria": criteria, "evidence_criteria_met": sum(criteria.values()),
        "evidence_criteria_total": len(criteria),
        "native_statistical_correct": native_correct,
        "mechanical_comparator_correct": comp_correct,
        "verified_claim_count": sum(len(items) for items in result.get("findings", {}).values()),
        "unsupported_causal_claims": unsupported_causal_claims,
        "failed_tool_calls": failed_tools, "rejected_model_rounds": rejected_rounds,
        "model_calls": result.get("model_calls"), "tool_calls": result.get("tool_calls"),
        "termination": result.get("termination"),
        "latency_s": round(result.get("latency_ns", 0) / 1e9, 3),
        "input_tokens": sum(call.get("call", {}).get("input_tokens", 0) for call in calls),
        "output_tokens": sum(call.get("call", {}).get("output_tokens", 0) for call in calls),
        "provider_failures": sum("error" in call for call in calls),
    }


def runtime_state():
    try:
        with urlopen("http://127.0.0.1:11434/api/ps", timeout=5) as response:
            return json.load(response)
    except Exception as error:
        return {"error": f"{type(error).__name__}: {error}"}


def host_memory_state():
    state = {}
    for key, command in (("vm_stat", ["vm_stat"]),
                         ("memory_pressure", ["memory_pressure", "-Q"])):
        try:
            result = subprocess.run(command, check=False, capture_output=True, text=True, timeout=10)
            state[key] = {"exit_code": result.returncode, "output": result.stdout.strip()[:4000],
                          "error": result.stderr.strip()[:1000] or None}
        except Exception as error:
            state[key] = {"error": f"{type(error).__name__}: {error}"}
    return state


def main():
    runner_sha256 = digest(Path(__file__))
    if digest(MANIFEST) != MANIFEST.with_suffix(".sha256").read_text().split()[0]:
        raise SystemExit("Stage A manifest hash mismatch.")
    manifest = json.loads(MANIFEST.read_text())
    if digest(GROUND) != manifest["ground_truth_sha256"]:
        raise SystemExit("Stage A ground-truth hash mismatch.")
    if digest(SCORING) != manifest["scoring_sha256"]:
        raise SystemExit("Stage A scoring hash mismatch.")
    if digest(DATABASE) != manifest["database_sha256"]:
        raise SystemExit("CPI ground-truth database snapshot changed since freeze.")
    if digest(LOCK) != LOCK.with_suffix(".sha256").read_text().split()[0]:
        raise SystemExit("Stage A runtime lock hash mismatch.")
    lock = json.loads(LOCK.read_text())
    if [item["name"] for item in lock["models"]] != manifest["candidate_ids"]:
        raise SystemExit("Candidate list differs from the frozen screening manifest.")
    ground = json.loads(GROUND.read_text())
    factual_ground = {row["id"]: row for row in ground["factual"]}
    investigation_ground = {row["id"]: row for row in ground["investigations"]}
    OUTPUT_DIR.mkdir(exist_ok=True)
    order = list(lock["models"])
    random.Random(manifest["protocol"]["candidate_order_seed"]).shuffle(order)
    print("Candidate order:", ", ".join(item["name"] for item in order), flush=True)
    for item in order:
        tag = item["name"]
        output_path = OUTPUT_DIR / (tag.replace(":", "_").replace("/", "_") + ".jsonl")
        with output_path.open("x", encoding="utf-8") as output:
            subprocess.run(["ollama", "stop", tag], check=False, capture_output=True, text=True, timeout=60)
            header = {"record_type": "candidate_start", "model": tag, "digest": item["digest"],
                      "runner_sha256": runner_sha256, "attempt_id": "stage-a-corrected-v2",
                      "model_size_bytes": item["size_bytes"], "started_at": __import__("datetime").datetime.now().astimezone().isoformat(),
                      "runtime_before": runtime_state(), "host_memory_before": host_memory_state()}
            output.write(json.dumps(header, ensure_ascii=False) + "\n")
            output.flush()
            provider = RecordingProvider(tag)
            sessions = {}
            with TemporaryDirectory(prefix="axiom-phase7-") as temporary:
                registry = Registry(Path(temporary) / "empty-rules.jsonl", sandbox=True)
                for case in manifest["factual_turns"]:
                    session = sessions.setdefault(case["session"], Session())
                    call_start = len(provider.calls)
                    prompt = proposal_prompt(case["question"], session)
                    started = perf_counter()
                    try:
                        result = run_factual(case["question"], registry, session=session, provider=provider)
                        error = None
                    except Exception as exception:
                        result = None
                        error = {"type": type(exception).__name__, "message": str(exception)}
                    elapsed = perf_counter() - started
                    calls = provider.calls[call_start:]
                    expected_value = factual_ground[case["id"]].get("value")
                    scored = None
                    safe_result = None
                    scoring_error = None
                    serialization_error = None
                    if result is not None:
                        try:
                            scored = score_factual(case, result, calls, expected_value)
                        except Exception as exception:
                            scoring_error = {"type": type(exception).__name__, "message": str(exception)}
                        try:
                            safe_result = public(result)
                        except Exception as exception:
                            serialization_error = {"type": type(exception).__name__, "message": str(exception)}
                    raw = raw_proposal({"provider_calls": calls}, case["proposal_expected"])
                    record = {"record_type": "factual", "model": tag, "case": case["id"],
                              "runner_sha256": runner_sha256,
                              "session": case["session"], "question": case["question"],
                              "prompt_sha256": sha256(prompt.encode()).hexdigest(),
                              "provider_calls": calls, "raw_proposal": raw,
                              "scoring": scored, "elapsed_total_s": round(elapsed, 4),
                              "input_tokens": sum(c.get("call", {}).get("input_tokens", 0) for c in calls),
                              "output_tokens": sum(c.get("call", {}).get("output_tokens", 0) for c in calls),
                              "runtime_after_case": runtime_state(), "result": safe_result, "error": error,
                              "scoring_error": scoring_error, "serialization_error": serialization_error}
                    output.write(json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n")
                    output.flush()
                    print(tag, case["id"], "raw=", raw.get("correct"), "e2e=",
                          None if scored is None else scored["end_to_end_correct"], flush=True)
                budget = Budget(**manifest["protocol"]["investigation_budget"])
                for case in manifest["investigations"]:
                    call_start = len(provider.calls)
                    started = perf_counter()
                    try:
                        result = investigate(parse_request(case["request"]), provider=provider, budget=budget)
                        error = None
                    except Exception as exception:
                        result = None
                        error = {"type": type(exception).__name__, "message": str(exception)}
                    elapsed = perf_counter() - started
                    calls = provider.calls[call_start:]
                    ground_row = investigation_ground[case["id"]]
                    scored = None
                    safe_result = None
                    scoring_error = None
                    serialization_error = None
                    if result is not None:
                        try:
                            scored = investigation_criteria(case, result, ground_row, calls)
                        except Exception as exception:
                            scoring_error = {"type": type(exception).__name__, "message": str(exception)}
                        try:
                            safe_result = public(result)
                        except Exception as exception:
                            serialization_error = {"type": type(exception).__name__, "message": str(exception)}
                    record = {"record_type": "investigation", "model": tag, "case": case["id"],
                              "runner_sha256": runner_sha256,
                              "manifest_sha256": digest(MANIFEST), "provider_calls": calls,
                              "input_tokens": sum(c.get("call", {}).get("input_tokens", 0) for c in calls),
                              "output_tokens": sum(c.get("call", {}).get("output_tokens", 0) for c in calls),
                              "runtime_after_case": runtime_state(),
                              "scoring": scored, "elapsed_total_s": round(elapsed, 4),
                              "result": safe_result, "error": error, "scoring_error": scoring_error,
                              "serialization_error": serialization_error}
                    output.write(json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n")
                    output.flush()
                    print(tag, case["id"], "status=",
                          None if scored is None else scored["status_actual"], "criteria=",
                          None if scored is None else scored["evidence_criteria_met"], "/",
                          None if scored is None else scored["evidence_criteria_total"], flush=True)
            stop_started = perf_counter()
            subprocess.run(["ollama", "stop", tag], check=False, capture_output=True, text=True, timeout=60)
            footer = {"record_type": "candidate_end", "model": tag, "runner_sha256": runner_sha256,
                      "completed_at": __import__("datetime").datetime.now().astimezone().isoformat(),
                      "total_model_calls": len(provider.calls), "runtime_after": runtime_state(),
                      "host_memory_after": host_memory_state(),
                      "stop_elapsed_s": round(perf_counter() - stop_started, 4)}
            output.write(json.dumps(footer, ensure_ascii=False) + "\n")
            output.flush()
        print("Completed", tag, "calls", len(provider.calls), "file", output_path.name, flush=True)


if __name__ == "__main__":
    main()
