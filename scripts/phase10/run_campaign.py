"""Privacy-gated, zero-retry Phase 10 campaign runner for Groq Free inference."""
from contextlib import contextmanager
from datetime import datetime, timezone
import fcntl
import json
import os
from pathlib import Path
import stat
import time
import uuid

from src.axiom.groq_provider import (
    API_URL, INPUT_UPPER_BOUND_TOKENS, MODEL_ID, REASONING_EFFORT, SEED, STAGE_COMPLETION_TOKENS,
    TEMPERATURE, GroqCloudProvider, build_request_body, curl_exchange, _canonical_json,
)
from src.axiom.semantic_compiler import (
    CASE_QUESTIONS, SemanticCompilerRun, build_candidate_frame, case_freeze_payload,
    compact_counterexample_result, compact_inspection_result,
    compact_native_series_result, evidence_request_schema, selection_schema, verdict_schema,
)
from src.axiom.semantic_store import STORE
from scripts.phase10.attempt_ledger import snapshot as attempt_snapshot
from scripts.phase10.prepare import (
    FREEZE_ROOT, PHASE10_STORE, PUBLIC_EVIDENCE, ROOT, _assert_model_safe_freeze,
    _private_directory,
)


KEY_FILE = Path.home() / ".config" / "axiom" / "groq.key"
ACCESS_LOG = ROOT / "artifacts" / "phase10" / "model_access_checks.jsonl"
RESULT_LOG = ROOT / "artifacts" / "phase10" / "campaign_results.jsonl"
CAMPAIGN_ROOT = ROOT / ".axiom" / "phase10" / "campaigns"
LOCK_PATH = ROOT / ".axiom" / "phase10" / ".campaign.lock"
OWNER_CONFIRMATION_COMMIT = "5883be3af7bdc16cce8388336f18da096d7e64ff"


def _utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _read_api_key(path=KEY_FILE):
    path = Path(path)
    if path.is_symlink() or not path.is_file():
        raise RuntimeError("The owner-controlled Groq key file is unavailable or is a symlink.")
    info = path.stat()
    if info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o600:
        raise RuntimeError("The Groq key file owner or permissions do not meet the private-key gate.")
    value = path.read_text(encoding="utf-8").strip()
    if not value or "\n" in value or "\r" in value:
        raise RuntimeError("The Groq key file has an invalid single-line format.")
    return value


def _append_jsonl(path, record):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = (json.dumps(record, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n")
    descriptor = os.open(path, os.O_CREAT | os.O_WRONLY | os.O_APPEND, 0o644)
    try:
        os.write(descriptor, data.encode("utf-8"))
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def check_model_access(*, key_file=KEY_FILE):
    """Check account model access with a GET only; never print or persist its response body."""
    api_key = _read_api_key(key_file)
    status, headers, raw_body = curl_exchange(
        API_URL.rsplit("/chat/completions", 1)[0] + "/models",
        api_key, method="GET", timeout=20,
    )
    if not 200 <= status < 300:
        raise RuntimeError(f"Groq model-access check failed with HTTP {status}.")
    try:
        payload = json.loads(raw_body)
    except (TypeError, json.JSONDecodeError):
        raise RuntimeError("Groq model-access check returned malformed JSON.") from None
    available = any(item.get("id") == MODEL_ID for item in payload.get("data", ())
                    if isinstance(item, dict))
    if not available:
        raise RuntimeError("The authorized GPT-OSS-120B model is not present in the account model list.")
    record = {
        "checked_at_utc": _utc_now(),
        "endpoint": "https://api.groq.com/openai/v1/models",
        "http_status": status,
        "model_id": MODEL_ID,
        "model_available": True,
        "transport": "native curl",
        "credential_value_or_auth_header_recorded": False,
        "request_body_or_response_body_recorded": False,
        "key_file_mode_octal": "0600",
        "account_owner_confirmations": {
            "plan": "Free",
            "no_paid_billing_or_credits": True,
            "global_zdr_enabled": True,
            "source": "owner confirmation recorded in prior hosted qualification and reaffirmed by the current zero-spend execution brief",
            "prior_confirmation_commit": OWNER_CONFIRMATION_COMMIT,
        },
        "usage_scope": "GET /models only; no inference tokens consumed",
    }
    _append_jsonl(ACCESS_LOG, record)
    return record


def _safe_case_view(case):
    return {
        "question": case["question"],
        "candidate_menu": [{key: item[key] for key in (
            "candidate_id", "common_terms", "source_pair", "left", "right",
        )} for item in case["candidate_menu"]],
    }


def verify_frozen_case(case_id, *, store=PHASE10_STORE, freeze_root=FREEZE_ROOT):
    if case_id not in CASE_QUESTIONS:
        raise ValueError("Only the two frozen primary cases are eligible for this campaign.")
    public_evidence = json.loads(Path(PUBLIC_EVIDENCE).read_text(encoding="utf-8"))
    if not {"open", "boundary"} <= set(public_evidence.get("cases", {})):
        raise RuntimeError("The full two-case candidate frame has not been frozen.")
    freeze_path = Path(freeze_root) / f"{case_id}.json"
    if not freeze_path.is_file():
        raise FileNotFoundError("The frozen public case menu is missing.")
    frozen = json.loads(freeze_path.read_text(encoding="utf-8"))
    if frozen.get("case_id") != case_id or not frozen.get("created_at_utc"):
        raise RuntimeError("Frozen case identity or creation receipt is invalid.")
    if Path(store).resolve() == Path(STORE).resolve():
        raise RuntimeError("Hosted inference must use the isolated Phase 10 store, never the authoritative store.")
    case = build_candidate_frame(case_id, projection_id=None, path=store)
    _assert_model_safe_freeze(_safe_case_view(case))
    frozen_payload = dict(frozen)
    frozen_payload.pop("created_at_utc", None)
    frozen_canonical = json.dumps(frozen_payload, ensure_ascii=False, sort_keys=True,
                                  separators=(",", ":"))
    rebuilt_canonical = json.dumps(case_freeze_payload(case), ensure_ascii=False,
                                   sort_keys=True, separators=(",", ":"))
    if frozen_canonical != rebuilt_canonical:
        raise RuntimeError("The current candidate menu differs from its pre-inference freeze.")
    return case


def _collect_evidence_ids(value):
    if isinstance(value, dict):
        found = [value["evidence_id"]] if isinstance(value.get("evidence_id"), str) else []
        for child in value.values():
            found.extend(_collect_evidence_ids(child))
        return found
    if isinstance(value, (tuple, list)):
        return [evidence_id for child in value for evidence_id in _collect_evidence_ids(child)]
    return []


def validate_request_budgets(case, *, store=PHASE10_STORE):
    """Dry-run every candidate and bounded retrieval facet; no provider calls are made."""
    runner = SemanticCompilerRun(None, case, path=store)
    maximum = {"serialized_body_utf8_bytes": 0, "total_reserved_tokens": 0,
               "input_token_upper_bound": 0, "requests_checked": 0}

    def check(prompt, schema, stage):
        prompt += (
            "\nReturn exactly one JSON object matching this application action schema. "
            "JSON Object Mode checks JSON syntax only.\nApplication action schema: "
            + _canonical_json(schema)
        )
        body = {
            "model": MODEL_ID,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": TEMPERATURE,
            "seed": SEED,
            "reasoning_effort": REASONING_EFFORT,
            "include_reasoning": False,
            "max_completion_tokens": STAGE_COMPLETION_TOKENS[stage],
            "stream": False,
            "response_format": {"type": "json_object"},
        }
        body_bytes = len(_canonical_json(body).encode("utf-8"))
        try:
            _, budget, _ = build_request_body(
                prompt.removesuffix(
                    "\nReturn exactly one JSON object matching this application action schema. "
                    "JSON Object Mode checks JSON syntax only.\nApplication action schema: "
                    + _canonical_json(schema)
                ), schema, stage=stage, response_mode="json_object",
            )
        except ValueError as error:
            raise ValueError(
                f"Offline {stage} request-budget check failed ({body_bytes} serialized bytes): {error}"
            ) from error
        maximum["requests_checked"] += 1
        for key in ("serialized_body_utf8_bytes", "total_reserved_tokens",
                    "input_token_upper_bound"):
            maximum[key] = max(maximum[key], budget[key])

    check(runner._selection_prompt(),
          selection_schema([item["candidate_id"] for item in case["candidate_menu"]]),
          "compiler_selection")
    for selected in case["candidate_menu"]:
        selection = {
            "action": "select", "candidate_id": selected["candidate_id"],
            "reason": "Budget-only fixture, no model result.",
            "analyst_objective": "Measure the bounded source evidence prompt.",
        }
        check(runner._evidence_prompt(selection), evidence_request_schema((
            selected["left"]["term_handle"], selected["right"]["term_handle"],
        )), "compiler_evidence")

        endpoints = (selected["left"], selected["right"])
        endpoint_ids = tuple(
            runner.tools.resolve_term_handle(endpoint["term_handle"])
            for endpoint in endpoints
        )
        facets = ("native_series", "publisher_hierarchy", "scope_counterexample")
        for facet in facets:
            for counterexample_handle in (endpoint["term_handle"] for endpoint in endpoints):
                runner.endpoint_evidence.clear()
                for endpoint in endpoints:
                    runner.endpoint_evidence[
                        runner.tools.resolve_term_handle(endpoint["term_handle"])
                    ].update(runner.tools._reverse["evidence"][item["evidence_handle"]]
                             for item in endpoint["source_evidence"])
                acquired = {}
                request = {
                    "action": "inspect", "facet": facet,
                    "term_handle": counterexample_handle,
                    "counterexample_facet": "geography",
                    "reason": "Bounded offline token preflight.",
                }
                if facet == "native_series":
                    available = True
                    for endpoint in endpoints:
                        raw = runner.tools.list_bindings(
                            runner.tools.resolve_term_handle(endpoint["term_handle"]),
                            limit=4, offset=0,
                        )
                        if not raw.get("series"):
                            available = False
                            break
                        endpoint_id = runner.tools.resolve_term_handle(endpoint["term_handle"])
                        runner.endpoint_evidence[endpoint_id].update(_collect_evidence_ids(raw))
                        acquired[endpoint["term_handle"]] = compact_native_series_result(
                            runner.tools, raw,
                        )
                    if not available:
                        continue
                else:
                    inspected = {}
                    for endpoint in endpoints:
                        raw = runner.tools.inspect_term(
                            runner.tools.resolve_term_handle(endpoint["term_handle"])
                        )
                        endpoint_id = runner.tools.resolve_term_handle(endpoint["term_handle"])
                        runner.endpoint_evidence[endpoint_id].update(_collect_evidence_ids(raw))
                        inspected[endpoint["term_handle"]] = compact_inspection_result(
                            runner.tools, raw,
                        )
                    acquired = {"verified_endpoints": inspected}
                    if facet == "scope_counterexample":
                        raw = runner.tools.find_counterexample(
                            runner.tools.resolve_term_handle(counterexample_handle),
                            "geography", limit=1,
                        )
                        if "error" in raw:
                            continue
                        target_id = runner.tools.resolve_term_handle(counterexample_handle)
                        runner.endpoint_evidence[target_id].update(_collect_evidence_ids(raw))
                        acquired["counterexample"] = compact_counterexample_result(
                            runner.tools, raw,
                        )

                selected_evidence = set().union(*(
                    runner.endpoint_evidence[item] for item in endpoint_ids
                ))
                handles = tuple(
                    handle for handle in runner.tools.known_handles("evidence")
                    if runner.tools._resolve_evidence_handle(handle) in selected_evidence
                )
                prompt = runner._verdict_prompt(
                    selection, request, selected, acquired, handles,
                )
                try:
                    check(prompt, verdict_schema(handles), "compiler_verdict")
                except ValueError as error:
                    raise ValueError(
                        f"Offline verdict budget case={case['case_id']} "
                        f"candidate={selected['candidate_id']} facet={facet} "
                        f"target={counterexample_handle}: {error}"
                    ) from error
    return maximum


@contextmanager
def _campaign_lock():
    _private_directory(LOCK_PATH.parent)
    descriptor = os.open(LOCK_PATH, os.O_CREAT | os.O_RDWR, 0o600)
    try:
        try:
            fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError("Another Phase 10 model campaign is already active.") from None
        yield
    finally:
        fcntl.flock(descriptor, fcntl.LOCK_UN)
        os.close(descriptor)


def _public_result(case_id, result):
    selection = (result.get("decision") or {}).get("selection") or {}
    verdict = (result.get("decision") or {}).get("verdict") or {}
    compiler = result.get("compiler") or {}
    return {
        "recorded_at_utc": _utc_now(),
        "case_id": case_id,
        "status": result["status"],
        "model_calls": result["model_calls"],
        "tool_calls": result["tool_calls"],
        "lexical_comparator_candidate": result["comparator_candidate_id"],
        "model_selected_candidate": selection.get("candidate_id"),
        "model_selected_action": selection.get("action"),
        "relationship_decision": verdict.get("decision"),
        "compiler_disposition": compiler.get("disposition"),
        "failure_stage": result.get("failure_stage"),
        "evidence_integrity_passed": compiler.get("disposition") == "reviewable_candidate"
        and bool(compiler.get("evidence_integrity")),
        "human_review_required": compiler.get("disposition") == "reviewable_candidate",
        "published_automatically": False,
        "raw_model_response_or_claim_identifier_in_public_receipt": False,
    }


def _failed_closed(result):
    """A failed parser, model stage or compiler gate ends the hosted campaign."""
    return result.get("status") == "failed_closed"


def run_campaign(cases, *, key_file=KEY_FILE, store=PHASE10_STORE):
    if not cases or len(cases) != len(set(cases)) or any(case not in CASE_QUESTIONS for case in cases):
        raise ValueError("Provide each fresh case at most once.")
    with _campaign_lock():
        prepared = {case_id: verify_frozen_case(case_id, store=store) for case_id in cases}
        budget_results = {case_id: validate_request_budgets(case, store=store)
                          for case_id, case in prepared.items()}
        current_usage = attempt_snapshot(path=Path(store).parent)
        if current_usage["primary_attempts_total"] >= current_usage["primary_limit"]:
            raise RuntimeError("The authorized primary hosted attempt allowance is exhausted.")
        existing_markers = [CAMPAIGN_ROOT / f"{case_id}.json" for case_id in cases
                            if (CAMPAIGN_ROOT / f"{case_id}.json").exists()]
        if existing_markers:
            raise RuntimeError("A requested case already has a campaign marker; historic runs cannot be replayed.")
        if any(value["total_reserved_tokens"] > 8_000
               or value["input_token_upper_bound"] > INPUT_UPPER_BOUND_TOKENS
               for value in budget_results.values()):
            raise RuntimeError("A fresh Phase 10 request fails its strict token-budget gate.")

        access_receipt = check_model_access(key_file=key_file)
        api_key = _read_api_key(key_file)
        os.environ["GROQ_API_KEY"] = api_key
        provider = GroqCloudProvider(
            response_mode="json_object", stage="compiler_selection",
            min_interval_seconds=60,
        )
        campaign_id = "campaign:" + uuid.uuid4().hex
        _private_directory(CAMPAIGN_ROOT)
        outcomes = []
        try:
            for case_id, case in prepared.items():
                marker = CAMPAIGN_ROOT / f"{case_id}.json"
                marker.write_text(json.dumps({
                    "campaign_id": campaign_id, "case_id": case_id,
                    "status": "started", "started_at_utc": _utc_now(),
                    "model_access_at_utc": access_receipt["checked_at_utc"],
                    "request_budget_preflight": budget_results[case_id],
                }, sort_keys=True) + "\n", encoding="utf-8")
                try:
                    marker.chmod(0o600)
                except OSError:
                    pass
                try:
                    result = SemanticCompilerRun(provider, case, path=store).run()
                except Exception as error:
                    # This reservation may not have reached inference, but no attempt is retried.
                    result = {
                        "case_id": case_id, "status": "failed_closed",
                        "model_calls": attempt_snapshot(path=Path(store).parent)
                        ["primary_attempts_by_role"].get(f"{case_id}_explorer", 0),
                        "tool_calls": 0, "comparator_candidate_id":
                        case["lexical_comparator_candidate"],
                        "failure_stage": "campaign_setup",
                        "failure": f"{type(error).__name__}: {str(error)[:180]}",
                    }
                private_result = ROOT / ".axiom" / "phase10" / "runs" / f"{case_id}.json"
                _private_directory(private_result.parent)
                private_result.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n",
                                          encoding="utf-8")
                try:
                    private_result.chmod(0o600)
                except OSError:
                    pass
                receipt = _public_result(case_id, result)
                _append_jsonl(RESULT_LOG, receipt)
                marker.write_text(json.dumps({
                    "campaign_id": campaign_id, "case_id": case_id,
                    "status": "finished", "finished_at_utc": _utc_now(),
                    "model_calls": result["model_calls"],
                    "tool_calls": result["tool_calls"],
                    "private_result_path": str(private_result.relative_to(ROOT)),
                    "result_status": result["status"],
                    "campaign_stopped": _failed_closed(result),
                }, sort_keys=True) + "\n", encoding="utf-8")
                try:
                    marker.chmod(0o600)
                except OSError:
                    pass
                outcomes.append(receipt)
                if _failed_closed(result):
                    break
        finally:
            os.environ.pop("GROQ_API_KEY", None)
        return outcomes, budget_results


def main():
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser("access-check", help="Check model availability with GET /models only.")
    run_parser = subparsers.add_parser("run", help="Run the frozen primary semantic cases.")
    run_parser.add_argument("--case", choices=("open", "boundary"), action="append", required=True)
    args = parser.parse_args()
    if args.command == "access-check":
        record = check_model_access()
        print(json.dumps({"http_status": record["http_status"],
                          "model_id": record["model_id"],
                          "model_available": record["model_available"],
                          "usage_scope": record["usage_scope"]}, indent=2))
        return
    results, budgets = run_campaign(args.case)
    print(json.dumps({
        "results": results,
        "request_budget_gates": budgets,
        "primary_attempts": attempt_snapshot(path=PHASE10_STORE.parent),
        "campaign_stopped_after_failed_closed_case": any(
            item["status"] == "failed_closed" for item in results
        ),
        "published_automatically": False,
        "private_result_files": ".axiom/phase10/runs",
        "public_result_receipts": str(RESULT_LOG.relative_to(ROOT)),
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
