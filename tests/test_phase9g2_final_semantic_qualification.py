import json
import time
import unittest

from scripts.phase9g2 import final_semantic_qualification as qualification
from scripts.phase9g2 import runtime_recovery as recovery


class FinalSemanticQualificationContractTests(unittest.TestCase):
    def test_requalification_fixture_runs_request_to_full_semantic_validator_offline(self):
        result = qualification.offline_requalification_check()
        self.assertEqual(result["network_calls"], 0)
        self.assertEqual(result["hosted_inference_calls"], 0)
        self.assertEqual(result["exact_original_schema_validation_without_normalization"], "pass")
        self.assertEqual(result["original_semantic_validators"], "pass")
        self.assertEqual(result["wrong_publisher_evidence_rejection"], "pass")
        self.assertEqual(result["uncited_abstention_rejection"], "pass")

    def test_frozen_requests_use_json_object_mode_and_full_prompt_schema(self):
        source = json.loads(qualification.SOURCE_FREEZE.read_text(encoding="utf-8"))
        for original in source["calls"]:
            prompt, body, serialized, budget = qualification._request_for(original)
            self.assertEqual(body["response_format"], {"type": "json_object"})
            self.assertEqual(body["max_completion_tokens"], qualification.TARGET_COMPLETION)
            self.assertEqual(body["reasoning_effort"], "medium")
            self.assertIn(recovery._canonical_json(original["semantic_schema"]), prompt)
            self.assertEqual(body["messages"][0]["content"], prompt)
            self.assertEqual(budget["serialized_request_bytes_utf8"], len(serialized.encode("utf-8")))
            self.assertLessEqual(budget["total_reserved_tokens"], recovery.FREE_TOKENS_PER_MINUTE)
            self.assertTrue(budget["fits_verified_free_limits"])
            self.assertNotIn("authorization", serialized.casefold())
            self.assertNotIn("groq_api_key", serialized.casefold())

    def test_json_object_validation_does_not_normalize_and_checks_schema_bounds(self):
        schema = {
            "type": "object", "properties": {"value": {"type": "string", "minLength": 1,
                                                             "maxLength": 3}},
            "required": ["value"], "additionalProperties": False,
        }
        self.assertEqual(recovery._validate_response_content('{"value":"ok"}', schema,
                                                             normalize=False)["status"], "pass")
        self.assertEqual(recovery._validate_response_content('{"value":"four"}', schema,
                                                             normalize=False)["status"], "fail")
        self.assertEqual(recovery._validate_response_content('{"value":null}', schema,
                                                             normalize=False)["status"], "fail")
        self.assertEqual(recovery._validate_response_content('{"value":"ok","extra":1}', schema,
                                                             normalize=False)["status"], "fail")
        self.assertEqual(recovery._validate_response_content('{"value":"ok","value":"yes"}', schema,
                                                             normalize=False)["status"], "fail")
        self.assertEqual(recovery._validate_response_content('{"value":NaN}', schema,
                                                             normalize=False)["status"], "fail")

    def test_json_object_validation_enforces_original_enum_and_array_bounds(self):
        schema = {
            "type": "object", "properties": {"handles": {
                "type": "array", "items": {"type": "string", "enum": ["E0", "E1"]},
                "minItems": 1, "maxItems": 2,
            }}, "required": ["handles"], "additionalProperties": False,
        }
        self.assertEqual(recovery._validate_response_content('{"handles":["E0","E1"]}', schema,
                                                             normalize=False)["status"], "pass")
        self.assertEqual(recovery._validate_response_content('{"handles":[]}', schema,
                                                             normalize=False)["status"], "fail")
        self.assertEqual(recovery._validate_response_content('{"handles":["E0","E1","E0"]}', schema,
                                                             normalize=False)["status"], "fail")
        self.assertEqual(recovery._validate_response_content('{"handles":["E2"]}', schema,
                                                             normalize=False)["status"], "fail")

    def test_quota_gate_honors_an_elapsed_provider_token_reset(self):
        completed = {
            "state": "completed", "started_epoch": time.time() - 60,
            "elapsed_s": 1.0,
            "safe_rate_limit_headers": {
                "x-ratelimit-remaining-requests": "998",
                "x-ratelimit-remaining-tokens": "100",
                "x-ratelimit-limit-tokens": "8000",
                "x-ratelimit-reset-tokens": "10.2s",
            },
        }
        self.assertTrue(recovery._quota_allows_next([completed], "semantic", 7000))
        completed["started_epoch"] = time.time()
        self.assertFalse(recovery._quota_allows_next([completed], "semantic", 7000))


if __name__ == "__main__":
    unittest.main()
