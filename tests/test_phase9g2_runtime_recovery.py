import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts.phase9g2 import runtime_recovery as recovery
from src.axiom.groq_provider import MODEL_ID


class RuntimeRecoveryFreezeTests(unittest.TestCase):
    def test_engineering_freeze_is_synthetic_hash_pinned_and_under_free_tpm(self):
        with tempfile.TemporaryDirectory() as temporary:
            target = Path(temporary) / "engineering_freeze.json"
            with patch.object(recovery, "ENGINEERING_FREEZE", target):
                frozen = recovery.prepare_engineering()
            self.assertEqual([item["step_id"] for item in frozen["requests"]],
                             list(recovery.ENGINEERING_ORDER))
            for item in frozen["requests"]:
                body = item["request_body"]
                self.assertEqual(body["model"], MODEL_ID)
                self.assertEqual(recovery._sha(recovery._canonical_json(body)),
                                 item["request_body_sha256"])
                self.assertTrue(item["budget"]["total_reserved_tokens"]
                                <= recovery.FREE_TOKENS_PER_MINUTE)
                self.assertIn("synthetic", item["prompt"].casefold())
            wire = frozen["requests"][2]
            schema = wire["schema"]
            self.assertIn("anyOf", schema)
            self.assertTrue(all(
                branch["properties"]["selected_scope"] == {"type": "null"}
                for branch in schema["anyOf"]
            ))

    def test_evidence_led_envelope_freeze_preserves_original_schema_and_budget(self):
        rows = []
        terminal = {
            "ordinary_chat": {"state": "completed", "local_validation": "pass"},
            "strict_json": {"state": "completed", "local_validation": "pass"},
            "semantic_wire_schema": {
                "state": "failed", "http_status": 400,
                "request_sha256": "a" * 64,
                "sanitized_error_message": "schema must have type 'object' and not have 'anyOf' at the top level",
                "attempt_id": "runtime-03-engineering-semantic_wire_schema",
            },
        }
        for index, (step, result) in enumerate(terminal.items(), start=1):
            attempt_id = result.get("attempt_id", f"runtime-{index:02d}-engineering-{step}")
            rows.extend([
                {"attempt_id": attempt_id, "phase": "engineering", "step_id": step,
                 "state": "attempt_reserved"},
                {**result, "attempt_id": attempt_id, "phase": "engineering", "step_id": step},
            ])
        with tempfile.TemporaryDirectory() as temporary:
            target = Path(temporary) / "engineering_correction_freeze.json"
            with patch.object(recovery, "ENGINEERING_CORRECTION_FREEZE", target), \
                    patch.object(recovery, "_ledger_rows", return_value=rows):
                frozen = recovery.prepare_engineering_correction()
        self.assertEqual(frozen["original_schema"], recovery.SYNTHETIC_WIRE_SCHEMA)
        self.assertEqual(frozen["wire_schema"]["type"], "object")
        self.assertEqual(frozen["wire_schema"]["properties"]["result"],
                         recovery.SYNTHETIC_WIRE_SCHEMA)
        self.assertEqual(frozen["request_body"]["seed"], recovery.SEED)
        self.assertEqual(recovery._sha(recovery._canonical_json(frozen["request_body"])),
                         frozen["request_body_sha256"])
        self.assertLessEqual(frozen["budget"]["total_reserved_tokens"],
                             recovery.FREE_TOKENS_PER_MINUTE)

    def test_envelope_validation_unwraps_and_enforces_original_schema_and_outcome(self):
        envelope = recovery._schema_envelope(recovery.SYNTHETIC_WIRE_SCHEMA)
        result = recovery._validate_wrapped_response_content(
            '{"result":{"decision":"right","selected_scope":null}}',
            envelope, recovery.SYNTHETIC_WIRE_SCHEMA,
            {"decision": "right", "selected_scope": None},
        )
        self.assertEqual(result["status"], "pass")
        self.assertEqual(result["parsed"], {"decision": "right", "selected_scope": None})
        wrong_branch = recovery._validate_wrapped_response_content(
            '{"result":{"decision":"left","selected_scope":null}}',
            envelope, recovery.SYNTHETIC_WIRE_SCHEMA,
            {"decision": "right", "selected_scope": None},
        )
        self.assertEqual(wrong_branch["status"], "fail")


class RuntimeRecoveryAttemptTests(unittest.TestCase):
    def test_success_logs_usage_and_hashes_without_reasoning_content(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            ledger = root / ".axiom" / "attempts.jsonl"
            result_path = root / "engineering_results.json"
            body = {"model": MODEL_ID, "messages": [{"role": "user", "content": "synthetic"}],
                    "max_completion_tokens": 64}
            raw = json.dumps({
                "id": "completion-id",
                "model": MODEL_ID,
                "choices": [{"message": {
                    "content": '{"ok":true}',
                    "reasoning": "private reasoning must never be retained",
                }, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 7,
                          "completion_tokens_details": {"reasoning_tokens": 3}},
            }).encode()
            with patch.multiple(recovery, PRIVATE_DIR=ledger.parent, PRIVATE_LEDGER=ledger,
                                ENGINEERING_RESULTS=result_path), \
                    patch.dict("os.environ", {"GROQ_API_KEY": "test-only-key"}), \
                    patch.object(recovery, "curl_exchange",
                                 return_value=(200, {
                                     "content-type": "application/json",
                                     "x-request-id": "req-safe",
                                     "x-ratelimit-remaining-tokens": "7000",
                                     "authorization": "Bearer test-only-key",
                                 }, raw)) as send:
                result = recovery._run_frozen_body(
                    phase="engineering", step_id="strict_json", request_body=body,
                    request_sha256=recovery._sha(recovery._canonical_json(body)),
                    expected_schema=recovery.SYNTHETIC_SCHEMA, max_tokens=64,
                    input_upper_bound=100, prompt="synthetic",
                )
            self.assertEqual(send.call_count, 1)
            self.assertEqual(result["state"], "completed")
            self.assertEqual(result["model_identity"], MODEL_ID)
            self.assertEqual(result["input_tokens"], 10)
            self.assertEqual(result["reasoning_tokens"], 3)
            self.assertEqual(result["request_id"], "req-safe")
            ledger_text = ledger.read_text(encoding="utf-8")
            self.assertNotIn("private reasoning must never be retained", ledger_text)
            self.assertNotIn("Bearer test-only-key", ledger_text)
            rows = [json.loads(line) for line in ledger_text.splitlines()]
            self.assertEqual(len(rows), 2)
            self.assertEqual(recovery._pending_reservations(rows), set())
            self.assertNotIn("authorization", rows[-1]["safe_response_headers"])

    def test_http_failure_is_recorded_once_with_only_sanitized_details(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            ledger = root / ".axiom" / "attempts.jsonl"
            result_path = root / "engineering_results.json"
            body = {"model": MODEL_ID, "messages": [{"role": "user", "content": "synthetic"}],
                    "max_completion_tokens": 64}
            diagnostic = {
                "http_status": 400,
                "provider_error_type": "invalid_request_error",
                "provider_error_code": "invalid_schema",
                "provider_error_param": "response_format",
                "sanitized_error_message": "Schema contains unsupported anyOf.",
                "error_body_parse_status": "error_object",
                "error_body_sha256": "a" * 64,
                "request_id": "req-safe",
                "content_type": "application/json",
                "safe_rate_limit_headers": {"x-ratelimit-remaining-tokens": "7000"},
                "safe_response_headers": {"x-request-id": "req-safe"},
                "elapsed_s": 0.25,
            }
            with patch.multiple(recovery, PRIVATE_DIR=ledger.parent, PRIVATE_LEDGER=ledger,
                                ENGINEERING_RESULTS=result_path), \
                    patch.dict("os.environ", {"GROQ_API_KEY": "test-only-key"}), \
                    patch.object(recovery, "curl_exchange",
                                 side_effect=recovery.GroqHTTPError(400, diagnostic)) as send:
                result = recovery._run_frozen_body(
                    phase="engineering", step_id="semantic_wire_schema", request_body=body,
                    request_sha256=recovery._sha(recovery._canonical_json(body)),
                    expected_schema=recovery.SYNTHETIC_WIRE_SCHEMA, max_tokens=64,
                    input_upper_bound=100, prompt="synthetic",
                )
            self.assertEqual(send.call_count, 1)
            self.assertEqual(result["state"], "failed")
            self.assertEqual(result["http_status"], 400)
            self.assertEqual(result["sanitized_error_message"], "Schema contains unsupported anyOf.")
            self.assertNotIn("response_content", result)
            rows = [json.loads(line) for line in ledger.read_text().splitlines()]
            self.assertEqual(len(rows), 2)
            self.assertEqual(rows[0]["state"], "attempt_reserved")
            self.assertEqual(rows[1]["state"], "failed")
            self.assertEqual(recovery._phase_attempts(rows, "engineering"), 1)


if __name__ == "__main__":
    unittest.main()
