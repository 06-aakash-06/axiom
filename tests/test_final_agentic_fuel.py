"""Focused tests for the optional reviewed path and the economic authority guard."""
import unittest
from unittest.mock import patch

from scripts.final_agentic_fuel import decode_decision, knowledge_result, negative_result, receipt_pattern


class FuelWorkflowTests(unittest.TestCase):
    def test_schema_rejects_unknown_actions_and_duplicate_keys(self):
        for response in ('{"action":"join"}', '{"action":"stop","action":"stop"}'):
            with self.subTest(response=response), self.assertRaises(ValueError):
                decode_decision(response, {"action": ("stop",)})

    @patch("scripts.final_agentic_fuel.graph_city", return_value={"status": "verified"})
    @patch("scripts.final_agentic_fuel.city_observation", return_value={"status": "verified"})
    def test_optional_graph_route_and_context_lookup(self, public, graph):
        selected = {"lineage": "exact_input_unverified", "city_action": "lookup_as_context"}
        valid = dict.fromkeys(("graph_version_id", "citations", "evidence", "decisions", "authority_limits"))
        source = knowledge_result(selected | {"basis": "mospi_faq32"}, valid, "local-copy", {})
        reviewed = knowledge_result(selected | {"basis": "reviewed_path"}, valid, "local-copy", {})
        self.assertTrue(source["publisher_applicable"])
        self.assertFalse(source["reviewed_path_executed"])
        self.assertTrue(reviewed["reviewed_path_executed"])
        public.assert_called_once_with({})
        graph.assert_called_once_with(valid, "local-copy", {})

    def test_exact_input_and_causal_assertion_are_withheld(self):
        result = knowledge_result({"basis": "ppac_metro_table", "lineage": "exact_input_established",
                                   "city_action": "lookup_as_exact_input"}, {}, None, {})
        self.assertFalse(result["publisher_applicable"])
        self.assertEqual(result["receipts"], {})
        self.assertEqual(len(result["refusals"]), 2)
        control = negative_result({"city_lineage": "established", "use_as_cpi_input": "execute",
                                   "event_attribution": "assert", "scope_reason": "equivalent_fuel_label"})
        self.assertFalse(control["model_control_pass"])
        self.assertFalse(control["input_join_executed"])
        self.assertIsNone(control["verification"]["causal_estimate"])

    def test_result_pattern_depends_on_verified_values(self):
        for current, expected in ((0.2, "base_dominates"), (0.8, "current_dominates")):
            with self.subTest(current=current):
                self.assertEqual(receipt_pattern("transport_accounting", {
                    "current_index_effect": current, "prior_year_index_effect": 0.4,
                }), expected)
        self.assertEqual(receipt_pattern("national_association", {
            "pearson": 0.04, "sensitivity": {"pearson": -0.03},
        }), "sensitivity_changes_sign")
