import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch

from src.axiom.groq_provider import (
    API_URL,
    MODEL_ID,
    GroqCloudProvider,
    GroqHTTPError,
    build_request_body,
    compile_groq_strict_schema,
    normalize_strict_response,
)
import scripts.phase9g2.hosted_diagnostics as hosted_diagnostics


def fake_curl_response(status, payload):
    body = json.dumps(payload).encode("utf-8")
    raw = (
        f"HTTP/2 {status}\r\ncontent-type: application/json\r\n"
        "x-ratelimit-remaining-requests: 999\r\n\r\n"
    ).encode("ascii") + body + f"\nAXIOM_GROQ_HTTP_STATUS:{status}\n".encode("ascii")
    return subprocess.CompletedProcess([], 0, raw, b"")


class GroqSchemaCompatibilityTests(unittest.TestCase):
    def test_optional_fields_and_disjoint_oneof_compile_to_strict_schema(self):
        schema = {"oneOf": [
            {"type": "object", "properties": {
                "action": {"type": "string", "enum": ["left"]},
                "note": {"type": "string", "maxLength": 20},
            }, "required": ["action"], "additionalProperties": False},
            {"type": "object", "properties": {
                "action": {"type": "string", "enum": ["right"]},
            }, "required": ["action"], "additionalProperties": False},
        ]}
        compiled, report = compile_groq_strict_schema(schema)
        self.assertIn("anyOf", compiled)
        left = compiled["anyOf"][0]
        self.assertEqual(left["required"], ["action", "note"])
        self.assertEqual(left["properties"]["note"], {
            "anyOf": [{"type": "string"}, {"type": "null"}],
        })
        self.assertEqual(report["omitted_constraints"], {"maxLength": 1})
        self.assertEqual(report["optional_fields_as_null"], 1)
        self.assertEqual(report["disjoint_oneof_as_anyof"], 1)

        wire = {"action": "left", "note": None}
        self.assertEqual(normalize_strict_response(wire, schema), {"action": "left"})

    def test_required_nullable_value_is_preserved(self):
        schema = {"type": "object", "properties": {
            "handle": {"anyOf": [{"type": "string", "enum": []}, {"type": "null"}]},
        }, "required": ["handle"], "additionalProperties": False}
        compiled, _ = compile_groq_strict_schema(schema)
        self.assertEqual(compiled["properties"]["handle"], {"type": "null"})
        self.assertEqual(normalize_strict_response({"handle": None}, schema), {"handle": None})

    def test_open_objects_and_overlapping_oneof_fail_closed(self):
        with self.assertRaisesRegex(ValueError, "closed"):
            compile_groq_strict_schema({"type": "object", "properties": {},
                                        "additionalProperties": True})
        overlapping = {"oneOf": [
            {"type": "object", "properties": {"kind": {"type": "string", "enum": ["x", "y"]}},
             "required": ["kind"], "additionalProperties": False},
            {"type": "object", "properties": {"kind": {"type": "string", "enum": ["y", "z"]}},
             "required": ["kind"], "additionalProperties": False},
        ]}
        with self.assertRaisesRegex(ValueError, "not provably disjoint"):
            compile_groq_strict_schema(overlapping)
        optional_discriminators = {"oneOf": [
            {"type": "object", "properties": {
                "kind": {"type": "string", "enum": ["x"]},
            }, "additionalProperties": False},
            {"type": "object", "properties": {
                "kind": {"type": "string", "enum": ["y"]},
            }, "additionalProperties": False},
        ]}
        with self.assertRaisesRegex(ValueError, "not provably disjoint"):
            compile_groq_strict_schema(optional_discriminators)

    def test_request_body_has_pinned_reasoning_and_completion_budgets(self):
        schema = {"type": "object", "properties": {
            "decision": {"type": "string", "enum": ["support", "abstain"]},
        }, "required": ["decision"], "additionalProperties": False}
        body, budget, _ = build_request_body("Use only the supplied metadata.", schema,
                                            stage="boundary_diagnostic")
        self.assertEqual(body["model"], MODEL_ID)
        self.assertEqual(body["reasoning_effort"], "medium")
        self.assertEqual(body["max_completion_tokens"], 512)
        self.assertFalse(body["include_reasoning"])
        self.assertTrue(body["response_format"]["json_schema"]["strict"])
        self.assertLessEqual(budget["total_reserved_tokens"], 8_000)
        self.assertEqual(set(body), {
            "model", "messages", "temperature", "seed", "reasoning_effort",
            "include_reasoning", "max_completion_tokens", "stream", "response_format",
        })


class GroqProviderContractTests(unittest.TestCase):
    schema = {"type": "object", "properties": {
        "decision": {"type": "string", "enum": ["support", "abstain"]},
    }, "required": ["decision"], "additionalProperties": False}

    def test_propose_uses_single_request_and_records_usage_hashes(self):
        payload = {
            "id": "chatcmpl-test",
            "model": MODEL_ID,
            "service_tier": "default",
            "system_fingerprint": "fingerprint-test",
            "choices": [{"message": {"role": "assistant", "content": '{"decision":"support"}'},
                         "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 12, "completion_tokens": 9,
                      "completion_tokens_details": {"reasoning_tokens": 4}},
        }
        with patch.dict(os.environ, {"GROQ_API_KEY": "test-only-key"}), \
             patch("src.axiom.groq_provider.subprocess.run",
                   return_value=fake_curl_response(200, payload)) as send:
            call = GroqCloudProvider(stage="boundary_diagnostic").propose(
                "Use only supplied metadata.", self.schema,
            )
        self.assertEqual(send.call_count, 1)
        args = send.call_args.args[0]
        body = json.loads(args[args.index("--data-binary") + 1])
        self.assertEqual(body["model"], MODEL_ID)
        self.assertNotIn("test-only-key", args[args.index("--data-binary") + 1])
        self.assertIn(b"Authorization: Bearer test-only-key", send.call_args.kwargs["input"])
        self.assertNotIn("--retry", args)
        self.assertEqual(call.response, '{"decision":"support"}')
        self.assertEqual(call.input_tokens, 12)
        self.assertEqual(call.output_tokens, 9)
        self.assertEqual(call.thinking_tokens, 4)
        self.assertEqual(call.model_identity, MODEL_ID)
        self.assertEqual(call.finish_reason, "stop")
        self.assertEqual(call.billed_usd, 0.0)
        self.assertIn("response_body_sha256", call.provider_metadata)
        self.assertIn("raw_response_text_sha256", call.provider_metadata)
        self.assertNotIn("Authorization", call.provider_metadata)

    def test_quota_error_is_not_retried_and_body_is_not_exposed(self):
        error_body = {"error": {"message": "quota response body must not be exposed"}}
        with patch.dict(os.environ, {"GROQ_API_KEY": "test-only-key"}), \
             patch("src.axiom.groq_provider.subprocess.run",
                   return_value=fake_curl_response(429, error_body)) as send:
            with self.assertRaises(GroqHTTPError) as raised:
                GroqCloudProvider(stage="boundary_diagnostic").propose(
                    "Use only supplied metadata.", self.schema,
                )
        self.assertEqual(raised.exception.status_code, 429)
        self.assertIn("quota or rate limit", str(raised.exception))
        self.assertNotIn("test-only-key", str(raised.exception))
        self.assertEqual(send.call_count, 1)


class HostedExecutionStateTests(unittest.TestCase):
    def test_zero_attempt_access_block_can_resume_but_attempts_cannot(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            result = root / "diagnostic_results.json"
            ledger = root / "diagnostic_calls.jsonl"
            with patch.multiple(hosted_diagnostics, DIAGNOSTIC_RESULT=result,
                                PRIVATE_LEDGER=ledger):
                self.assertTrue(hosted_diagnostics._can_start_execution())
                result.write_text(json.dumps({
                    "status": "blocked_before_inference", "hosted_calls_attempted": 0,
                }), encoding="utf-8")
                self.assertTrue(hosted_diagnostics._can_start_execution())
                result.write_text(json.dumps({
                    "status": "stopped", "hosted_calls_attempted": 1,
                }), encoding="utf-8")
                self.assertFalse(hosted_diagnostics._can_start_execution())
                result.write_text(json.dumps({
                    "status": "blocked_before_inference", "hosted_calls_attempted": 0,
                }), encoding="utf-8")
                ledger.write_text('{"state":"attempt_reserved"}\n', encoding="utf-8")
                self.assertFalse(hosted_diagnostics._can_start_execution())

    def test_resume_records_second_failure_and_updates_preflight(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            private_dir = root / ".axiom"
            ledger = private_dir / "diagnostic_calls.jsonl"
            result_path = root / "diagnostic_results.json"
            preflight_path = root / "preflight.json"
            ledger.parent.mkdir()
            ledger.write_text("\n".join((
                json.dumps({"ordinal": 1, "task_id": "ontology_boundary",
                            "state": "attempt_reserved"}),
                json.dumps({"ordinal": 1, "task_id": "ontology_boundary",
                            "state": "failed", "error": "GroqHTTPError: 400"}),
            )) + "\n", encoding="utf-8")
            old = 0
            os.utime(ledger, (old, old))
            result_path.write_text(json.dumps({
                "status": "stopped",
                "hosted_calls_attempted": 1,
                "calls": [{"ordinal": 1, "task_id": "ontology_boundary",
                           "state": "failed", "validation": "not_reached"}],
            }), encoding="utf-8")
            preflight_path.write_text(json.dumps({"resource_accounting": {}}), encoding="utf-8")
            frozen = {"task_order": ("ontology_boundary", "evidence_reconsideration"),
                      "calls": [{}, {"task_id": "evidence_reconsideration",
                                   "stage": "reconsideration_diagnostic",
                                   "prompt_sha256": "prompt", "request_body_sha256": "body"}]}
            private = {"evidence_reconsideration": {"schema": {}, "handles": {}}}
            provider = Mock()
            provider.for_stage.return_value = provider
            provider.propose.side_effect = GroqHTTPError(400)
            with patch.multiple(
                hosted_diagnostics,
                PRIVATE_DIR=private_dir,
                PRIVATE_LEDGER=ledger,
                DIAGNOSTIC_RESULT=result_path,
                PREFLIGHT_RESULT=preflight_path,
            ), patch.object(hosted_diagnostics, "_load_frozen", return_value=(frozen, private)), \
                    patch.object(hosted_diagnostics, "offline_check", return_value={"fixtures": "pass"}), \
                    patch.object(hosted_diagnostics, "_verify_model_access",
                                 return_value={"available": True, "status": 200}), \
                    patch.object(hosted_diagnostics, "GroqCloudProvider", return_value=provider):
                result = hosted_diagnostics.resume_next_task(
                    free_plan_confirmed=True, zdr_confirmed=True,
                )
            self.assertEqual(result["hosted_calls_attempted"], 2)
            self.assertEqual(result["hosted_calls_remaining"], 0)
            preflight = json.loads(preflight_path.read_text(encoding="utf-8"))
            self.assertEqual(preflight["resource_accounting"]["inference_calls_attempted"], 2)
            self.assertEqual(preflight["resource_accounting"]["inference_calls_remaining"], 0)


if __name__ == "__main__":
    unittest.main()
