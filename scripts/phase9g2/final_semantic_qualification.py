"""Frozen, no-retry JSON Object Mode requalification for Phase 9G.2."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

from scripts.phase9g2 import hosted_diagnostics as prior
from scripts.phase9g2 import runtime_recovery as recovery
from src.axiom.groq_provider import (
    FREE_TOKENS_PER_MINUTE, FRAMING_RESERVE_TOKENS, INPUT_UPPER_BOUND_TOKENS,
    MODEL_ID, SEED, TEMPERATURE, _matches_schema,
)


ROOT = Path(__file__).resolve().parents[2]
ARTIFACT_DIR = ROOT / "artifacts" / "phase9g2-runtime-recovery"
SOURCE_FREEZE = ARTIFACT_DIR / "semantic_freeze.json"
PREREQUISITES = ARTIFACT_DIR / "json_object_requalification_prerequisites.json"
FREEZE = ARTIFACT_DIR / "json_object_requalification_freeze.json"
RESULTS = ARTIFACT_DIR / "json_object_requalification_results.json"
EVALUATION = ARTIFACT_DIR / "json_object_requalification_evaluation.json"
REVIEW = ARTIFACT_DIR / "json_object_requalification_request_review.json"

CONDITION_ID = "groq-gpt-oss-120b-json-object-medium-3072-v1"
TARGET_COMPLETION = 3_072
TASK_ORDER = ("ontology_boundary", "evidence_reconsideration")
STEP_IDS = {
    "ontology_boundary": "json_object_ontology_boundary",
    "evidence_reconsideration": "json_object_evidence_reconsideration",
}

SCOPE_INSTRUCTIONS = (
    "Keep taxonomy, measure, unit, and supplied geography distinct. A level is not a place. "
    "Missing scope stays unknown."
)
JSON_SCHEMA_INSTRUCTIONS = (
    "One JSON object only; follow required fields, enums, bounds, and handles in the original "
    "schema; add no keys. JSON Object Mode checks syntax only. Schema: "
)


def _sha(value):
    if isinstance(value, str):
        value = value.encode("utf-8")
    return hashlib.sha256(value).hexdigest()


def _write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def _utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _load_preconditions():
    if not PREREQUISITES.is_file():
        raise RuntimeError("The zero-cost, privacy, credential, and model-access gate is not recorded.")
    gate = json.loads(PREREQUISITES.read_text(encoding="utf-8"))
    account = gate.get("account", {})
    access = gate.get("model_access", {})
    if not (account.get("free_plan_user_confirmed")
            and account.get("no_paid_billing_or_credits_user_confirmed")
            and account.get("global_zdr_user_confirmed")
            and access.get("http_status") == 200
            and access.get("model_available") is True
            and access.get("credential_available_to_process") is True):
        raise RuntimeError("At least one prerequisite is unverified; inference remains disabled.")


def _prompt_for(item):
    schema = recovery._canonical_json(item["semantic_schema"])
    return (item["prompt"] + "\n\n" + SCOPE_INSTRUCTIONS + "\n\n"
            + JSON_SCHEMA_INSTRUCTIONS + schema)


def _request_for(item):
    prompt = _prompt_for(item)
    body = {
        "model": MODEL_ID,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": TEMPERATURE,
        "seed": SEED,
        "reasoning_effort": "medium",
        "include_reasoning": False,
        "max_completion_tokens": TARGET_COMPLETION,
        "stream": False,
        "response_format": {"type": "json_object"},
    }
    serialized = recovery._canonical_json(body)
    input_upper = len(serialized.encode("utf-8")) + FRAMING_RESERVE_TOKENS
    if input_upper > INPUT_UPPER_BOUND_TOKENS:
        raise RuntimeError(
            f"{item['task_id']} serialized input bound {input_upper} exceeds the established "
            f"{INPUT_UPPER_BOUND_TOKENS}-token request-input ceiling."
        )
    completion = min(TARGET_COMPLETION, FREE_TOKENS_PER_MINUTE - input_upper)
    if completion <= 0:
        raise RuntimeError(f"{item['task_id']} has no free-tier completion budget after input reservation.")
    body["max_completion_tokens"] = completion
    serialized = recovery._canonical_json(body)
    input_upper = len(serialized.encode("utf-8")) + FRAMING_RESERVE_TOKENS
    budget = {
        "serialized_request_bytes_utf8": len(serialized.encode("utf-8")),
        "framing_reserve_tokens": FRAMING_RESERVE_TOKENS,
        "input_token_upper_bound": input_upper,
        "completion_target_including_reasoning": TARGET_COMPLETION,
        "completion_token_limit_including_reasoning": completion,
        "completion_reduced_to_fit_free_tpm": completion < TARGET_COMPLETION,
        "completion_reduction_reason": (
            f"input upper bound {input_upper} leaves {FREE_TOKENS_PER_MINUTE - input_upper} tokens "
            "under the verified free-tier TPM" if completion < TARGET_COMPLETION else None
        ),
        "total_reserved_tokens": input_upper + completion,
        "free_tpm_limit": FREE_TOKENS_PER_MINUTE,
        "request_input_hard_limit": INPUT_UPPER_BOUND_TOKENS,
        "fits_verified_free_limits": (
            input_upper <= INPUT_UPPER_BOUND_TOKENS
            and input_upper + completion <= FREE_TOKENS_PER_MINUTE
        ),
    }
    return prompt, body, serialized, budget


def offline_requalification_check(frozen=None):
    base = prior.offline_check()
    if frozen is None:
        if FREEZE.is_file():
            frozen = json.loads(FREEZE.read_text(encoding="utf-8"))
        else:
            source = json.loads(SOURCE_FREEZE.read_text(encoding="utf-8"))
            calls = []
            for original in source["calls"]:
                prompt, body, serialized, budget = _request_for(original)
                calls.append({
                    "task_id": original["task_id"], "prompt": prompt,
                    "semantic_schema": original["semantic_schema"],
                    "semantic_schema_sha256": original["semantic_schema_sha256"],
                    "request_body": body,
                    "request_body_sha256": _sha(serialized), "budget": budget,
                })
            frozen = {"task_order": list(TASK_ORDER), "calls": calls}
    tasks = {item["task_id"]: item for item in frozen["calls"]}
    if tuple(frozen.get("task_order", ())) != TASK_ORDER or set(tasks) != set(TASK_ORDER):
        raise RuntimeError("The revised freeze does not contain exactly the two original semantic tasks.")
    for task_id, item in tasks.items():
        body = item["request_body"]
        serialized = recovery._canonical_json(body)
        if _sha(serialized) != item["request_body_sha256"]:
            raise RuntimeError(f"{task_id} serialized request hash differs from its freeze.")
        if body.get("response_format") != {"type": "json_object"}:
            raise RuntimeError(f"{task_id} is not using Groq JSON Object Mode.")
        if item["semantic_schema_sha256"] != _sha(recovery._canonical_json(item["semantic_schema"])):
            raise RuntimeError(f"{task_id} original action schema hash mismatch.")
        if JSON_SCHEMA_INSTRUCTIONS + recovery._canonical_json(item["semantic_schema"]) not in item["prompt"]:
            raise RuntimeError(f"{task_id} prompt omits explicit JSON instructions or original schema.")
        if not item["budget"]["fits_verified_free_limits"]:
            raise RuntimeError(f"{task_id} serialized reservation exceeds the verified free limits.")
        if set(body) != {
            "model", "messages", "temperature", "seed", "reasoning_effort",
            "include_reasoning", "max_completion_tokens", "stream", "response_format",
        }:
            raise RuntimeError(f"{task_id} outbound request contains an unapproved field.")
        if body["messages"] != [{"role": "user", "content": item["prompt"]}]:
            raise RuntimeError(f"{task_id} outbound message differs from its reviewed prompt.")
        lowered = serialized.casefold()
        if any(token in lowered for token in (
                "authorization", "groq_api_key", "capture_id", "filesystem", "/users/",
                "historical_private", "internship_brief", "raw_observation", "digest")):
            raise RuntimeError(f"{task_id} serialized request contains a forbidden-data marker.")

    boundary_valid = {
        "judgment": "typed_contrast", "term_handles": ["T0", "T1"],
        "existing_concept_handle": None, "label": "Ginger across source catalogues",
        "definition": "A shared commodity concept with source-specific statistical objects.",
        "distinction": "MoSPI CPI lists an item; Kerala agriculture reports crop measures at state or UT level.",
        "source_assertions": [
            {"claim": "MoSPI CPI lists Ginger as an item.", "evidence_handle": "E0",
             "support_type": "native_identity"},
            {"claim": "Kerala agriculture lists Ginger with crop measures.", "evidence_handle": "E1",
             "support_type": "native_identity"},
        ],
        "domain_prior": "A shared commodity can have distinct publisher-native measures.",
    }
    reconsideration_valid = {
        "action": "abstain",
        "reason": "The CPI item hierarchy and Kerala green-banana price scope do not establish a cross-publisher equivalence or series link.",
        "missing_evidence": ["A publisher crosswalk or comparable definition and series metadata."],
        "evidence_handles": ["E0", "E1", "E2"],
    }
    fixtures = {
        "ontology_boundary": json.dumps(boundary_valid, ensure_ascii=False, separators=(",", ":")),
        "evidence_reconsideration": json.dumps(reconsideration_valid, ensure_ascii=False,
                                                separators=(",", ":")),
    }
    for task_id, raw in fixtures.items():
        item = tasks[task_id]
        structural = recovery._validate_response_content(
            raw, item["semantic_schema"], normalize=False,
        )
        if structural["status"] != "pass" or structural["parsed"] is None:
            raise RuntimeError(f"{task_id} valid fixture failed exact local schema validation.")
        private = prior._load_frozen()[1][task_id]
        prior._parse_task(task_id, private, raw)

    duplicate_key = '{"action":"abstain","action":"abstain"}'
    if recovery._validate_response_content(duplicate_key, tasks["evidence_reconsideration"]["semantic_schema"],
                                           normalize=False)["status"] != "fail":
        raise RuntimeError("Duplicate JSON keys were not rejected.")
    non_json_number = '{"action":"abstain","reason":NaN}'
    if recovery._validate_response_content(non_json_number, tasks["evidence_reconsideration"]["semantic_schema"],
                                           normalize=False)["status"] != "fail":
        raise RuntimeError("Non-standard JSON constants were not rejected.")
    missing = dict(boundary_valid)
    missing.pop("distinction")
    if recovery._validate_response_content(json.dumps(missing), tasks["ontology_boundary"]["semantic_schema"],
                                           normalize=False)["status"] != "fail":
        raise RuntimeError("Missing required action fields were not rejected.")
    wrong_citation = dict(boundary_valid)
    wrong_citation["source_assertions"] = [dict(row) for row in boundary_valid["source_assertions"]]
    wrong_citation["source_assertions"][1]["evidence_handle"] = "E0"
    try:
        prior._parse_task("ontology_boundary", prior._load_frozen()[1]["ontology_boundary"],
                          json.dumps(wrong_citation, ensure_ascii=False))
    except (TypeError, ValueError):
        pass
    else:
        raise RuntimeError("Wrong-publisher source evidence was not rejected by the semantic validator.")
    no_abstention_evidence = dict(reconsideration_valid)
    no_abstention_evidence["evidence_handles"] = []
    try:
        prior._parse_task("evidence_reconsideration",
                          prior._load_frozen()[1]["evidence_reconsideration"],
                          json.dumps(no_abstention_evidence, ensure_ascii=False))
    except (TypeError, ValueError):
        pass
    else:
        raise RuntimeError("An uncited abstention was not rejected by the semantic validator.")
    return {
        "previous_frozen_request_and_allowlist_fixtures": base,
        "json_object_prompt_and_exact_body_hashes": "pass",
        "exact_original_schema_validation_without_normalization": "pass",
        "original_semantic_validators": "pass",
        "duplicate_and_nonstandard_json_rejection": "pass",
        "required_field_rejection": "pass",
        "wrong_publisher_evidence_rejection": "pass",
        "uncited_abstention_rejection": "pass",
        "network_calls": 0,
        "hosted_inference_calls": 0,
    }


def prepare_freeze():
    if FREEZE.exists() or RESULTS.exists() or EVALUATION.exists() or REVIEW.exists():
        raise RuntimeError("A JSON Object Mode requalification artifact already exists; never overwrite it.")
    _load_preconditions()
    source = json.loads(SOURCE_FREEZE.read_text(encoding="utf-8"))
    if tuple(source.get("task_order", ())) != TASK_ORDER or len(source.get("calls", ())) != 2:
        raise RuntimeError("The previous semantic freeze is not the expected two-task source.")
    if source.get("rubric_sha256") != _sha(recovery._canonical_json(source.get("rubric"))):
        raise RuntimeError("The original scoring rubric does not match the previous freeze.")
    calls = []
    for task_id in TASK_ORDER:
        original = next(row for row in source["calls"] if row["task_id"] == task_id)
        prompt, body, serialized, budget = _request_for(original)
        if not budget["fits_verified_free_limits"]:
            raise RuntimeError(f"{task_id} request does not fit the verified free limits.")
        calls.append({
            "task_id": task_id,
            "step_id": STEP_IDS[task_id],
            "source_prompt_sha256": original["prompt_sha256"],
            "prompt": prompt,
            "prompt_sha256": _sha(prompt),
            "semantic_schema": original["semantic_schema"],
            "semantic_schema_sha256": original["semantic_schema_sha256"],
            "request_body": body,
            "request_body_sha256": _sha(serialized),
            "budget": budget,
            "inspect_before_send": {
                "serialized_request_reviewed": False,
                "privacy_allowlist_reviewed": False,
                "review_required_before_inference": True,
            },
        })
    frozen = {
        "version": 1,
        "condition_id": CONDITION_ID,
        "condition_classification": "new evaluation condition; same economic tasks, public evidence and original rubric; different response mode, explicit schema prompt, explicit scope instruction and larger reasoning-inclusive completion budget",
        "created_at_utc": _utc_now(),
        "model": MODEL_ID,
        "model_list_verified": True,
        "task_order": list(TASK_ORDER),
        "semantic_attempts_available_before_condition": 2,
        "max_inference_attempts": 2,
        "conditional_integrated_attempts_if_eligible": 8,
        "retry_policy": "zero automatic or manual retries; every reserved request consumes one of the two remaining semantic slots",
        "minimum_seconds_between_requests": recovery.MIN_INFERENCE_INTERVAL_SECONDS,
        "reasoning_effort": "medium",
        "completion_budget_includes_reasoning_tokens": True,
        "completion_token_target": TARGET_COMPLETION,
        "temperature": TEMPERATURE,
        "seed": SEED,
        "include_reasoning": False,
        "response_mode": {"type": "json_object"},
        "local_validation_policy": "Parse RFC JSON with duplicate-key and nonstandard-constant rejection; validate the exact original action schema without normalization; then execute the existing task-specific semantic parser and source-evidence applicability checks. Never repair substantive answers.",
        "scope_policy": SCOPE_INSTRUCTIONS,
        "data_transfer_allowlist": [
            "public publisher labels", "public category hierarchy", "measurement, unit and scope descriptions",
            "opaque run-local term and evidence handles", "cleared public official-evidence excerpts",
            "original action schema containing only those run-local handles and contract values",
        ],
        "on_device_exclusions": [
            "local databases", "raw observations", "capture identifiers", "digests",
            "unpublished claims", "historical private traces", "credentials", "filesystem paths",
            "confidential internship brief", "full internal agent state",
        ],
        "historical_attempts_preserved": True,
        "historical_semantic_attempts_used": 2,
        "source_semantic_freeze_sha256": _sha(SOURCE_FREEZE.read_bytes()),
        "source_original_rubric_sha256": source["rubric_sha256"],
        "prerequisites_sha256": _sha(PREREQUISITES.read_bytes()),
        "free_limits": json.loads(PREREQUISITES.read_text(encoding="utf-8"))["free_limits"],
        "privacy_terms": json.loads(PREREQUISITES.read_text(encoding="utf-8"))["privacy_terms"],
        "offline_preflight": offline_requalification_check({
            "task_order": list(TASK_ORDER), "calls": calls,
        }),
        "original_rubric": source["rubric"],
        "rubric_sha256": source["rubric_sha256"],
        "calls": calls,
    }
    _write_json(FREEZE, frozen)
    _write_json(RESULTS, {
        "condition_id": CONDITION_ID,
        "status": "frozen_not_executed",
        "phase_limit": recovery.PHASE_LIMITS["semantic"],
        "phase_attempts_before_condition": 2,
        "condition_attempt_allowance": 2,
        "conditional_integrated_allowance": 8,
        "attempts": [],
        "billed_usd": 0,
        "billed_inr": 0,
    })
    return frozen


def record_request_review():
    if not FREEZE.is_file() or REVIEW.exists():
        raise RuntimeError("Freeze the request first and never overwrite its review record.")
    frozen = json.loads(FREEZE.read_text(encoding="utf-8"))
    checks = offline_requalification_check(frozen)
    review = {
        "condition_id": CONDITION_ID,
        "freeze_sha256": _sha(FREEZE.read_bytes()),
        "reviewed_at_utc": _utc_now(),
        "serialized_requests_reviewed_before_inference": True,
        "privacy_allowlist_review": "pass",
        "offline_request_to_validator_fixtures": checks,
        "request_body_contains_credentials_or_authorization_headers": False,
        "only_two_semantic_inference_requests_authorized": True,
        "reviewer": "Codex execution review under explicit user authorization",
    }
    _write_json(REVIEW, review)
    return review


def _latest_result_for_step(rows, step_id):
    reservations = [row for row in recovery._reservations(rows)
                    if row.get("phase") == "semantic" and row.get("step_id") == step_id]
    if not reservations:
        return None
    attempt_id = reservations[-1]["attempt_id"]
    return next((row for row in reversed(rows)
                 if row.get("attempt_id") == attempt_id
                 and row.get("state") in {"completed", "failed", "rejected"}), None)


def run_task(task_id):
    if not FREEZE.is_file() or not RESULTS.is_file() or not REVIEW.is_file():
        raise RuntimeError("Inspect and freeze the complete two-task condition before inference.")
    _load_preconditions()
    frozen = json.loads(FREEZE.read_text(encoding="utf-8"))
    review = json.loads(REVIEW.read_text(encoding="utf-8"))
    if review.get("freeze_sha256") != _sha(FREEZE.read_bytes()) \
            or review.get("privacy_allowlist_review") != "pass":
        raise RuntimeError("Request review does not pin the current frozen requests.")
    if task_id not in TASK_ORDER:
        raise RuntimeError("Only the two frozen semantic tasks are authorized.")
    rows = recovery._ledger_rows()
    semantic_reservations = [row for row in recovery._reservations(rows)
                             if row.get("phase") == "semantic"]
    condition_reservations = [row for row in semantic_reservations
                              if row.get("step_id") in STEP_IDS.values()]
    historical_reservations = [row for row in semantic_reservations
                               if row.get("step_id") not in STEP_IDS.values()]
    if len(historical_reservations) != 2 or len(condition_reservations) > 2 \
            or len(semantic_reservations) != 2 + len(condition_reservations):
        raise RuntimeError("The original two semantic attempts changed; stop to preserve the allowance.")
    for prior_task in TASK_ORDER[:TASK_ORDER.index(task_id)]:
        prior_result = _latest_result_for_step(rows, STEP_IDS[prior_task])
        if not prior_result:
            raise RuntimeError("The ontology boundary task must run before reconsideration.")
        if prior_result.get("http_status") in {401, 402, 403, 429} \
                or prior_result.get("termination") == "transport_or_parse_error":
            raise RuntimeError("The previous request hit an access, billing, quota, or transport stop; do not send another call.")
    if _latest_result_for_step(rows, STEP_IDS[task_id]):
        raise RuntimeError("This revised task already consumed its one attempt; no retries are allowed.")
    item = next(row for row in frozen["calls"] if row["task_id"] == task_id)
    public = recovery._run_frozen_body(
        phase="semantic", step_id=item["step_id"], request_body=item["request_body"],
        request_sha256=item["request_body_sha256"], expected_schema=item["semantic_schema"],
        max_tokens=item["budget"]["completion_token_limit_including_reasoning"],
        input_upper_bound=item["budget"]["input_token_upper_bound"], prompt=item["prompt"],
        normalize_response=False, result_path=RESULTS,
    )
    data = json.loads(RESULTS.read_text(encoding="utf-8"))
    result = _latest_result_for_step(recovery._ledger_rows(), item["step_id"])
    if result and result.get("state") == "completed":
        task = prior._load_frozen()[1][task_id]
        try:
            parsed = prior._parse_task(task_id, task, result["response_content"])
            semantic_status = "pass"
            semantic_error = None
        except Exception as error:
            parsed = None
            semantic_status = "fail"
            semantic_error = f"{type(error).__name__}: {str(error)[:180]}"
        result["semantic_validator"] = semantic_status
        result["semantic_validator_error"] = semantic_error
        result["validated_proposal_sha256"] = _sha(recovery._canonical_json(parsed)) if parsed is not None else None
        recovery._append_private({
            "attempt_id": result["attempt_id"], "phase": "semantic",
            "step_id": item["step_id"], "state": "semantic_validation",
            "semantic_validator": semantic_status, "semantic_validator_error": semantic_error,
            "validated_proposal_sha256": result["validated_proposal_sha256"],
            "validated_proposal": parsed,
        })
        public["semantic_validator"] = semantic_status
        public["semantic_validator_error"] = semantic_error
    data["attempts"] = [row for row in data.get("attempts", [])
                        if row.get("step_id") != item["step_id"]] + [public]
    statuses = {row.get("step_id"): row.get("semantic_validator", row.get("local_validation"))
                for row in data["attempts"]}
    complete = all(statuses.get(STEP_IDS[step]) == "pass" for step in TASK_ORDER)
    data.update({
        "condition_id": CONDITION_ID,
        "status": "both_tasks_locally_validated_pending_scoring" if complete
        else "stopped_on_failure" if len(data["attempts"]) == 2 else "in_progress",
        "phase_attempts_used": recovery._phase_attempts(recovery._ledger_rows(), "semantic"),
        "phase_attempts_remaining": max(0, recovery.PHASE_LIMITS["semantic"]
                                         - recovery._phase_attempts(recovery._ledger_rows(), "semantic")),
        "total_attempts_used": len(recovery._reservations()),
        "total_attempts_remaining": max(0, recovery.MAX_CALLS - len(recovery._reservations())),
        "billed_usd": 0,
        "billed_inr": 0,
    })
    _write_json(RESULTS, data)
    return public


def main(argv=None):
    parser = argparse.ArgumentParser()
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--prepare-freeze", action="store_true")
    modes.add_argument("--record-request-review", action="store_true")
    modes.add_argument("--offline-check", action="store_true")
    modes.add_argument("--semantic", choices=TASK_ORDER)
    args = parser.parse_args(argv)
    if args.prepare_freeze:
        result = prepare_freeze()
        print(json.dumps({
            "condition_id": result["condition_id"],
            "task_count": len(result["calls"]),
            "request_hashes": {item["task_id"]: item["request_body_sha256"]
                               for item in result["calls"]},
            "budgets": {item["task_id"]: item["budget"] for item in result["calls"]},
            "offline_preflight": result["offline_preflight"],
        }, sort_keys=True))
    elif args.record_request_review:
        result = record_request_review()
        print(json.dumps({"condition_id": result["condition_id"],
                          "freeze_sha256": result["freeze_sha256"],
                          "privacy_allowlist_review": result["privacy_allowlist_review"]}, sort_keys=True))
    elif args.offline_check:
        print(json.dumps(offline_requalification_check(), sort_keys=True))
    else:
        result = run_task(args.semantic)
        print(json.dumps({key: result.get(key) for key in (
            "attempt_id", "step_id", "state", "http_status", "sanitized_error_message",
            "local_validation", "semantic_validator",
        )}, sort_keys=True))


if __name__ == "__main__":
    main()
