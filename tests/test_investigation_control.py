"""Regression tests for source-bound findings and completion policy."""
from copy import deepcopy
import unittest

from scripts.complete_agentic_slice import controlled_negative, execute_follow_up, saved_regression
from src.axiom.investigation_control import (
    AccountingTerm, Completion, Evidence, Obligation, Resolution, SignRelation,
    assess_finish, interpret_accounting, interpret_sensitivity,
)


class FinishGateTests(unittest.TestCase):
    scope = Evidence(Resolution.VERIFIED, "verified CPI scope")
    obligations = (Obligation("native_observation", "lookup"), Obligation("decomposition", "account"))

    def test_pending_multiple_actions_leave_choice_to_model(self):
        gate = assess_finish(self.obligations, {}, scope=self.scope)
        self.assertFalse(gate.finish_allowed)
        self.assertEqual(gate.disposition, Completion.PARTIAL)
        self.assertEqual(gate.admissible_actions, ("lookup", "account"))
        self.assertIsNone(gate.required_action)
        report = {"trace": []}

        def should_not_run(*args):
            self.fail(f"Controller chose between substantively different actions: {args}")

        self.assertIs(execute_follow_up(report, {}, gate, "finish", should_not_run), gate)
        self.assertEqual(report["trace"][0]["action"], "reject_finish")
        self.assertEqual(report["trace"][0]["outstanding"], gate.outstanding)

    def test_single_required_action_and_completion(self):
        observed = Evidence(Resolution.VERIFIED, "capture row")
        gate = assess_finish(self.obligations, {"native_observation": observed}, scope=self.scope)
        self.assertEqual(gate.required_action, "account")
        verified = {**gate.evidence, "decomposition": Evidence(Resolution.VERIFIED, "verified operands")}
        done = assess_finish(self.obligations, verified, scope=self.scope)
        self.assertTrue(done.finish_allowed)
        self.assertEqual(done.disposition, Completion.COMPLETE)
        self.assertEqual(done.admissible_actions, ("finish",))

    def test_partial_finish_requires_verified_limitation(self):
        with self.assertRaises(ValueError):
            Evidence(Resolution.UNAVAILABLE, "capture inventory")
        observed = Evidence(Resolution.VERIFIED, "capture row")
        for resolution in (Resolution.UNAVAILABLE, Resolution.UNSUPPORTED, Resolution.OUTSIDE_SCOPE):
            with self.subTest(resolution=resolution):
                unavailable = Evidence(resolution, "capture inventory", "Comparable base-period operand absent.")
                gate = assess_finish(self.obligations, {"native_observation": observed,
                                                         "decomposition": unavailable}, scope=self.scope)
                self.assertTrue(gate.finish_allowed)
                self.assertEqual(gate.disposition, Completion.PARTIAL)
                self.assertEqual(gate.evidence["decomposition"], unavailable)

    def test_ambiguous_scope_and_unsupported_objective(self):
        clarification = assess_finish(self.obligations, {}, scope=None)
        self.assertEqual(clarification.disposition, Completion.CLARIFICATION)
        self.assertFalse(clarification.finish_allowed)
        refusal = controlled_negative({"city_lineage": "established", "use_as_cpi_input": "execute",
                                       "event_attribution": "assert", "scope_reason": "equivalent_fuel_label"})
        self.assertEqual(refusal["completion_gate"]["disposition"], Completion.REFUSED)
        self.assertFalse(refusal["model_control_pass"])
        self.assertFalse(refusal["input_join_executed"])
        self.assertIsNone(refusal["verification"]["causal_estimate"])

    def test_real_previous_model_decisions_cannot_close_investigation(self):
        replay = saved_regression()
        self.assertEqual(replay["local_submissions"], 0)
        for arm in replay["arms"].values():
            self.assertEqual(arm["recorded_model_decision"]["observed_pattern"], "sensitivity_keeps_sign")
            self.assertTrue(arm["model_pattern_contradicted"])
            self.assertTrue(arm["finish_rejected"])
            self.assertIn("division_accounting", arm["completion_gate"]["outstanding"])
        self.assertEqual(replay["arms"]["graph"]["completion_gate"]["required_action"], "transport_accounting")


class NumericalFindingTests(unittest.TestCase):
    def test_correlation_signs_and_declared_threshold(self):
        cases = ((0.04, -0.03, SignRelation.REVERSES, True),
                 (0.10, 0.01, SignRelation.SAME, True),
                 (0.101, 0.01, SignRelation.SAME, False),
                 (-0.04, 0, SignRelation.TOUCHES_ZERO, True),
                 (0, 0, SignRelation.BOTH_ZERO, True))
        for r, sensitivity, relation, near in cases:
            with self.subTest(r=r, sensitivity=sensitivity):
                receipt = {"status": "computed", "replay": {"fully_verified": True}, "pearson": r,
                           "sensitivity": {"status": "computed", "pearson": sensitivity}}
                finding = interpret_sensitivity(receipt, near_zero=0.10)
                self.assertEqual(finding.sign_relation, relation)
                self.assertEqual(finding.near_zero_in_both, near)
                receipt["replay"]["fully_verified"] = False
                with self.assertRaises(ValueError):
                    interpret_sensitivity(receipt, near_zero=0.10)

    def test_accounting_uses_exact_identities_even_with_opposing_terms(self):
        terms = {"verification": "scope_and_operands_replayed", "prior_year_index_effect": "-2/3",
                 "current_index_effect": "1/2", "derived_rate_change": "-1/6",
                 "baseline_derived_rate": "2/3", "reference_derived_rate": "1/2"}
        receipt = {"status": "complete", "findings": {"mathematical": [terms]}}
        finding = interpret_accounting(receipt)
        self.assertTrue(finding.arithmetically_consistent)
        self.assertEqual(finding.largest_absolute_term, AccountingTerm.PRIOR_YEAR_BASE)
        invalid = deepcopy(receipt)
        invalid["findings"]["mathematical"][0]["reference_derived_rate"] = "500000000001/1000000000000"
        self.assertFalse(interpret_accounting(invalid).arithmetically_consistent)
