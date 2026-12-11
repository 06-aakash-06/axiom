"""Versioned, no-retry Groq runtime recovery for the Phase 9G.2 hosted proof."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import time
from time import perf_counter

from scripts.phase9g2 import hosted_diagnostics as prior
from src.axiom.groq_provider import (
    API_URL, FRAMING_RESERVE_TOKENS, FREE_TOKENS_PER_MINUTE,
    INPUT_UPPER_BOUND_TOKENS, MIN_INFERENCE_INTERVAL_SECONDS, MODEL_ID,
    REASONING_EFFORT, SEED, TEMPERATURE, GroqHTTPError, GroqProviderError,
    _canonical_json, _error_diagnostics, _matches_schema, _safe_header_subset, _unique_pairs,
    build_request_body, curl_exchange, normalize_strict_response,
)


ROOT = Path(__file__).resolve().parents[2]
PUBLIC_DIR = ROOT / "artifacts" / "phase9g2-runtime-recovery"
PRIVATE_DIR = ROOT / ".axiom" / "phase9g2-runtime-recovery"
PRIVATE_LEDGER = PRIVATE_DIR / "attempts.jsonl"
PREFLIGHT = PUBLIC_DIR / "preflight.json"
ENGINEERING_FREEZE = PUBLIC_DIR / "engineering_freeze.json"
ENGINEERING_CORRECTION_FREEZE = PUBLIC_DIR / "engineering_correction_freeze.json"
ENGINEERING_RESULTS = PUBLIC_DIR / "engineering_results.json"
SEMANTIC_FREEZE = PUBLIC_DIR / "semantic_freeze.json"
SEMANTIC_RESULTS = PUBLIC_DIR / "semantic_results.json"

MAX_CALLS = 16
PHASE_LIMITS = {"engineering": 4, "semantic": 4, "integrated": 8}
ENGINEERING_ORDER = ("ordinary_chat", "strict_json", "semantic_wire_schema")
SYNTHETIC_SCHEMA = {
    "type": "object",
    "properties": {"ok": {"type": "boolean"}},
    "required": ["ok"],
    "additionalProperties": False,
}
SYNTHETIC_WIRE_SCHEMA = {
    "anyOf": [
        {
            "type": "object",
            "properties": {
                "decision": {"type": "string", "enum": ["left"]},
                "selected_scope": {"type": "null"},
            },
            "required": ["decision", "selected_scope"],
            "additionalProperties": False,
        },
        {
            "type": "object",
            "properties": {
                "decision": {"type": "string", "enum": ["right"]},
                "selected_scope": {"type": "null"},
            },
            "required": ["decision", "selected_scope"],
            "additionalProperties": False,
        },
    ],
}


def _schema_envelope(inner_schema):
    return {
        "type": "object",
        "properties": {"result": inner_schema},
        "required": ["result"],
        "additionalProperties": False,
    }


def _utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _sha(value):
    if isinstance(value, str):
        value = value.encode("utf-8")
    return hashlib.sha256(value).hexdigest()


def _write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temp.replace(path)


def _append_private(row):
    PRIVATE_DIR.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(PRIVATE_DIR, 0o700)
    with PRIVATE_LEDGER.open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")
    os.chmod(PRIVATE_LEDGER, 0o600)


def _ledger_rows():
    if not PRIVATE_LEDGER.is_file():
        return []
    return [json.loads(line) for line in PRIVATE_LEDGER.read_text(encoding="utf-8").splitlines()]


def _reservations(rows=None):
    return [row for row in (rows if rows is not None else _ledger_rows())
            if row.get("state") == "attempt_reserved"]


def _pending_reservations(rows):
    reserved_ids = {row.get("attempt_id") for row in _reservations(rows)}
    terminal_ids = {row.get("attempt_id") for row in rows
                    if row.get("state") in {"completed", "failed", "rejected"}}
    return reserved_ids - terminal_ids


def _safe_rate_headers(headers):
    return {key: value for key, value in headers.items()
            if key.startswith("x-ratelimit-") or key == "retry-after"}


def _preflight_payload():
    key = os.environ.get("GROQ_API_KEY")
    offline = prior.offline_check()
    access = {"available": False, "status": "blocked", "reason": "credential unavailable"}
    if key:
        try:
            status, headers, raw = curl_exchange(
                API_URL.rsplit("/chat/completions", 1)[0] + "/models",
                key, method="GET", timeout=20,
            )
            body = json.loads(raw) if status == 200 else {}
            model_available = any(item.get("id") == MODEL_ID for item in body.get("data", ()))
            access = {
                "available": status == 200 and model_available,
                "status": status,
                "preferred_model_listed": model_available,
                "request_id": next((headers.get(name) for name in
                                     ("x-groq-request-id", "x-request-id", "request-id", "cf-ray")
                                     if headers.get(name)), None),
                "safe_rate_limit_headers": _safe_rate_headers(_safe_header_subset(headers)),
            }
        except (GroqProviderError, json.JSONDecodeError) as error:
            access = {"available": False, "status": "transport_error",
                      "reason": type(error).__name__}
    old = json.loads((ROOT / "artifacts/phase9g2-hosted/preflight.json").read_text(encoding="utf-8"))
    return {
        "verified_at_utc": _utc_now(),
        "base_revision": "ce59784a02828eafe44b368d6bc6bdd1288ccf5e",
        "branch": "codex/phase9g2-hosted-final",
        "provider": "GroqCloud",
        "model": MODEL_ID,
        "account_state": {
            "plan": "Free",
            "plan_and_no_paid_billing_confirmed_by_user": True,
            "confirmation_source": "prior user confirmation and the attached recovery instruction to retain Free plan",
            "zdr": "enabled per prior user confirmation and attached instruction to retain global ZDR",
            "account_rate_limits": old["account"]["account_limits"],
            "rate_limit_source": "account console recorded in artifacts/phase9g2-hosted/preflight.json; public docs checked again",
            "no_paid_fallback": True,
            "absolute_spend_limit_usd": 0,
            "absolute_spend_limit_inr": 0,
        },
        "privacy": {
            "global_zdr": "enabled per user confirmation",
            "free_plan_only": True,
            "excluded_features": ["batch", "fine-tuning", "LoRA"],
            "policy_reference": "https://console.groq.com/docs/your-data",
            "input_output_training_reference": "https://console.groq.com/docs/legal/services-agreement",
        },
        "credential": {
            "available_to_this_process": bool(key),
            "external_key_file_mode": old.get("credential_safety", {}).get("external_key_file_mode"),
            "key_or_auth_header_logged": False,
        },
        "model_access": access,
        "previous_diagnostic": {
            "immutable_failed_experiment": True,
            "inference_attempts": 2,
            "task_statuses": [400, 400],
            "new_experiment_ledger": str(PRIVATE_LEDGER.relative_to(ROOT)),
        },
        "offline_fixtures": offline,
        "call_allowance": {
            "total": MAX_CALLS,
            "by_phase": PHASE_LIMITS,
            "used": len(_reservations()),
            "remaining": MAX_CALLS - len(_reservations()),
            "failed_attempts_count": True,
            "automatic_retries": False,
            "minimum_seconds_between_requests": MIN_INFERENCE_INTERVAL_SECONDS,
            "maximum_reserved_tokens_per_minute": FREE_TOKENS_PER_MINUTE,
        },
        "documentation": {
            "structured_outputs": "https://console.groq.com/docs/structured-outputs",
            "reasoning": "https://console.groq.com/docs/reasoning",
            "chat_api_reference": "https://console.groq.com/docs/api-reference",
            "rate_limits": "https://console.groq.com/docs/rate-limits",
            "errors": "https://console.groq.com/docs/errors",
        },
        "request_configuration_review": {
            "temperature_0": "documented range includes 0",
            "seed_719": "documented as best-effort deterministic sampling",
            "reasoning_effort_medium": "supported by GPT-OSS 120B",
            "include_reasoning_false": "supported; mutually exclusive only with reasoning_format, which is absent",
            "strict_json_schema": "supported for openai/gpt-oss-120b",
            "max_completion_tokens": "documented Chat Completions request field; reserves generation including reasoning tokens",
            "endpoint": API_URL,
            "content_type": "application/json",
        },
    }


def preflight():
    result = _preflight_payload()
    _write_json(PREFLIGHT, result)
    return result


def _engineering_request(step_id, prompt, schema=None, *, max_completion_tokens=128,
                         full_configuration=False):
    body = {
        "model": MODEL_ID,
        "messages": [{"role": "user", "content": prompt}],
        "max_completion_tokens": max_completion_tokens,
        "include_reasoning": False,
        "stream": False,
    }
    if full_configuration:
        body.update({"temperature": TEMPERATURE, "seed": SEED,
                     "reasoning_effort": REASONING_EFFORT})
    else:
        body["reasoning_effort"] = "low"
    if schema is not None:
        body["response_format"] = {
            "type": "json_schema",
            "json_schema": {"name": step_id, "strict": True, "schema": schema},
        }
    return body


def prepare_engineering():
    if ENGINEERING_FREEZE.exists():
        raise RuntimeError("Engineering requests are already frozen; never overwrite them.")
    requests = [
        ("ordinary_chat", "Synthetic request. Return exactly the word OK.", None, 96, False),
        ("strict_json", "Synthetic request: set the ok field to true.", SYNTHETIC_SCHEMA, 128, True),
        ("semantic_wire_schema",
         "Synthetic request: choose the right branch. Keep selected_scope null.",
         SYNTHETIC_WIRE_SCHEMA, 192, True),
    ]
    frozen_requests = []
    for step_id, prompt, schema, completion_limit, full_configuration in requests:
        body = _engineering_request(
            step_id, prompt, schema, max_completion_tokens=completion_limit,
            full_configuration=full_configuration,
        )
        serialized = _canonical_json(body)
        input_bound = len(serialized.encode("utf-8")) + FRAMING_RESERVE_TOKENS
        budget = {
            "input_token_upper_bound": input_bound,
            "completion_token_limit_including_reasoning": completion_limit,
            "total_reserved_tokens": input_bound + completion_limit,
        }
        if budget["total_reserved_tokens"] > FREE_TOKENS_PER_MINUTE:
            raise RuntimeError("Synthetic engineering call exceeds the free TPM reservation.")
        frozen_requests.append({
            "phase": "engineering",
            "step_id": step_id,
            "endpoint": API_URL,
            "prompt": prompt,
            "prompt_sha256": _sha(prompt),
            "schema": schema,
            "request_body": body,
            "request_body_sha256": _sha(serialized),
            "budget": budget,
            "reasoning_content_requested": False,
        })
    freeze = {
        "version": 1,
        "created_at_utc": _utc_now(),
        "model": MODEL_ID,
        "phase_limit": PHASE_LIMITS["engineering"],
        "retry_policy": "No automatic retries; every reserved inference attempt counts.",
        "minimum_seconds_between_requests": MIN_INFERENCE_INTERVAL_SECONDS,
        "inputs_are_synthetic_and_nonconfidential": True,
        "requests": frozen_requests,
        "planned_tests": [
            "minimal ordinary chat completion",
            "minimal strict closed-object JSON Schema completion",
            "strict semantic-like root anyOf plus a null-only property",
        ],
        "previous_failed_requests_are_not_overwritten": True,
    }
    _write_json(ENGINEERING_FREEZE, freeze)
    return freeze


def prepare_engineering_correction():
    """Freeze one schema-envelope correction only after the root-union rejection."""
    if ENGINEERING_CORRECTION_FREEZE.exists():
        raise RuntimeError("The evidence-led engineering correction is already frozen.")
    rows = _ledger_rows()
    first = _latest_call_result(rows, "engineering", "ordinary_chat")
    second = _latest_call_result(rows, "engineering", "strict_json")
    rejected = _latest_call_result(rows, "engineering", "semantic_wire_schema")
    if not first or first.get("local_validation") != "pass" \
            or not second or second.get("local_validation") != "pass":
        raise RuntimeError("The first two synthetic engineering steps must pass.")
    message = (rejected or {}).get("sanitized_error_message") or ""
    if not rejected or rejected.get("http_status") != 400 \
            or "top level" not in message.casefold() or "anyof" not in message.casefold():
        raise RuntimeError("No provider evidence justifies the schema-envelope correction.")
    prompt = "Synthetic request: choose the right branch. Keep selected_scope null."
    schema = _schema_envelope(SYNTHETIC_WIRE_SCHEMA)
    body = _engineering_request(
        "semantic_wire_envelope", prompt, schema,
        max_completion_tokens=192, full_configuration=True,
    )
    serialized = _canonical_json(body)
    input_bound = len(serialized.encode("utf-8")) + FRAMING_RESERVE_TOKENS
    budget = {
        "input_token_upper_bound": input_bound,
        "completion_token_limit_including_reasoning": 192,
        "total_reserved_tokens": input_bound + 192,
    }
    if budget["total_reserved_tokens"] > FREE_TOKENS_PER_MINUTE:
        raise RuntimeError("The evidence-led correction exceeds the free TPM reservation.")
    correction = {
        "version": 1,
        "created_at_utc": _utc_now(),
        "model": MODEL_ID,
        "phase": "engineering",
        "step_id": "semantic_wire_envelope",
        "endpoint": API_URL,
        "previous_attempt_id": rejected.get("attempt_id"),
        "previous_request_sha256": rejected.get("request_sha256"),
        "provider_error": {
            "http_status": rejected.get("http_status"),
            "type": rejected.get("provider_error_type"),
            "code": rejected.get("provider_error_code"),
            "param": rejected.get("provider_error_param"),
            "sanitized_message": message,
        },
        "change": "Wrap the unchanged root anyOf schema in a required result property under a closed root object; all other prompt and request settings are retained.",
        "local_validation": "Validate the closed wrapper, unwrap result, then validate the exact original root-union schema and the requested right/null synthetic outcome.",
        "original_schema": SYNTHETIC_WIRE_SCHEMA,
        "original_schema_sha256": _sha(_canonical_json(SYNTHETIC_WIRE_SCHEMA)),
        "wire_schema": schema,
        "wire_schema_sha256": _sha(_canonical_json(schema)),
        "prompt": prompt,
        "prompt_sha256": _sha(prompt),
        "request_body": body,
        "request_body_sha256": _sha(serialized),
        "budget": budget,
        "reasoning_content_requested": False,
        "retry_policy": "No retries; this is the one remaining engineering correction attempt.",
    }
    _write_json(ENGINEERING_CORRECTION_FREEZE, correction)
    return correction


def _load_engineering_freeze():
    if not ENGINEERING_FREEZE.is_file():
        raise RuntimeError("Prepare and inspect the synthetic engineering freeze first.")
    return json.loads(ENGINEERING_FREEZE.read_text(encoding="utf-8"))


def _last_attempt_started(rows):
    times = [row.get("started_epoch") for row in _reservations(rows) if row.get("started_epoch")]
    return max(times) if times else None


def _wait_for_request_pacing(rows):
    last_start = _last_attempt_started(rows)
    if last_start is None:
        return 0
    delay = max(0.0, MIN_INFERENCE_INTERVAL_SECONDS - (time.time() - last_start))
    if delay:
        time.sleep(delay)
    return round(delay, 3)


def _phase_attempts(rows, phase):
    return sum(row.get("phase") == phase for row in _reservations(rows))


def _latest_call_result(rows, phase, step_id):
    reservations = [row for row in _reservations(rows)
                    if row.get("phase") == phase and row.get("step_id") == step_id]
    if not reservations:
        return None
    attempt_id = reservations[-1]["attempt_id"]
    return next((row for row in reversed(rows)
                 if row.get("attempt_id") == attempt_id
                 and row.get("state") in {"completed", "failed", "rejected"}), None)


def _duration_seconds(value):
    if not isinstance(value, str):
        return None
    parts = list(re.finditer(r"(\d+(?:\.\d+)?)(ms|s|m|h)", value))
    if not parts or "".join(item.group(0) for item in parts) != value.strip():
        return None
    scale = {"ms": 0.001, "s": 1, "m": 60, "h": 3600}
    return sum(float(item.group(1)) * scale[item.group(2)] for item in parts)


def _quota_allows_next(rows, phase, reserved_tokens):
    completed = [row for row in rows
                 if row.get("state") in {"completed", "failed", "rejected"}]
    if not completed:
        return True
    latest = completed[-1]
    headers = latest.get("safe_rate_limit_headers", {})
    remaining_requests = headers.get("x-ratelimit-remaining-requests")
    if remaining_requests is not None:
        try:
            if int(remaining_requests) < 1:
                return False
        except ValueError:
            pass
    remaining_tokens = headers.get("x-ratelimit-remaining-tokens")
    if remaining_tokens is not None:
        try:
            if int(remaining_tokens) < reserved_tokens:
                reset = _duration_seconds(headers.get("x-ratelimit-reset-tokens"))
                started = latest.get("started_epoch")
                elapsed = latest.get("elapsed_s")
                if reset is None or started is None or elapsed is None:
                    return False
                age_after_response = time.time() - (float(started) + float(elapsed))
                if age_after_response < reset:
                    return False
                limit = int(headers.get("x-ratelimit-limit-tokens", FREE_TOKENS_PER_MINUTE))
                if limit < reserved_tokens:
                    return False
        except (TypeError, ValueError):
            return False
    return True


def _write_engineering_summary():
    rows = _ledger_rows()
    attempts = []
    for reservation in _reservations(rows):
        result = _latest_call_result(rows, "engineering", reservation["step_id"])
        if not result:
            continue
        attempts.append({key: result.get(key) for key in (
            "attempt_id", "ordinal", "step_id", "state", "http_status",
            "provider_error_type", "provider_error_code", "provider_error_param",
            "sanitized_error_message", "request_id", "content_type",
            "safe_rate_limit_headers", "elapsed_s", "model_identity",
            "input_tokens", "output_tokens", "reasoning_tokens", "termination",
            "raw_response_sha256", "content_sha256", "local_validation",
            "validation_error", "total_reserved_tokens",
        )})
    first = _latest_call_result(rows, "engineering", "ordinary_chat")
    second = _latest_call_result(rows, "engineering", "strict_json")
    original_schema = _latest_call_result(rows, "engineering", "semantic_wire_schema")
    correction = _latest_call_result(rows, "engineering", "semantic_wire_envelope")
    first_two_pass = all(item and item.get("state") == "completed"
                         and item.get("local_validation") == "pass" for item in (first, second))
    schema_path = ("original_root_union" if original_schema
                   and original_schema.get("local_validation") == "pass"
                   else "closed_object_envelope" if correction
                   and correction.get("local_validation") == "pass" else None)
    failed = any(item.get("state") in {"failed", "rejected"} for item in attempts)
    quota_exhausted = any(item.get("http_status") == 429 for item in attempts)
    used = _phase_attempts(rows, "engineering")
    result = {
        "status": "passed" if first_two_pass and schema_path else
                  "stopped_quota_exhausted" if quota_exhausted else
                  "stopped_on_failure" if failed and correction else
                  "in_progress_or_stopped",
        "schema_compatibility_path": schema_path,
        "phase_limit": PHASE_LIMITS["engineering"],
        "phase_attempts_used": used,
        "phase_attempts_remaining": max(0, PHASE_LIMITS["engineering"] - used),
        "total_attempts_used": len(_reservations(rows)),
        "total_attempts_remaining": max(0, MAX_CALLS - len(_reservations(rows))),
        "billed_usd": 0,
        "billed_inr": 0,
        "attempts": attempts,
        "semantic_eligibility": "not evaluated in engineering phase",
        "integrated_proof": "not reached",
    }
    _write_json(ENGINEERING_RESULTS, result)
    return result


def _response_fields(raw_body):
    payload = json.loads(raw_body)
    choices = payload.get("choices")
    if not isinstance(choices, list) or len(choices) != 1:
        raise ValueError("Unexpected completion choice count.")
    choice = choices[0]
    message = choice.get("message") or {}
    content = message.get("content")
    if not isinstance(content, str):
        content = ""
    usage = payload.get("usage") or {}
    details = usage.get("completion_tokens_details") or {}
    return payload, choice, content, usage, details


def _reject_json_constant(value):
    raise ValueError(f"Non-standard JSON constant {value!r} is not permitted.")


def _validate_response_content(content, schema, *, normalize=True):
    if schema is None:
        return {"status": "pass" if content.strip() else "fail", "parsed": None,
                "error": None if content.strip() else "empty completion content"}
    try:
        parsed = json.loads(content, object_pairs_hook=_unique_pairs,
                            parse_constant=_reject_json_constant)
        validated = normalize_strict_response(parsed, schema) if normalize else parsed
    except (TypeError, ValueError, json.JSONDecodeError) as error:
        return {"status": "fail", "parsed": None,
                "error": f"{type(error).__name__}: {str(error)[:200]}"}
    if not _matches_schema(validated, schema):
        return {"status": "fail", "parsed": None, "error": "local strict schema mismatch"}
    return {"status": "pass", "parsed": validated, "error": None}


def _validate_wrapped_response_content(content, wrapper_schema, inner_schema,
                                       expected_inner):
    try:
        parsed = json.loads(content, object_pairs_hook=_unique_pairs)
        normalized_wrapper = normalize_strict_response(parsed, wrapper_schema)
        if not _matches_schema(normalized_wrapper, wrapper_schema):
            raise ValueError("local closed-wrapper schema mismatch")
        if not isinstance(normalized_wrapper, dict) or set(normalized_wrapper) != {"result"}:
            raise ValueError("local closed-wrapper shape mismatch")
        normalized_inner = normalize_strict_response(normalized_wrapper["result"], inner_schema)
        if not _matches_schema(normalized_inner, inner_schema):
            raise ValueError("local original semantic schema mismatch")
        if expected_inner is not None and normalized_inner != expected_inner:
            raise ValueError("synthetic requested branch or null scope mismatch")
    except (AttributeError, TypeError, ValueError, json.JSONDecodeError) as error:
        return {"status": "fail", "parsed": None,
                "error": f"{type(error).__name__}: {str(error)[:200]}"}
    return {"status": "pass", "parsed": normalized_inner, "error": None}


def _public_result_row(reservation, result):
    keys = (
        "state", "http_status", "provider_error_type", "provider_error_code",
        "provider_error_param", "sanitized_error_message", "error_body_parse_status",
        "error_body_sha256", "request_id", "content_type", "safe_rate_limit_headers",
        "safe_response_headers", "elapsed_s", "model_identity", "input_tokens",
        "output_tokens", "reasoning_tokens", "termination", "raw_response_sha256",
        "content_sha256", "local_validation", "validation_error",
        "total_reserved_tokens", "started_at_utc",
    )
    return {"attempt_id": reservation["attempt_id"], "ordinal": reservation["ordinal"],
            "phase": reservation["phase"], "step_id": reservation["step_id"],
            "request_sha256": reservation["request_sha256"],
            **{key: result.get(key) for key in keys}}


def _run_frozen_body(*, phase, step_id, request_body, request_sha256,
                     expected_schema, max_tokens, input_upper_bound, prompt,
                     response_inner_schema=None, response_expected_inner=None,
                     normalize_response=True, result_path=None):
    key = os.environ.get("GROQ_API_KEY")
    if not key:
        raise RuntimeError("GROQ_API_KEY is unavailable before inference.")
    rows = _ledger_rows()
    reserved_tokens = input_upper_bound + max_tokens
    if reserved_tokens > FREE_TOKENS_PER_MINUTE:
        raise RuntimeError("Frozen request exceeds the current free TPM reservation.")
    if len(_reservations(rows)) >= MAX_CALLS:
        raise RuntimeError("The 16-call experiment allowance is exhausted.")
    if _phase_attempts(rows, phase) >= PHASE_LIMITS[phase]:
        raise RuntimeError(f"The {phase} attempt allocation is exhausted.")
    if _pending_reservations(rows):
        raise RuntimeError("An earlier request has an incomplete ledger reservation; do not repeat it.")
    if not _quota_allows_next(rows, phase, reserved_tokens):
        raise RuntimeError("Last provider rate-limit headers do not reserve enough free quota.")
    serialized = _canonical_json(request_body)
    if _sha(serialized) != request_sha256:
        raise RuntimeError("Request body changed after the freeze.")
    pacing_wait = _wait_for_request_pacing(rows)
    # Re-read append-only state after the wait so a parallel invocation cannot overrun the cap.
    rows = _ledger_rows()
    if len(_reservations(rows)) >= MAX_CALLS or _pending_reservations(rows):
        raise RuntimeError("Call allowance changed while waiting; no request was sent.")
    ordinal = len(_reservations(rows)) + 1
    attempt_id = f"runtime-{ordinal:02d}-{phase}-{step_id}"
    started_at = _utc_now()
    started_epoch = time.time()
    reservation = {
        "attempt_id": attempt_id,
        "ordinal": ordinal,
        "phase": phase,
        "step_id": step_id,
        "model": MODEL_ID,
        "endpoint": API_URL,
        "request_sha256": request_sha256,
        "total_reserved_tokens": reserved_tokens,
        "started_at_utc": started_at,
        "started_epoch": started_epoch,
        "pacing_wait_seconds": pacing_wait,
        "state": "attempt_reserved",
    }
    _append_private(reservation)
    request_texts = [prompt] if prompt else []
    start = perf_counter()
    try:
        status, headers, raw_body = curl_exchange(
            API_URL, key, method="POST", body=serialized, timeout=90,
        )
        elapsed = perf_counter() - start
        if not 200 <= status < 300:
            diagnostics = _error_diagnostics(
                status, headers, raw_body, elapsed, api_key=key, request_texts=request_texts,
            )
            raise GroqHTTPError(status, diagnostics)
        payload, choice, content, usage, completion_details = _response_fields(raw_body)
        model_identity = payload.get("model")
        if response_inner_schema is None:
            local = _validate_response_content(
                content, expected_schema, normalize=normalize_response,
            )
        else:
            local = _validate_wrapped_response_content(
                content, expected_schema, response_inner_schema, response_expected_inner,
            )
        termination = choice.get("finish_reason")
        if model_identity != MODEL_ID:
            local = {"status": "fail", "parsed": None,
                     "error": "provider model identity did not match the frozen model"}
        elif termination is None:
            local = {"status": "fail", "parsed": None,
                     "error": "provider completion omitted termination metadata"}
        elif termination in {"length", "max_tokens", "token_limit"}:
            local = {"status": "fail", "parsed": None,
                     "error": "provider completion was truncated"}
        error = None
        state = "completed" if local["status"] == "pass" else "rejected"
        safe_headers = _safe_header_subset(headers)
        request_id = next((safe_headers.get(name) for name in
                           ("x-groq-request-id", "x-request-id", "request-id", "cf-ray")
                           if safe_headers.get(name)), payload.get("id"))
        result = {
            **reservation,
            "state": state,
            "http_status": status,
            "request_id": request_id,
            "content_type": safe_headers.get("content-type"),
            "safe_rate_limit_headers": _safe_rate_headers(safe_headers),
            "safe_response_headers": safe_headers,
            "elapsed_s": round(elapsed, 4),
            "model_identity": model_identity,
            "input_tokens": usage.get("prompt_tokens"),
            "output_tokens": usage.get("completion_tokens"),
            "reasoning_tokens": completion_details.get("reasoning_tokens"),
            "termination": termination,
            "raw_response_sha256": _sha(raw_body),
            "content_sha256": _sha(content),
            "local_validation": local["status"],
            "validation_error": local["error"],
            "total_reserved_tokens": reserved_tokens,
        }
        private_result = {
            **result,
            "response_content": content,
            "parsed_response": local["parsed"],
        }
        _append_private(private_result)
    except GroqHTTPError as error:
        diagnostics = error.diagnostics
        result = {
            **reservation,
            "state": "failed",
            "http_status": error.status_code,
            **diagnostics,
            "model_identity": MODEL_ID,
            "input_tokens": None,
            "output_tokens": None,
            "reasoning_tokens": None,
            "termination": "http_error",
            "raw_response_sha256": diagnostics.get("error_body_sha256"),
            "content_sha256": None,
            "local_validation": "not_reached",
            "validation_error": "provider_http_error",
            "total_reserved_tokens": reserved_tokens,
        }
        error = result
        _append_private(result)
    except Exception as caught:
        elapsed = perf_counter() - start
        result = {
            **reservation,
            "state": "failed",
            "http_status": None,
            "provider_error_type": type(caught).__name__,
            "provider_error_code": None,
            "provider_error_param": None,
            "sanitized_error_message": "Request or response processing failed; details withheld.",
            "error_body_parse_status": None,
            "error_body_sha256": None,
            "request_id": None,
            "content_type": None,
            "safe_rate_limit_headers": {},
            "safe_response_headers": {},
            "elapsed_s": round(elapsed, 4),
            "model_identity": MODEL_ID,
            "input_tokens": None,
            "output_tokens": None,
            "reasoning_tokens": None,
            "termination": "transport_or_parse_error",
            "raw_response_sha256": None,
            "content_sha256": None,
            "local_validation": "not_reached",
            "validation_error": type(caught).__name__,
            "total_reserved_tokens": reserved_tokens,
        }
        _append_private(result)
    public = _public_result_row(reservation, result)
    result_path = result_path or (ENGINEERING_RESULTS if phase == "engineering" else SEMANTIC_RESULTS)
    data = json.loads(result_path.read_text(encoding="utf-8")) if result_path.is_file() else {
        "status": "in_progress", "attempts": [], "billed_usd": 0, "billed_inr": 0,
    }
    data["attempts"] = [item for item in data.get("attempts", [])
                        if item.get("attempt_id") != attempt_id] + [public]
    used = _phase_attempts(_ledger_rows(), phase)
    data["phase_limit"] = PHASE_LIMITS[phase]
    data["phase_attempts_used"] = used
    data["phase_attempts_remaining"] = max(0, PHASE_LIMITS[phase] - used)
    data["total_attempts_used"] = len(_reservations(_ledger_rows()))
    data["total_attempts_remaining"] = max(0, MAX_CALLS - data["total_attempts_used"])
    data["billed_usd"] = 0
    data["billed_inr"] = 0
    if result.get("http_status") == 429:
        data["status"] = "stopped_quota_exhausted"
    elif result.get("state") in {"failed", "rejected"}:
        data["status"] = "stopped_on_failure"
    else:
        data["status"] = "in_progress"
    _write_json(result_path, data)
    return public


def run_engineering(step_id):
    freeze = _load_engineering_freeze()
    if not PREFLIGHT.is_file():
        raise RuntimeError("Run the zero-inference preflight before engineering calls.")
    pre = json.loads(PREFLIGHT.read_text(encoding="utf-8"))
    if not pre.get("model_access", {}).get("available"):
        raise RuntimeError("Free model access was not established; stop before inference.")
    if not pre.get("account_state", {}).get("plan_and_no_paid_billing_confirmed_by_user") \
            or pre.get("account_state", {}).get("zdr") != "enabled per prior user confirmation and attached instruction to retain global ZDR":
        raise RuntimeError("Free-plan or global-ZDR prerequisite is not established.")
    rows = _ledger_rows()
    previous = {key: _latest_call_result(rows, "engineering", key)
                for key in ENGINEERING_ORDER}
    if step_id not in ENGINEERING_ORDER:
        raise RuntimeError("Only frozen engineering steps may run in this mode.")
    index = ENGINEERING_ORDER.index(step_id)
    if index and any(not previous[key] or previous[key].get("local_validation") != "pass"
                     for key in ENGINEERING_ORDER[:index]):
        raise RuntimeError("The preceding engineering step did not pass; do not skip the gate.")
    if previous[step_id]:
        raise RuntimeError("This synthetic engineering request already has an attempt; never repeat it.")
    item = next(row for row in freeze["requests"] if row["step_id"] == step_id)
    public = _run_frozen_body(
        phase="engineering", step_id=step_id, request_body=item["request_body"],
        request_sha256=item["request_body_sha256"], expected_schema=item["schema"],
        max_tokens=item["budget"]["completion_token_limit_including_reasoning"],
        input_upper_bound=item["budget"]["input_token_upper_bound"], prompt=item["prompt"],
    )
    _write_engineering_summary()
    return public


def run_engineering_correction():
    if not PREFLIGHT.is_file():
        raise RuntimeError("Run the zero-inference preflight before engineering calls.")
    pre = json.loads(PREFLIGHT.read_text(encoding="utf-8"))
    account = pre.get("account_state", {})
    if not pre.get("model_access", {}).get("available"):
        raise RuntimeError("Free model access was not established; stop before inference.")
    if not account.get("plan_and_no_paid_billing_confirmed_by_user") \
            or account.get("zdr") != "enabled per prior user confirmation and attached instruction to retain global ZDR":
        raise RuntimeError("Free-plan or global-ZDR prerequisite is not established.")
    if not ENGINEERING_CORRECTION_FREEZE.is_file():
        raise RuntimeError("Prepare and inspect the evidence-led correction freeze first.")
    rows = _ledger_rows()
    if _latest_call_result(rows, "engineering", "semantic_wire_envelope"):
        raise RuntimeError("The evidence-led correction already has an attempt; never repeat it.")
    correction = json.loads(ENGINEERING_CORRECTION_FREEZE.read_text(encoding="utf-8"))
    if correction.get("previous_attempt_id") != (
            _latest_call_result(rows, "engineering", "semantic_wire_schema") or {}).get("attempt_id"):
        raise RuntimeError("The failed root-union evidence changed after the correction freeze.")
    public = _run_frozen_body(
        phase="engineering", step_id=correction["step_id"],
        request_body=correction["request_body"],
        request_sha256=correction["request_body_sha256"],
        expected_schema=correction["wire_schema"],
        max_tokens=correction["budget"]["completion_token_limit_including_reasoning"],
        input_upper_bound=correction["budget"]["input_token_upper_bound"],
        prompt=correction["prompt"],
        response_inner_schema=correction["original_schema"],
        response_expected_inner={"decision": "right", "selected_scope": None},
    )
    _write_engineering_summary()
    return public


def prepare_semantic():
    if SEMANTIC_FREEZE.exists():
        raise RuntimeError("Semantic requests are already frozen; never overwrite them.")
    engineering = _write_engineering_summary()
    if engineering["status"] != "passed":
        raise RuntimeError("Synthetic engineering eligibility has not passed.")
    offline = prior.offline_check()
    frozen, private = prior._load_frozen()
    old_rubric = json.loads((ROOT / "artifacts/phase9g2-hosted/evaluation_rubric.json")
                            .read_text(encoding="utf-8"))
    tasks = []
    for task_id in prior.TASK_ORDER:
        source = private[task_id]
        item = next(row for row in frozen["calls"] if row["task_id"] == task_id)
        body, budget, schema_report = build_request_body(
            item["prompt"], source["schema"], stage=item["stage"],
        )
        serialized = _canonical_json(body)
        if item["request_body_sha256"] == _sha(serialized):
            raise RuntimeError("New semantic body unexpectedly equals the failed request body.")
        tasks.append({
            "task_id": task_id,
            "prompt": item["prompt"],
            "prompt_sha256": item["prompt_sha256"],
            "semantic_schema": source["schema"],
            "semantic_schema_sha256": item["semantic_schema_sha256"],
            "wire_schema": body["response_format"]["json_schema"]["schema"],
            "wire_schema_sha256": _sha(_canonical_json(body["response_format"]["json_schema"]["schema"])),
            "request_body": body,
            "request_body_sha256": _sha(serialized),
            "previous_failed_request_sha256": item["request_body_sha256"],
            "configuration_change": "root union or null-bearing wire schema wrapped under closed result object; seed, temperature, reasoning effort, completion limit, prompt, evidence and validators retained",
            "budget": budget,
            "strict_schema_compile": schema_report,
        })
    _write_json(PUBLIC_DIR / "evaluation_rubric.json", old_rubric)
    freeze_out = {
        "version": 1,
        "created_at_utc": _utc_now(),
        "model": MODEL_ID,
        "task_order": list(prior.TASK_ORDER),
        "phase_limit": PHASE_LIMITS["semantic"],
        "retry_policy": "No automatic retries; every reserved attempt counts.",
        "minimum_seconds_between_requests": MIN_INFERENCE_INTERVAL_SECONDS,
        "reasoning_effort": REASONING_EFFORT,
        "temperature": TEMPERATURE,
        "seed": SEED,
        "include_reasoning": False,
        "completion_limits_include_reasoning_tokens": True,
        "wire_schema_change": "A root union is nested under required result because Groq rejected anyOf at the root. The boundary schema's null-only field is also nested under required result. The same original semantic validators run after adapter unwrapping.",
        "input_budget_change": "Recomputed for the expanded serialized request body; completion limits and reasoning effort are unchanged.",
        "output_token_limits": {item["task_id"]: item["request_body"]["max_completion_tokens"]
                                for item in tasks},
        "source_diagnostic_hash": _sha((ROOT / "artifacts/phase9g2-hosted/frozen_requests.json")
                                        .read_bytes()),
        "rubric": old_rubric,
        "rubric_sha256": _sha(_canonical_json(old_rubric)),
        "offline_preflight": offline,
        "transfer_policy": frozen["transfer_policy"],
        "calls": tasks,
    }
    _write_json(SEMANTIC_FREEZE, freeze_out)
    return freeze_out


def run_semantic(task_id):
    if not SEMANTIC_FREEZE.is_file():
        raise RuntimeError("Freeze the new two-task semantic diagnostic first.")
    freeze = json.loads(SEMANTIC_FREEZE.read_text(encoding="utf-8"))
    if task_id not in freeze["task_order"]:
        raise RuntimeError("Unknown semantic task.")
    rows = _ledger_rows()
    previous = _latest_call_result(rows, "semantic", task_id)
    if previous:
        raise RuntimeError("This semantic task already has an attempt; never repeat it unchanged.")
    order_index = freeze["task_order"].index(task_id)
    if order_index and not _latest_call_result(rows, "semantic", freeze["task_order"][0]):
        raise RuntimeError("The boundary task must be attempted before reconsideration.")
    item = next(row for row in freeze["calls"] if row["task_id"] == task_id)
    _, private = prior._load_frozen()
    public = _run_frozen_body(
        phase="semantic", step_id=task_id, request_body=item["request_body"],
        request_sha256=item["request_body_sha256"],
        expected_schema=item["wire_schema"],
        max_tokens=item["request_body"]["max_completion_tokens"],
        input_upper_bound=item["budget"]["input_token_upper_bound"], prompt=item["prompt"],
        response_inner_schema=item["semantic_schema"],
    )
    data = json.loads(SEMANTIC_RESULTS.read_text(encoding="utf-8"))
    result = _latest_call_result(_ledger_rows(), "semantic", task_id)
    if result and result.get("state") == "completed":
        task = private[task_id]
        try:
            normalized_content = _canonical_json(result.get("parsed_response"))
            parsed = prior._parse_task(task_id, task, normalized_content)
            validator = "pass"
            validator_error = None
            safe_summary = parsed
        except Exception as error:
            validator = "fail"
            validator_error = f"{type(error).__name__}: {str(error)[:180]}"
            safe_summary = None
        result["semantic_validator"] = validator
        result["semantic_validator_error"] = validator_error
        result["validated_proposal_sha256"] = _sha(_canonical_json(safe_summary)) if safe_summary is not None else None
        # The private response and pending relationship remain in .axiom until human review.
        _append_private({"attempt_id": result["attempt_id"], "phase": "semantic",
                         "step_id": task_id, "state": "semantic_validation",
                         "semantic_validator": validator,
                         "semantic_validator_error": validator_error,
                         "validated_proposal_sha256": result["validated_proposal_sha256"],
                         "validated_proposal": safe_summary})
        public["semantic_validator"] = validator
        public["semantic_validator_error"] = validator_error
    data["attempts"] = [item for item in data.get("attempts", [])
                        if item.get("step_id") != task_id] + [public]
    statuses = {item["step_id"]: item.get("semantic_validator", item.get("local_validation"))
                for item in data["attempts"]}
    if all(statuses.get(name) == "pass" for name in freeze["task_order"]):
        data["status"] = "tasks_complete_pending_provisional_scoring"
    elif all(name in statuses for name in freeze["task_order"]):
        data["status"] = "stopped_on_failure"
    _write_json(SEMANTIC_RESULTS, data)
    return public


def main(argv=None):
    parser = argparse.ArgumentParser()
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--preflight", action="store_true")
    modes.add_argument("--prepare-engineering", action="store_true")
    modes.add_argument("--prepare-engineering-correction", action="store_true")
    modes.add_argument("--engineer", choices=ENGINEERING_ORDER)
    modes.add_argument("--engineering-correction", action="store_true")
    modes.add_argument("--prepare-semantic", action="store_true")
    modes.add_argument("--semantic", choices=prior.TASK_ORDER)
    args = parser.parse_args(argv)
    if args.preflight:
        result = preflight()
        print(json.dumps({"model_access": result["model_access"],
                          "offline_fixtures": result["offline_fixtures"],
                          "call_allowance": result["call_allowance"]}, sort_keys=True))
    elif args.prepare_engineering:
        result = prepare_engineering()
        print(json.dumps({"frozen_engineering_steps": len(result["requests"]),
                          "model": result["model"]}, sort_keys=True))
    elif args.prepare_engineering_correction:
        result = prepare_engineering_correction()
        print(json.dumps({"frozen_step": result["step_id"],
                          "wire_schema_sha256": result["wire_schema_sha256"],
                          "total_reserved_tokens": result["budget"]["total_reserved_tokens"]},
                         sort_keys=True))
    elif args.engineer:
        result = run_engineering(args.engineer)
        print(json.dumps({key: result.get(key) for key in
                          ("attempt_id", "step_id", "state", "http_status",
                           "sanitized_error_message", "local_validation")}, sort_keys=True))
    elif args.engineering_correction:
        result = run_engineering_correction()
        print(json.dumps({key: result.get(key) for key in
                          ("attempt_id", "step_id", "state", "http_status",
                           "sanitized_error_message", "local_validation")}, sort_keys=True))
    elif args.prepare_semantic:
        result = prepare_semantic()
        print(json.dumps({"frozen_semantic_tasks": len(result["calls"]),
                          "rubric_sha256": result["rubric_sha256"]}, sort_keys=True))
    else:
        result = run_semantic(args.semantic)
        print(json.dumps({key: result.get(key) for key in
                          ("attempt_id", "step_id", "state", "http_status",
                           "sanitized_error_message", "local_validation",
                           "semantic_validator")}, sort_keys=True))


if __name__ == "__main__":
    main()
