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
    GroqProviderError,
    build_request_body,
    compile_groq_strict_schema,
    curl_exchange,
    normalize_strict_response,
)
from scripts.phase10.attempt_ledger import finish_attempt, reserve_attempt, snapshot


def fake_curl_response(status, payload, headers=None, preceding_blocks=()):
    body = payload if isinstance(payload, bytes) else json.dumps(payload).encode("utf-8")
    header_rows = {"content-type": "application/json",
                   "x-ratelimit-remaining-requests": "999", **(headers or {})}
    final_block = f"HTTP/2 {status} Test\r\n" + "".join(
        f"{name}: {value}\r\n" for name, value in header_rows.items()
    ) + "\r\n"
    raw = b"".join(preceding_blocks) + final_block.encode("ascii") + body
    raw += f"\nAXIOM_GROQ_HTTP_STATUS:{status}\n".encode("ascii")
    return subprocess.CompletedProcess([], 0, raw, b"")


class GroqSchemaCompatibilityTests(unittest.TestCase):
    schema = {"type": "object", "properties": {
        "decision": {"type": "string", "enum": ["support", "abstain"]},
    }, "required": ["decision"], "additionalProperties": False}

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
        self.assertEqual(compiled["type"], "object")
        self.assertEqual(report["root_schema_enveloped"], True)
        self.assertIn("anyOf", compiled["properties"]["result"])
        left = compiled["properties"]["result"]["anyOf"][0]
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
        compiled, report = compile_groq_strict_schema(schema)
        self.assertTrue(report["root_schema_enveloped"])
        self.assertEqual(compiled["properties"]["result"]["properties"]["handle"],
                         {"type": "null"})
        self.assertEqual(normalize_strict_response({"handle": None}, schema), {"handle": None})

    def test_root_object_with_null_only_field_uses_closed_envelope_and_unwraps(self):
        schema = {"type": "object", "properties": {
            "native_scope": {"type": "null"},
        }, "required": ["native_scope"], "additionalProperties": False}
        payload = {
            "model": MODEL_ID,
            "choices": [{"message": {"content": '{"result":{"native_scope":null}}'},
                         "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 14, "completion_tokens": 7,
                      "completion_tokens_details": {"reasoning_tokens": 2}},
        }
        with patch.dict(os.environ, {"GROQ_API_KEY": "test-only-key"}), \
                patch("src.axiom.groq_provider.subprocess.run",
                      return_value=fake_curl_response(200, payload)) as send:
            call = GroqCloudProvider(stage="boundary_diagnostic").propose(
                "Synthetic null-only scope test.", schema,
            )
        args = send.call_args.args[0]
        body = json.loads(args[args.index("--data-binary") + 1])
        wire = body["response_format"]["json_schema"]["schema"]
        self.assertEqual(wire["properties"]["result"]["properties"]["native_scope"],
                         {"type": "null"})
        self.assertEqual(call.response, '{"native_scope":null}')

    def test_root_union_is_wrapped_and_provider_unwraps_before_original_validation(self):
        schema = {"anyOf": [
            {"type": "object", "properties": {
                "decision": {"type": "string", "enum": ["left"]},
                "selected_scope": {"type": "null"},
            }, "required": ["decision", "selected_scope"], "additionalProperties": False},
            {"type": "object", "properties": {
                "decision": {"type": "string", "enum": ["right"]},
                "selected_scope": {"type": "null"},
            }, "required": ["decision", "selected_scope"], "additionalProperties": False},
        ]}
        payload = {
            "model": MODEL_ID,
            "choices": [{"message": {"content":
                '{"result":{"decision":"right","selected_scope":null}}'},
                "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 20, "completion_tokens": 18,
                      "completion_tokens_details": {"reasoning_tokens": 7}},
        }
        with patch.dict(os.environ, {"GROQ_API_KEY": "test-only-key"}), \
                patch("src.axiom.groq_provider.subprocess.run",
                      return_value=fake_curl_response(200, payload)) as send:
            call = GroqCloudProvider(stage="boundary_diagnostic").propose(
                "Synthetic request: choose the right branch. Keep selected_scope null.", schema,
            )
        args = send.call_args.args[0]
        body = json.loads(args[args.index("--data-binary") + 1])
        wire = body["response_format"]["json_schema"]["schema"]
        self.assertEqual(wire["type"], "object")
        self.assertEqual(wire["required"], ["result"])
        self.assertIn("anyOf", wire["properties"]["result"])
        self.assertTrue(call.provider_metadata["strict_schema_compile"]["root_schema_enveloped"])
        self.assertEqual(call.response, '{"decision":"right","selected_scope":null}')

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

    def test_json_object_mode_embeds_the_application_schema_and_reserves_tokens(self):
        schema = {"type": "object", "properties": {
            "decision": {"type": "string", "enum": ["support", "abstain"]},
            "evidence_handles": {"type": "array", "items": {"type": "string"}},
        }, "required": ["decision", "evidence_handles"], "additionalProperties": False}
        body, budget, report = build_request_body(
            "Select a relationship using the evidence.", schema,
            stage="compiler_verdict", response_mode="json_object",
        )
        self.assertEqual(body["response_format"], {"type": "json_object"})
        self.assertIn('"evidence_handles"', body["messages"][0]["content"])
        self.assertEqual(body["max_completion_tokens"], 2_048)
        self.assertTrue(report["application_validation_required"])
        self.assertLessEqual(budget["total_reserved_tokens"], 8_000)

    def test_json_object_provider_preserves_duplicate_keys_for_application_rejection(self):
        payload = {
            "id": "chatcmpl-test",
            "model": MODEL_ID,
            "choices": [{"message": {"role": "assistant",
                                      "content": '{"decision":"support","decision":"abstain"}'},
                         "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 20, "completion_tokens": 12,
                      "completion_tokens_details": {"reasoning_tokens": 5}},
        }
        with patch.dict(os.environ, {"GROQ_API_KEY": "test-only-key"}), \
             patch("src.axiom.groq_provider.curl_exchange",
                   return_value=(200, {"content-type": "application/json"},
                                 json.dumps(payload).encode("utf-8"))):
            call = GroqCloudProvider(
                stage="compiler_verdict", response_mode="json_object",
            ).propose("Return one action object.", self.schema)
        self.assertEqual(call.response, payload["choices"][0]["message"]["content"])
        self.assertEqual(call.provider_metadata["reasoning_tokens"], 5)
        self.assertEqual(call.provider_metadata["response_mode"], "json_object")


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
        self.assertEqual(call.provider_metadata["http_outcome"], "received_2xx")
        self.assertIn("response_body_sha256", call.provider_metadata)
        self.assertIn("raw_response_text_sha256", call.provider_metadata)
        self.assertNotIn("Authorization", call.provider_metadata)

    def test_http_400_403_429_capture_only_safe_error_metadata_without_retry(self):
        cases = (
            (400, "invalid_request_error", "bad_request", "response_format",
             "The strict schema contains an unsupported construct.", {}),
            (403, "permission_error", "access_denied", None,
             "The request is not permitted.", {}),
            (429, "rate_limit_error", "rate_limit_exceeded", None,
             "Free quota is temporarily exhausted.", {"retry-after": "3"}),
        )
        for status, error_type, code, param, message, extra_headers in cases:
            with self.subTest(status=status):
                error_body = {"error": {"type": error_type, "code": code,
                                         "param": param, "message": message}}
                headers = {"x-request-id": f"req-{status}",
                           "x-ratelimit-remaining-requests": "998",
                           "x-ratelimit-remaining-tokens": "7300",
                           "authorization": "Bearer test-only-key",
                           "set-cookie": "session=private", **extra_headers}
                with patch.dict(os.environ, {"GROQ_API_KEY": "test-only-key"}), \
                     patch("src.axiom.groq_provider.subprocess.run",
                           return_value=fake_curl_response(status, error_body, headers)) as send:
                    with self.assertRaises(GroqHTTPError) as raised:
                        GroqCloudProvider(stage="boundary_diagnostic").propose(
                            "synthetic unrelated prompt", self.schema,
                        )
                self.assertEqual(raised.exception.status_code, status)
                self.assertEqual(raised.exception.diagnostics["provider_error_type"], error_type)
                self.assertEqual(raised.exception.diagnostics["provider_error_code"], code)
                self.assertEqual(raised.exception.diagnostics["sanitized_error_message"], message)
                self.assertEqual(raised.exception.diagnostics["request_id"], f"req-{status}")
                self.assertEqual(raised.exception.diagnostics["content_type"], "application/json")
                self.assertEqual(raised.exception.diagnostics["safe_rate_limit_headers"]
                                 ["x-ratelimit-remaining-tokens"], "7300")
                self.assertNotIn("authorization", raised.exception.diagnostics["safe_response_headers"])
                self.assertNotIn("set-cookie", raised.exception.diagnostics["safe_response_headers"])
                self.assertNotIn("test-only-key", json.dumps(raised.exception.diagnostics))
                self.assertNotIn("synthetic unrelated prompt", json.dumps(raised.exception.diagnostics))
                if status == 429:
                    self.assertIn("quota or rate limit", str(raised.exception))
                    self.assertEqual(raised.exception.diagnostics["safe_rate_limit_headers"]["retry-after"], "3")
                args = send.call_args.args[0]
                self.assertNotIn("--retry", args)
                self.assertEqual(send.call_count, 1)

    def test_provider_error_message_echoing_request_is_redacted(self):
        prompt = "Synthetic transport phrase must never be retained"
        error_body = {"error": {"type": "invalid_request_error", "code": "bad_request",
                                 "message": f"Rejected prompt: {prompt}; key=test-only-key"}}
        with patch.dict(os.environ, {"GROQ_API_KEY": "test-only-key"}), \
             patch("src.axiom.groq_provider.subprocess.run",
                   return_value=fake_curl_response(400, error_body)):
            with self.assertRaises(GroqHTTPError) as raised:
                GroqCloudProvider(stage="boundary_diagnostic").propose(prompt, self.schema)
        diagnostics = raised.exception.diagnostics
        self.assertEqual(diagnostics["sanitized_error_message"],
                         "[provider error message redacted because it echoed request content]")
        self.assertNotIn(prompt, json.dumps(diagnostics))
        self.assertNotIn("test-only-key", json.dumps(diagnostics))
        self.assertEqual(len(diagnostics["error_body_sha256"]), 64)

    def test_malformed_error_json_is_reported_without_retaining_body(self):
        raw_error = b"<html>secret request content was reflected</html>"
        with patch.dict(os.environ, {"GROQ_API_KEY": "test-only-key"}), \
             patch("src.axiom.groq_provider.subprocess.run",
                   return_value=fake_curl_response(400, raw_error)):
            with self.assertRaises(GroqHTTPError) as raised:
                GroqCloudProvider(stage="boundary_diagnostic").propose(
                    "synthetic request content", GroqProviderContractTests.schema,
                )
        diagnostics = raised.exception.diagnostics
        self.assertEqual(diagnostics["error_body_parse_status"], "malformed_json")
        self.assertIsNone(diagnostics["sanitized_error_message"])
        self.assertNotIn("secret request content", json.dumps(diagnostics))
        self.assertIn("elapsed_s", diagnostics)

    def test_2xx_envelope_failures_retain_safe_outcome_and_usage_diagnostics(self):
        payload = {
            "model": MODEL_ID, "choices": [],
            "usage": {"prompt_tokens": 27, "completion_tokens": 8,
                      "completion_tokens_details": {"reasoning_tokens": 3}},
        }
        with patch.dict(os.environ, {"GROQ_API_KEY": "test-only-key"}), \
             patch("src.axiom.groq_provider.subprocess.run",
                   return_value=fake_curl_response(200, payload)):
            with self.assertRaises(GroqProviderError) as raised:
                GroqCloudProvider(stage="boundary_diagnostic").propose(
                    "Synthetic packet.", GroqProviderContractTests.schema,
                )
        diagnostics = raised.exception.diagnostics
        self.assertEqual(diagnostics["http_status"], 200)
        self.assertEqual(diagnostics["http_outcome"], "received_2xx")
        self.assertEqual(diagnostics["model_identity"], MODEL_ID)
        self.assertEqual(diagnostics["input_tokens"], 27)
        self.assertEqual(diagnostics["output_tokens"], 8)
        self.assertEqual(diagnostics["reasoning_tokens"], 3)
        self.assertIsNone(diagnostics["finish_reason"])
        self.assertEqual(diagnostics["response_shape"]["required_choice_count"], 1)
        self.assertNotIn("Synthetic packet", json.dumps(diagnostics))
        self.assertNotIn("test-only-key", json.dumps(diagnostics))

    def test_curl_response_parser_selects_final_block_after_interim_headers(self):
        response = fake_curl_response(
            400,
            {"error": {"message": "bad"}},
            {"x-request-id": "final-request", "content-type": "application/json"},
            preceding_blocks=(b"HTTP/1.1 100 Continue\r\n\r\n",),
        )
        with patch("src.axiom.groq_provider.shutil.which", return_value="/usr/bin/curl"), \
             patch("src.axiom.groq_provider.subprocess.run", return_value=response):
            status, headers, body = curl_exchange(
                API_URL, "test-only-key", method="POST", body="{}",
            )
        self.assertEqual(status, 400)
        self.assertEqual(headers["x-request-id"], "final-request")
        self.assertEqual(json.loads(body)["error"]["message"], "bad")


class Phase10AttemptLedgerTests(unittest.TestCase):
    def test_per_case_cap_is_enforced_and_failed_attempts_cannot_be_retried(self):
        with tempfile.TemporaryDirectory() as temporary:
            first = reserve_attempt(
                role="open_explorer", stage="compiler_selection", run_id="run:private-1",
                path=Path(temporary),
            )
            finish_attempt(first, status="failed",
                           error_type="GroqHTTPError", validation="failed",
                           path=Path(temporary))
            self.assertEqual(snapshot(path=Path(temporary))["primary_attempts_total"], 1)
            for stage in ("compiler_evidence", "compiler_verdict"):
                attempt = reserve_attempt(
                    role="open_explorer", stage=stage, run_id="run:private-2",
                    path=Path(temporary),
                )
                finish_attempt(attempt, status="completed",
                               validation="passed", path=Path(temporary))
            with self.assertRaisesRegex(RuntimeError, "allowance is exhausted"):
                reserve_attempt(role="open_explorer", stage="compiler_selection",
                                run_id="run:retry", path=Path(temporary))
            self.assertEqual(snapshot(path=Path(temporary))["primary_attempts_total"], 3)

    def test_independent_case_has_a_separate_bounded_allocation(self):
        with tempfile.TemporaryDirectory() as temporary:
            attempt = reserve_attempt(
                role="boundary_explorer", stage="compiler_selection", run_id="run:boundary",
                path=Path(temporary),
            )
            finish_attempt(attempt, status="skipped",
                           validation="not_submitted", path=Path(temporary))
            state = snapshot(path=Path(temporary))
            self.assertEqual(state["primary_attempts_by_role"]["boundary_explorer"], 1)
            self.assertEqual(state["primary_attempts_total"], 1)

    def test_terminal_record_cannot_reclassify_reserved_role(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            ledger = root / "attempt_ledger.jsonl"
            ledger.write_text("\n".join((
                json.dumps({"attempt_id": "a1", "campaign": "primary",
                            "role": "open_explorer", "stage": "compiler_selection",
                            "run_id": "run:private", "status": "reserved"}),
                json.dumps({"attempt_id": "a1", "campaign": "primary",
                            "role": "compiler_selection", "stage": "compiler_selection",
                            "run_id": "run:private", "status": "failed"}),
            )) + "\n", encoding="utf-8")
            state = snapshot(path=root)
            self.assertEqual(state["primary_attempts_by_role"]["open_explorer"], 1)
            self.assertNotIn("compiler_selection", state["primary_attempts_by_role"])
            self.assertEqual(state["primary_status_counts"]["failed"], 1)
            self.assertEqual(state["legacy_terminal_role_mismatches"], 1)

    def test_qualified_alternative_models_and_env_selection(self):
        from src.axiom.semantic_providers import recommended_groq_provider

        schema = GroqSchemaCompatibilityTests.schema
        for model in ("openai/gpt-oss-120b", "openai/gpt-oss-20b", "qwen/qwen3.8-27b"):
            with patch.dict(os.environ, {"AXIOM_GROQ_MODEL": model}, clear=False):
                provider = recommended_groq_provider()
                self.assertEqual(provider.model, model)
                body, _, _ = build_request_body("Synthetic test.", schema, stage="explorer", model=model)
                self.assertEqual(body["model"], model)
        with self.assertRaisesRegex(ValueError, "Unsupported Groq model"):
            GroqCloudProvider(model="unsupported/model")


if __name__ == "__main__":
    unittest.main()
