import unittest
from unittest.mock import patch

from src.axiom.context_budget import (
    CONTEXT_TOKENS, INPUT_HARD_LIMIT, MODEL_SPECS, BudgetedLocalProvider,
    ContextBudgetError, measure_request,
)
from src.discovery.model import ModelCall


class ContextBudgetContractTests(unittest.TestCase):
    model = "qwen3:8b-q4_K_M"

    def test_small_request_counts_template_schema_and_output_separately(self):
        schema = {
            "type": "object", "properties": {
                "status": {"type": "string", "enum": ["answered", "abstain"]},
            }, "required": ["status"], "additionalProperties": False,
        }
        measured = measure_request(
            self.model, "Use the source cards and cite one path.", schema, stage="reader",
        )
        self.assertGreater(measured["rendered_prompt_tokens"], measured["prompt_tokens"])
        self.assertGreater(measured["schema_tokens"], 0)
        self.assertGreater(measured["request_metadata_tokens"], 0)
        self.assertLessEqual(measured["input_bound_tokens"], INPUT_HARD_LIMIT)
        self.assertEqual(measured["output_reservation_tokens"], 768)
        self.assertLessEqual(
            measured["input_bound_tokens"] + measured["output_reservation_tokens"],
            CONTEXT_TOKENS,
        )

    def test_maximum_prompt_fixture_fails_before_any_local_model_call(self):
        provider = BudgetedLocalProvider(self.model).for_stage("reader")
        with patch("src.axiom.context_budget.Ollama.propose") as local_call:
            with self.assertRaisesRegex(ContextBudgetError, "hard ceiling"):
                provider.propose("X" * 90_000, {"type": "object"})
        local_call.assert_not_called()

    def test_largest_fitting_prompt_runs_with_guards_and_oversize_never_calls_model(self):
        schema = {"type": "object"}
        low, high = 0, 12_000
        while high - low > 1:
            middle = (low + high) // 2
            prompt = "economic " * middle
            try:
                measure_request(self.model, prompt, schema, stage="reader")
            except ContextBudgetError:
                high = middle
            else:
                low = middle
        prompt = "economic " * low
        budget = measure_request(self.model, prompt, schema, stage="reader")
        self.assertGreaterEqual(budget["input_bound_tokens"], INPUT_HARD_LIMIT - 12)

        class FakeOllama:
            def __init__(self, model, **kwargs):
                self.model = model
                self.kwargs = kwargs

            def propose(self, prompt, schema):
                measured = measure_request(self.model, prompt, schema, stage="reader")
                return ModelCall(
                    response="{}", input_tokens=measured["rendered_prompt_tokens"],
                    output_tokens=1, elapsed_s=0.1, billed_usd=0, finish_reason="stop",
                    done=True, model_identity=self.model,
                    requested_output_tokens=self.kwargs["num_predict"],
                    requested_context_tokens=self.kwargs["num_ctx"], provider_metadata={},
                )

        with (
            patch("src.axiom.context_budget.Ollama", FakeOllama),
            patch("src.axiom.context_budget.verify_installed_model", return_value="digest"),
        ):
            call = BudgetedLocalProvider(self.model).for_stage("reader").propose(prompt, schema)
        self.assertLessEqual(call.provider_metadata["phase9g2_context_budget"]["input_bound_tokens"],
                             INPUT_HARD_LIMIT)
        with (
            patch("src.axiom.context_budget.Ollama.propose") as local_call,
            self.assertRaisesRegex(ContextBudgetError, "hard ceiling"),
        ):
            BudgetedLocalProvider(self.model).for_stage("reader").propose(
                prompt + " counterexample " * 30, schema,
            )
        local_call.assert_not_called()

    def test_missing_verified_tokenizer_fails_before_inference(self):
        provider = BudgetedLocalProvider(self.model)
        with patch("src.axiom.context_budget._verified_tokenizer",
                   side_effect=ContextBudgetError("pinned tokenizer missing")):
            with patch("src.axiom.context_budget.Ollama.propose") as local_call:
                with self.assertRaisesRegex(ContextBudgetError, "tokenizer missing"):
                    provider.propose("small prompt", {"type": "object"})
        local_call.assert_not_called()

    def test_actual_provider_token_count_above_preflight_is_a_recorded_guard_failure(self):
        class FakeOllama:
            def __init__(self, model, **kwargs):
                self.model = model
                self.kwargs = kwargs

            def propose(self, prompt, schema):
                return ModelCall(
                    response="{}", input_tokens=9999, output_tokens=1,
                    elapsed_s=0.1, billed_usd=0, finish_reason="stop", done=True,
                    model_identity=self.model, requested_output_tokens=self.kwargs["num_predict"],
                    requested_context_tokens=self.kwargs["num_ctx"],
                    provider_metadata={"prompt_eval_count": 9999},
                )

        schema = {"type": "object"}
        with (
            patch("src.axiom.context_budget.Ollama", FakeOllama),
            patch("src.axiom.context_budget.verify_installed_model", return_value="digest"),
        ):
            call = BudgetedLocalProvider(self.model).for_stage("boundary_diagnostic").propose(
                "A bounded prompt.", schema,
            )
        self.assertIn("actual_input_exceeded_preflight_bound",
                      call.provider_metadata["phase9g2_guard_violations"])
        self.assertGreater(call.provider_metadata["phase9g2_context_budget"]["input_bound_tokens"], 0)

    def test_incomplete_provider_receipts_are_guarded_without_retry(self):
        variants = {
            "provider_did_not_complete": {"done": False},
            "provider_model_identity_mismatch": {"model_identity": "other-model"},
            "provider_input_telemetry_missing": {"input_tokens": 0},
            "provider_output_telemetry_missing": {"output_tokens": 0},
            "provider_termination_reason_missing": {"finish_reason": None},
            "provider_output_truncated": {"finish_reason": "length"},
        }
        for expected_violation, changes in variants.items():
            with self.subTest(expected_violation=expected_violation):
                class FakeOllama:
                    def __init__(self, model, **kwargs):
                        self.model = model
                        self.kwargs = kwargs

                    def propose(self, prompt, schema):
                        values = {
                            "input_tokens": 12, "output_tokens": 2, "done": True,
                            "model_identity": self.model,
                        }
                        values.update(changes)
                        return ModelCall(
                            response="{}", input_tokens=values["input_tokens"],
                            output_tokens=values["output_tokens"], elapsed_s=0.1,
                            billed_usd=0, done=values["done"],
                            model_identity=values["model_identity"],
                            requested_output_tokens=self.kwargs["num_predict"],
                            requested_context_tokens=self.kwargs["num_ctx"],
                            finish_reason=values.get("finish_reason", "stop"),
                            provider_metadata={},
                        )

                with (
                    patch("src.axiom.context_budget.Ollama", FakeOllama),
                    patch("src.axiom.context_budget.verify_installed_model", return_value="digest"),
                ):
                    call = BudgetedLocalProvider(self.model).for_stage("boundary_diagnostic").propose(
                        "A bounded prompt.", {"type": "object"},
                    )
                self.assertIn(expected_violation,
                              call.provider_metadata["phase9g2_guard_violations"])

    def test_model_digest_mismatch_stops_before_local_generation(self):
        provider = BudgetedLocalProvider(self.model)
        with (
            patch("src.axiom.context_budget.verify_installed_model",
                  side_effect=ContextBudgetError("installed model mismatch")),
            patch("src.axiom.context_budget.Ollama.propose") as local_call,
        ):
            with self.assertRaisesRegex(ContextBudgetError, "model mismatch"):
                provider.propose("small prompt", {"type": "object"})
        local_call.assert_not_called()

    def test_unknown_model_is_not_given_an_unverified_tokenizer_profile(self):
        with self.assertRaisesRegex(ContextBudgetError, "No verified"):
            measure_request("qwen3:some-other-build", "Prompt", {"type": "object"},
                            stage="explorer")

    def test_installed_model_profiles_are_pinned_to_verified_ollama_digests(self):
        self.assertEqual(len(MODEL_SPECS["qwen3:8b-q4_K_M"]["ollama_digest"]), 64)
        self.assertEqual(len(MODEL_SPECS["qwen2.5:7b-instruct-q4_K_M"]["gguf_sha256"]), 64)


if __name__ == "__main__":
    unittest.main()
