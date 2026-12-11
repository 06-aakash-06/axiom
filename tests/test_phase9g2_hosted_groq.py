import json
import os
from pathlib import Path
import tempfile
import unittest
from email.message import Message
from unittest.mock import patch
from urllib.error import HTTPError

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


class FakeResponse:
    def __init__(self, payload):
        self._raw = json.dumps(payload).encode("utf-8")
        self.headers = Message()
        self.headers["x-ratelimit-remaining-requests"] = "999"

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def read(self):
        return self._raw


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
             patch("src.axiom.groq_provider.urlopen", return_value=FakeResponse(payload)) as send:
            call = GroqCloudProvider(stage="boundary_diagnostic").propose(
                "Use only supplied metadata.", self.schema,
            )
        self.assertEqual(send.call_count, 1)
        request = send.call_args.args[0]
        body = json.loads(request.data)
        self.assertEqual(body["model"], MODEL_ID)
        self.assertNotIn("test-only-key", request.data.decode("utf-8"))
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
        headers = Message()
        error = HTTPError(API_URL, 429, "too many requests", headers, None)
        with patch.dict(os.environ, {"GROQ_API_KEY": "test-only-key"}), \
             patch("src.axiom.groq_provider.urlopen", side_effect=error) as send:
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


if __name__ == "__main__":
    unittest.main()
