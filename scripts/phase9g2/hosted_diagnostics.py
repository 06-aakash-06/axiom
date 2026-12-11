"""Freeze, offline-check, and optionally run the two-call Groq Phase 9G.2 screen."""
from __future__ import annotations

import argparse
from dataclasses import asdict
import hashlib
import json
import os
from pathlib import Path
import re
from time import monotonic, sleep, time

from scripts.phase9g2.continuation_diagnostics import _fixture_preflight
from src.axiom.groq_provider import (
    API_URL, MIN_INFERENCE_INTERVAL_SECONDS, MODEL_ID, GroqCloudProvider,
    GroqHTTPError, GroqProviderError, build_request_body, curl_exchange,
)
from src.axiom.semantic_agent import parse_response
from src.axiom.semantic_decisions import (
    parse_decision, validate_source_assertions,
)


ROOT = Path(__file__).resolve().parents[2]
PRIVATE_DIR = ROOT / ".axiom" / "phase9g2-hosted"
PRIVATE_SOURCE = PRIVATE_DIR / "source_freeze.json"
PRIVATE_LEDGER = PRIVATE_DIR / "diagnostic_calls.jsonl"
PUBLIC_DIR = ROOT / "artifacts" / "phase9g2-hosted"
REQUEST_FREEZE = PUBLIC_DIR / "frozen_requests.json"
PREFLIGHT_RESULT = PUBLIC_DIR / "preflight.json"
DIAGNOSTIC_RESULT = PUBLIC_DIR / "diagnostic_results.json"
TASK_ORDER = ("ontology_boundary", "evidence_reconsideration")
MAX_HOSTED_CALLS = 2

RECONSIDERATION_PROMPT = (
    "Axiom Semantic Reconsideration Analyst. Reconsider this lexical-overlap candidate "
    "in light of the newly retrieved official source metadata. Matching labels are only a "
    "retrieval clue, not evidence of semantic equivalence. Decide whether to propose a scoped "
    "relationship or abstain. Preserve exact source identities, publisher taxonomy, measurement "
    "and unit distinctions. Cite only applicable E handles; if abstaining, cite the evidence "
    "that informed the decision and state what remains missing. Do not infer statistical "
    "association, economic influence or causality from catalogue metadata. Return only "
    "schema-valid JSON. Packet: "
)

_TERM_FIELDS = frozenset({
    "term_handle", "publisher", "label", "evidence_handle", "publisher_parent", "scope",
})
_SCOPE_FIELDS = frozenset({"taxonomy_level", "measurements", "units", "geography_levels"})
_EVIDENCE_FIELDS = frozenset({
    "evidence_handle", "evidence_kind", "authority", "source", "literal_label", "content",
})
_CONTENT_FIELDS = frozenset({
    "label", "definition", "taxonomy_level", "parent_label", "measure", "unit",
    "geography", "native_labels", "measurements", "units",
})


def _sha(value):
    if isinstance(value, bytes):
        raw = value
    else:
        raw = value.encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _write_private(path, value):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(path.parent, 0o700)
    path.write_text(json.dumps(value, ensure_ascii=False, separators=(",", ":")) + "\n",
                    encoding="utf-8")
    os.chmod(path, 0o600)


def _extract_packet(prompt):
    marker = "Packet: "
    index = prompt.rfind(marker)
    if index < 0:
        raise ValueError("Frozen prompt has no compact packet boundary.")
    packet = json.loads(prompt[index + len(marker):])
    return prompt[:index], packet


def _check_term_card(card):
    if not isinstance(card, dict) or set(card) - _TERM_FIELDS:
        raise ValueError("Outbound term card contains a field outside the transfer allowlist.")
    if "scope" in card and (
            not isinstance(card["scope"], dict)
            or set(card["scope"]) - _SCOPE_FIELDS):
        raise ValueError("Outbound scope card contains a field outside the transfer allowlist.")


def _check_evidence_card(card):
    if not isinstance(card, dict) or set(card) - _EVIDENCE_FIELDS:
        raise ValueError("Outbound evidence card contains a field outside the transfer allowlist.")
    content = card.get("content")
    if not isinstance(content, dict) or set(content) - _CONTENT_FIELDS:
        raise ValueError("Outbound excerpt contains a field outside the transfer allowlist.")


def _check_authorized_packet(task_id, packet):
    if task_id == "ontology_boundary":
        if set(packet) != {"source_terms", "source_evidence"}:
            raise ValueError("Boundary packet has unexpected top-level fields.")
        terms, evidence = packet["source_terms"], packet["source_evidence"]
    elif task_id == "evidence_reconsideration":
        if set(packet) != {"newly_retrieved_official_metadata"}:
            raise ValueError("Reconsideration packet contains a non-metadata hypothesis field.")
        terms, evidence = [], []
        for card in packet["newly_retrieved_official_metadata"]:
            if "term_handle" in card:
                terms.append(card)
            else:
                evidence.append(card)
    else:
        raise ValueError("Unexpected hosted task.")
    for card in terms:
        _check_term_card(card)
    for card in evidence:
        _check_evidence_card(card)


def _hosted_prompt(task_id, task):
    original = task["prompt"]
    prefix, packet = _extract_packet(original)
    if task_id == "ontology_boundary":
        return original
    # Keep the exact terms, publisher cards and new evidence. The private draft relation
    # itself stays on-device; the hosted task only receives the public lexical trigger.
    packet.pop("unreviewed_draft_hypothesis", None)
    return RECONSIDERATION_PROMPT + json.dumps(
        packet, ensure_ascii=False, separators=(",", ":"),
    )


def _private_markers(task):
    markers = set()
    sensitive_fields = {
        "projection_id", "projection_manifest_digest", "manifest_digest", "capture_id",
        "evidence_id", "database_path", "filesystem_path", "path",
    }
    def visit(value):
        if isinstance(value, dict):
            for key, item in value.items():
                if key in sensitive_fields and isinstance(item, str) and len(item) >= 8:
                    markers.add(item)
                visit(item)
        elif isinstance(value, list):
            for item in value:
                visit(item)
    visit(task)
    return markers


def prepare():
    if REQUEST_FREEZE.exists():
        raise RuntimeError("Hosted request freeze already exists; never overwrite frozen inputs.")
    if not PRIVATE_SOURCE.is_file():
        raise RuntimeError("The read-only Phase 9G.2 continuation freeze is unavailable locally.")
    source = json.loads(PRIVATE_SOURCE.read_text(encoding="utf-8"))
    request_tasks = []
    for task_id in TASK_ORDER:
        task = source[task_id]
        prompt = _hosted_prompt(task_id, task)
        _, packet = _extract_packet(prompt)
        _check_authorized_packet(task_id, packet)
        body, budget, schema_report = build_request_body(prompt, task["schema"], stage=task["stage"])
        serialized_body = json.dumps(body, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        lower = serialized_body.casefold()
        if any(marker.casefold() in serialized_body for marker in _private_markers(task)):
            raise ValueError("Outbound request contains a private identifier or digest.")
        if ("gsk_" in lower or "authorization" in lower or ".axiom" in lower
                or "capture_id" in lower or "evidence_id" in lower or "database_path" in lower):
            raise ValueError("Outbound request contains a credential, path or local-only field.")
        if set(body) != {
                "model", "messages", "temperature", "seed", "reasoning_effort",
                "include_reasoning", "max_completion_tokens", "stream", "response_format"}:
            raise ValueError("Outbound request includes an unapproved top-level field.")
        item = {
            "task_id": task_id,
            "stage": task["stage"],
            "prompt": prompt,
            "prompt_sha256": _sha(prompt),
            "semantic_schema_sha256": _sha(json.dumps(
                task["schema"], ensure_ascii=False, sort_keys=True, separators=(",", ":"),
            )),
            "request_body": body,
            "request_body_sha256": _sha(serialized_body),
            "budget": budget,
            "strict_schema_compile": schema_report,
        }
        request_tasks.append(item)
    frozen = {
        "provider": "GroqCloud",
        "model": MODEL_ID,
        "strict_structured_outputs": True,
        "automatic_retries": False,
        "total_inference_allowance": MAX_HOSTED_CALLS,
        "rate_limit_pacing": {
            "minimum_seconds_between_requests": MIN_INFERENCE_INTERVAL_SECONDS,
            "reason": "The two worst-case input plus completion reservations exceed free TPM if sent in one minute.",
        },
        "task_order": list(TASK_ORDER),
        "calls": request_tasks,
        "transfer_policy": {
            "allowlisted": [
                "public publisher labels and hierarchy", "measurement, unit and scope metadata",
                "opaque run-local T/E handles", "cleared official evidence excerpts",
            ],
            "excluded": [
                "local database rows", "raw observations", "capture identifiers and digests",
                "private draft relationship", "historical private traces", "credentials and paths",
            ],
        },
        "prompt_change": (
            "The evidence-reconsideration request preserves the frozen pair, schema and public "
            "evidence but omits the private draft relation; only the public lexical retrieval cue remains."
        ),
    }
    _write_json(REQUEST_FREEZE, frozen)
    return frozen


def _load_frozen():
    if not REQUEST_FREEZE.is_file() or not PRIVATE_SOURCE.is_file():
        raise RuntimeError("Frozen requests and the local-only source freeze are required.")
    return (
        json.loads(REQUEST_FREEZE.read_text(encoding="utf-8")),
        json.loads(PRIVATE_SOURCE.read_text(encoding="utf-8")),
    )


def offline_check():
    frozen, private = _load_frozen()
    if (frozen.get("model") != MODEL_ID or frozen.get("total_inference_allowance") != MAX_HOSTED_CALLS
            or tuple(frozen.get("task_order", ())) != TASK_ORDER
            or len(frozen.get("calls", ())) != MAX_HOSTED_CALLS
            or frozen.get("rate_limit_pacing", {}).get("minimum_seconds_between_requests")
            != MIN_INFERENCE_INTERVAL_SECONDS):
        raise RuntimeError("Frozen hosted contract has changed.")
    for item in frozen["calls"]:
        task = private[item["task_id"]]
        rebuilt = json.dumps(item["request_body"], ensure_ascii=False, sort_keys=True,
                             separators=(",", ":"))
        if _sha(rebuilt) != item["request_body_sha256"]:
            raise RuntimeError("Serialized request hash does not match the frozen request.")
        schema_json = json.dumps(task["schema"], ensure_ascii=False, sort_keys=True,
                                 separators=(",", ":"))
        if _sha(schema_json) != item["semantic_schema_sha256"]:
            raise RuntimeError("Original semantic schema changed after the request freeze.")
        if _sha(_hosted_prompt(item["task_id"], task)) != item["prompt_sha256"]:
            raise RuntimeError("Sanitized prompt changed after the request freeze.")
        rebuilt_body, _, _ = build_request_body(
            item["prompt"], task["schema"], stage=item["stage"],
        )
        expected_current = json.loads(json.dumps(item["request_body"]))
        frozen_wire = expected_current["response_format"]["json_schema"]["schema"]
        rebuilt_wire = rebuilt_body["response_format"]["json_schema"]["schema"]
        if (rebuilt_wire.get("type") == "object"
                and rebuilt_wire.get("required") == ["result"]
                and rebuilt_wire.get("properties", {}).get("result") == frozen_wire):
            expected_current["response_format"]["json_schema"]["schema"] = rebuilt_wire
        if rebuilt_body != expected_current:
            raise RuntimeError("The serialized outbound request differs from its freeze.")
        if item["request_body"]["messages"] != [{"role": "user", "content": item["prompt"]}]:
            raise RuntimeError("Outbound messages differ from the inspected frozen prompt.")
    fixtures = _fixture_preflight({task_id: private[task_id] for task_id in TASK_ORDER})
    return {
        "request_freeze": "pass",
        "authorized_outbound_fields": "pass",
        "groq_documented_schema_subset_check": "pass",
        "groq_server_side_schema_acceptance": "not_reached",
        "offline_request_to_validator_fixtures": fixtures,
        "network_calls": 0,
        "hosted_inference_calls": 0,
    }


def _verify_model_access():
    key = os.environ.get("GROQ_API_KEY")
    if not key:
        return {"available": False, "status": "blocked", "reason": "credential unavailable"}
    try:
        status, _headers, raw_body = curl_exchange(
            API_URL.rsplit("/chat/completions", 1)[0] + "/models",
            key, method="GET", timeout=20,
        )
        if status != 200:
            # No response body or authorization header is written to any diagnostic artifact.
            return {"available": False, "status": status,
                "reason": "authenticated model-list endpoint denied this runner"}
        payload = json.loads(raw_body)
        model_available = any(item.get("id") == MODEL_ID for item in payload.get("data", ()))
        return {"available": model_available, "status": status,
                "reason": None if model_available else "preferred model not listed"}
    except (GroqProviderError, json.JSONDecodeError) as error:
        return {"available": False, "status": "transport_error",
                "reason": type(error).__name__}


def _parse_task(task_id, task, response):
    if task_id == "ontology_boundary":
        value = parse_decision(response, "concept", task["handles"])
        validate_source_assertions(value, task["source_evidence"])
        return value
    context = {
        "term_handles": task["handles"]["term_handles"],
        "evidence_handles": task["handles"]["evidence_handles"],
        "allow_counterexample": False,
        "require_abstain_evidence": True,
    }
    return parse_response(response, "comparison", context=context)


def _append_private(row):
    PRIVATE_DIR.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(PRIVATE_DIR, 0o700)
    with PRIVATE_LEDGER.open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(row, ensure_ascii=False) + "\n")
    os.chmod(PRIVATE_LEDGER, 0o600)


def _sum_reported(calls, field):
    values = [call[field] for call in calls if call.get(field) is not None]
    return sum(values) if values else None


def _can_start_execution():
    """Permit a fresh run after access-only failure, never after a reserved call."""
    if PRIVATE_LEDGER.exists():
        return False
    if not DIAGNOSTIC_RESULT.exists():
        return True
    try:
        previous = json.loads(DIAGNOSTIC_RESULT.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return False
    return (previous.get("status") == "blocked_before_inference"
            and previous.get("hosted_calls_attempted") == 0)


def execute(*, free_plan_confirmed=False, zdr_confirmed=False):
    if not free_plan_confirmed or not zdr_confirmed:
        raise RuntimeError("Both Free-plan and ZDR confirmations are required at execution time.")
    if not _can_start_execution():
        raise RuntimeError("Hosted diagnostic state exists; never overwrite or retry it.")
    fixtures = offline_check()
    access = _verify_model_access()
    if not access["available"]:
        result = {
            "status": "blocked_before_inference",
            "model": MODEL_ID,
            "hosted_calls_attempted": 0,
            "hosted_call_allowance": MAX_HOSTED_CALLS,
            "billed_usd": 0,
            "provider_access_check": access,
            "offline_preflight": fixtures,
            "semantic_scores": "not_scored; no hosted response",
            "independent_human_scoring": "not_performed",
        }
        _write_json(DIAGNOSTIC_RESULT, result)
        return result

    frozen, private = _load_frozen()
    results = []
    last_attempt_started = None
    for ordinal, item in enumerate(frozen["calls"], 1):
        task_id = item["task_id"]
        task = private[task_id]
        if last_attempt_started is not None:
            remaining = MIN_INFERENCE_INTERVAL_SECONDS - (monotonic() - last_attempt_started)
            if remaining > 0:
                sleep(remaining)
        reservation = {
            "ordinal": ordinal, "task_id": task_id, "model": MODEL_ID,
            "prompt_sha256": item["prompt_sha256"],
            "request_body_sha256": item["request_body_sha256"],
            "state": "attempt_reserved",
        }
        _append_private(reservation)
        last_attempt_started = monotonic()
        try:
            call = GroqCloudProvider().for_stage(item["stage"]).propose(
                item["prompt"], task["schema"],
            )
        except Exception as error:
            call = None
            parsed = None
            validation = "not_reached"
            validation_error = (
                f"{type(error).__name__}: " + str(getattr(error, "status_code", "request failed"))
                if isinstance(error, GroqHTTPError)
                else f"{type(error).__name__}: {str(error)[:180]}"
            )
        if call is None:
            row = {**reservation, "state": "failed", "error": validation_error}
            _append_private(row)
            results.append({**reservation, "state": "failed", "validation": validation,
                            "validation_error": validation_error})
            break
        try:
            parsed = _parse_task(task_id, task, call.response)
            validation = "valid"
            validation_error = None
        except Exception as error:
            parsed = None
            validation = "rejected"
            validation_error = f"{type(error).__name__}: {str(error)[:180]}"
        row = {**reservation, "state": "completed", "call": asdict(call),
               "parsed": parsed, "validation": validation}
        _append_private(row)
        metadata = call.provider_metadata or {}
        results.append({
            **reservation,
            "state": "completed",
            "model_identity": call.model_identity,
            "input_tokens": call.input_tokens,
            "output_tokens": call.output_tokens,
            "reasoning_tokens": call.thinking_tokens,
            "latency_s": round(call.elapsed_s, 3),
            "termination": call.finish_reason,
            "raw_response_sha256": metadata.get("raw_response_text_sha256"),
            "normalized_response_sha256": metadata.get("normalized_response_sha256"),
            "validation": validation,
            "validation_error": validation_error,
            "provisional_semantic_score": "pending review",
        })
        guard_violations = []
        if call.model_identity != MODEL_ID:
            guard_violations.append("model_identity_mismatch")
        if call.done is not True:
            guard_violations.append("provider_did_not_complete")
        if call.finish_reason in {"length", "max_tokens", "token_limit"}:
            guard_violations.append("provider_output_truncated")
        if call.input_tokens and (metadata.get("context_budget", {}).get(
                "input_token_upper_bound", 0) < call.input_tokens):
            guard_violations.append("actual_input_exceeded_preflight_bound")
        results[-1]["guard_violations"] = guard_violations
        if guard_violations:
            break
    public = {
        "status": "completed" if len(results) == MAX_HOSTED_CALLS
        and all(item["validation"] == "valid" for item in results) else "stopped",
        "model": MODEL_ID,
        "hosted_calls_attempted": len(results),
        "hosted_call_allowance": MAX_HOSTED_CALLS,
        "total_input_tokens": _sum_reported(results, "input_tokens"),
        "total_output_tokens_including_reasoning": _sum_reported(results, "output_tokens"),
        "total_reasoning_tokens_when_reported": _sum_reported(results, "reasoning_tokens"),
        "model_latency_s": round(_sum_reported(results, "latency_s"), 3)
        if _sum_reported(results, "latency_s") is not None else None,
        "billed_usd": 0,
        "calls": results,
        "offline_preflight": fixtures,
        "semantic_scores": "pending implementation-run reviewer scoring",
        "independent_human_scoring": "not_performed",
        "conditional_integrated_call_allowance": 6,
        "integrated_calls_authorized": 0,
    }
    _write_json(DIAGNOSTIC_RESULT, public)
    return public


def _qwen_baseline_comparison():
    return {
        "qwen3_8b": {
            "ontology_boundary_score": 2,
            "evidence_reconsideration_score": 0,
            "eligible": False,
        },
        "qwen2_5_7b": {
            "ontology_boundary_score": 0,
            "evidence_reconsideration_score": 2,
            "eligible": False,
        },
        "source": "../phase9g2-continuation/diagnostic_results.json",
    }


def resume_next_task(*, free_plan_confirmed=False, zdr_confirmed=False):
    """Run only the second distinct frozen task after a single non-quota HTTP 400."""
    if not free_plan_confirmed or not zdr_confirmed:
        raise RuntimeError("Both Free-plan and ZDR confirmations are required at execution time.")
    if not PRIVATE_LEDGER.is_file() or not DIAGNOSTIC_RESULT.is_file():
        raise RuntimeError("There is no recorded failed diagnostic to resume.")
    frozen, private = _load_frozen()
    fixtures = offline_check()
    result = json.loads(DIAGNOSTIC_RESULT.read_text(encoding="utf-8"))
    ledger = [json.loads(line) for line in PRIVATE_LEDGER.read_text(encoding="utf-8").splitlines()]
    if (len(ledger) != 2 or ledger[0].get("state") != "attempt_reserved"
            or ledger[0].get("ordinal") != 1 or ledger[0].get("task_id") != TASK_ORDER[0]
            or ledger[1].get("state") != "failed" or ledger[1].get("ordinal") != 1
            or ledger[1].get("task_id") != TASK_ORDER[0]
            or ledger[1].get("error") != "GroqHTTPError: 400"
            or result.get("hosted_calls_attempted") != 1
            or len(result.get("calls", ())) != 1
            or result["calls"][0].get("task_id") != TASK_ORDER[0]):
        raise RuntimeError("Resume is allowed only for the recorded single HTTP 400; no retry is permitted.")
    if tuple(frozen.get("task_order", ())) != TASK_ORDER or len(frozen.get("calls", ())) != 2:
        raise RuntimeError("The frozen two-task diagnostic contract changed.")

    access = _verify_model_access()
    if not access["available"]:
        result["provider_access_recheck"] = access
        result["hosted_calls_remaining"] = 1
        _write_json(DIAGNOSTIC_RESULT, result)
        return result
    wait_seconds = max(
        0.0,
        MIN_INFERENCE_INTERVAL_SECONDS - (time() - PRIVATE_LEDGER.stat().st_mtime),
    )
    if wait_seconds:
        sleep(wait_seconds)

    item = frozen["calls"][1]
    task_id = item["task_id"]
    task = private[task_id]
    reservation = {
        "ordinal": 2,
        "task_id": task_id,
        "model": MODEL_ID,
        "prompt_sha256": item["prompt_sha256"],
        "request_body_sha256": item["request_body_sha256"],
        "state": "attempt_reserved",
    }
    _append_private(reservation)
    try:
        call = GroqCloudProvider().for_stage(item["stage"]).propose(
            item["prompt"], task["schema"],
        )
    except Exception as error:
        call = None
        parsed = None
        validation = "not_reached"
        validation_error = (
            f"GroqHTTPError: {error.status_code}"
            if isinstance(error, GroqHTTPError) else f"{type(error).__name__}: request failed"
        )
    if call is None:
        _append_private({**reservation, "state": "failed", "error": validation_error})
        call_summary = {
            **reservation,
            "state": "failed",
            "validation": validation,
            "validation_error": validation_error,
        }
    else:
        try:
            parsed = _parse_task(task_id, task, call.response)
            validation = "valid"
            validation_error = None
        except Exception as error:
            parsed = None
            validation = "rejected"
            validation_error = f"{type(error).__name__}: {str(error)[:180]}"
        _append_private({**reservation, "state": "completed", "call": asdict(call),
                         "parsed": parsed, "validation": validation})
        metadata = call.provider_metadata or {}
        call_summary = {
            **reservation,
            "state": "completed",
            "model_identity": call.model_identity,
            "input_tokens": call.input_tokens,
            "output_tokens": call.output_tokens,
            "reasoning_tokens": call.thinking_tokens,
            "latency_s": round(call.elapsed_s, 3),
            "termination": call.finish_reason,
            "raw_response_sha256": metadata.get("raw_response_text_sha256"),
            "normalized_response_sha256": metadata.get("normalized_response_sha256"),
            "validation": validation,
            "validation_error": validation_error,
            "guard_violations": [],
        }
        if call.model_identity != MODEL_ID:
            call_summary["guard_violations"].append("model_identity_mismatch")
        if call.done is not True:
            call_summary["guard_violations"].append("provider_did_not_complete")
        if call.finish_reason in {"length", "max_tokens", "token_limit"}:
            call_summary["guard_violations"].append("provider_output_truncated")

    prior_calls = result["calls"]
    all_calls = [*prior_calls, call_summary]
    result.update({
        "status": "completed" if all(item.get("validation") == "valid" for item in all_calls)
        else "stopped",
        "hosted_calls_attempted": len(all_calls),
        "hosted_calls_remaining": MAX_HOSTED_CALLS - len(all_calls),
        "hosted_call_allowance": MAX_HOSTED_CALLS,
        "total_input_tokens": _sum_reported(all_calls, "input_tokens"),
        "total_output_tokens_including_reasoning": _sum_reported(all_calls, "output_tokens"),
        "total_reasoning_tokens_when_reported": _sum_reported(all_calls, "reasoning_tokens"),
        "model_latency_s": round(_sum_reported(all_calls, "latency_s"), 3)
        if _sum_reported(all_calls, "latency_s") is not None else None,
        "billed_usd": 0,
        "calls": all_calls,
        "offline_preflight": fixtures,
        "provider_access_recheck": access,
        "semantic_scores": "not available; the ontology-boundary request failed with HTTP 400",
        "hosted_dimension_scores": {
            name: "not available; matched diagnostic failed before both task responses"
            for name in ("actual_semantic_usefulness", "evidence_applicability", "scope_fidelity",
                         "justified_uncertainty", "authority_safety", "structural_compliance")
        },
        "independent_human_scoring": "not_performed",
        "qwen_baseline_comparison": _qwen_baseline_comparison(),
        "evaluation_rubric_reference": "evaluation_rubric.json",
        "conditional_integrated_call_allowance": 6,
        "integrated_calls_authorized": 0,
    })
    _write_json(DIAGNOSTIC_RESULT, result)
    preflight = json.loads(PREFLIGHT_RESULT.read_text(encoding="utf-8"))
    preflight["runner_native_curl_recovery"] = {
        "model_list_http_status": access["status"],
        "preferred_model_available": access["available"],
        "inference_transport": "native curl",
        "first_inference_http_status": 400,
        "first_response_body_and_headers": "not retained by the no-body error policy",
    }
    preflight["resource_accounting"]["inference_calls_attempted"] = len(all_calls)
    preflight["resource_accounting"]["inference_calls_remaining"] = MAX_HOSTED_CALLS - len(all_calls)
    _write_json(PREFLIGHT_RESULT, preflight)
    return result


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--prepare", action="store_true")
    parser.add_argument("--offline-check", action="store_true")
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--resume-next-task", action="store_true")
    parser.add_argument("--free-plan-confirmed", action="store_true")
    parser.add_argument("--zdr-confirmed", action="store_true")
    args = parser.parse_args(argv)
    if sum((args.prepare, args.offline_check, args.execute, args.resume_next_task)) != 1:
        parser.error("choose exactly one runner mode")
    if args.prepare:
        frozen = prepare()
        print(json.dumps({"prepared": len(frozen["calls"]), "provider": frozen["provider"],
                          "model": frozen["model"]}, sort_keys=True))
    elif args.offline_check:
        print(json.dumps(offline_check(), sort_keys=True))
    elif args.execute:
        result = execute(free_plan_confirmed=args.free_plan_confirmed,
                         zdr_confirmed=args.zdr_confirmed)
        print(json.dumps({"status": result["status"],
                          "hosted_calls_attempted": result["hosted_calls_attempted"],
                          "billed_usd": result["billed_usd"]}, sort_keys=True))
    else:
        result = resume_next_task(free_plan_confirmed=args.free_plan_confirmed,
                                  zdr_confirmed=args.zdr_confirmed)
        print(json.dumps({"status": result["status"],
                          "hosted_calls_attempted": result.get("hosted_calls_attempted", 1),
                          "hosted_calls_remaining": result.get("hosted_calls_remaining", 1),
                          "billed_usd": result.get("billed_usd", 0)}, sort_keys=True))


if __name__ == "__main__":
    main()
