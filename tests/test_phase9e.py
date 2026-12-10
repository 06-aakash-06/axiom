import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from src.axiom.data import QueryError
from src.axiom.discovery_workflow import DiscoveryCoordinator
from src.axiom.exploratory_graph import build_exploratory_graph
from src.axiom.local_ui import _same_decomposition_identity, page
from src.axiom.semantic_decisions import (
    OUTPUT_BUDGETS, PROMPT_CHARACTER_BUDGET, decision_schema,
    enforce_mechanism_scope, parse_decision,
    validate_source_assertions,
)
from src.axiom.semantic_store import now, writer


class Phase9ESemanticContractTests(unittest.TestCase):
    def setUp(self):
        self.handles = {"candidates": ("C0",), "terms": (), "evidence": ("E0", "D0"),
                        "bindings": ("B0", "B1"), "receipts": ("R0",)}

    def test_hypothesis_compiles_endpoints_deterministically_and_preserves_explicit_unknowns(self):
        candidate = SimpleNamespace(id="investigation:selected")
        context = {"candidate": candidate, "left": {"label": "CPI Tomato"},
                   "right": {"label": "Kerala DES Tomato (Kg.)"}}
        model_decision = {
            "status": "proposed", "statement": "Selected monthly movements may co-move.",
            "direction": "positive", "mechanism_hypothesis": "A shared market shock may affect both.",
            "rival_explanation": "Seasonal demand may explain both.",
            "discriminating_observable": "A monthly local transport cost series.",
            "variables": [
                {"kind": "selected_operand", "operand_ref": "B0", "economic_role": "index"},
                {"kind": "missing", "name": "transport cost", "measure": "INR per tonne",
                 "grain": "monthly Kerala", "economic_role": "possible common driver"},
            ], "source_assertions": [], "domain_prior": "Market costs may affect both series.",
        }
        coordinator = DiscoveryCoordinator(catalogue=object())
        compiled = coordinator._compile_hypothesis_decision(
            model_decision, context, {candidate.id: "C0"}, (),
        )
        self.assertEqual((compiled["left_binding"], compiled["right_binding"]), ("B0", "B1"))
        self.assertEqual(compiled["variables"][0]["binding_handle"], "B0")
        self.assertEqual(compiled["variables"][1]["binding_state"], "unbound")
        self.assertIsNone(compiled["variables"][1]["binding_handle"])
        self.assertEqual(compiled["variables"][1]["measure"], "INR per tonne")
        self.assertEqual(compiled["source_assertion_review"],
                         "applicability validated; entailment unassessed")
        self.assertEqual(enforce_mechanism_scope(compiled, selected_bindings=("B0", "B1"))["status"],
                         "accepted")

    def test_unresolved_followup_cannot_be_silently_compiled_from_a_handle(self):
        candidate = SimpleNamespace(id="investigation:selected")
        context = {"candidate": candidate, "left": {"label": "CPI Tomato"},
                   "right": {"label": "Kerala DES Tomato (Kg.)"}}
        model_decision = {"status": "proposed", "statement": "A relation may exist.",
                          "direction": "either", "mechanism_hypothesis": "A mechanism is possible.",
                          "rival_explanation": "A rival is possible.",
                          "discriminating_observable": "Measure the missing quantity.",
                          "variables": [{"kind": "qualified_followup", "candidate_ref": "C0",
                                         "economic_role": "control"}],
                          "source_assertions": [], "domain_prior": ""}
        with self.assertRaises(QueryError):
            DiscoveryCoordinator(catalogue=object())._compile_hypothesis_decision(
                model_decision, context, {candidate.id: "C0"}, (),
            )

    def test_source_assertions_check_evidence_type_and_exact_identity_applicability(self):
        identity = {"handle": "E0", "kind": "native_identity",
                    "authority": "captured_source_term_metadata", "literal_label": "Tomato",
                    "native_code": "08.1"}
        valid = {"source_assertions": [{"claim": "The native CPI term is Tomato.",
                                        "evidence_handle": "E0", "support_type": "native_identity"}]}
        validate_source_assertions(valid, [identity])
        wrong_term = {"source_assertions": [{"claim": "The native series is Rice.",
                                             "evidence_handle": "E0", "support_type": "native_identity"}]}
        with self.assertRaisesRegex(ValueError, "does not apply"):
            validate_source_assertions(wrong_term, [identity])
        forged_role = {"source_assertions": [{"claim": "Tomato production caused monthly prices.",
                                              "evidence_handle": "E0", "support_type": "mechanism_evidence"}]}
        with self.assertRaisesRegex(ValueError, "not applicable"):
            validate_source_assertions(forged_role, [identity])

    def test_refinement_schema_requires_explicit_new_evidence_effect_and_receipt(self):
        schema = decision_schema("refinement", self.handles)
        self.assertIn("source_assertions", schema["required"])
        decision = {"disposition": "maintain", "statement": "Retain a limited hypothesis.",
                    "mechanism_hypothesis": "The new result does not distinguish mechanisms.",
                    "evidence_handles": [], "source_assertions": [], "receipt_handles": ["R0"],
                    "new_evidence_effect": "The qualified rival has a similar positive relationship.",
                    "reason": "This matched comparator weakens a commodity-specific reading."}
        self.assertEqual(parse_decision(json.dumps(decision), "refinement", self.handles), decision)
        decision["receipt_handles"] = ["R9"]
        with self.assertRaises(ValueError):
            parse_decision(json.dumps(decision), "refinement", self.handles)

    def test_action_budgets_and_hypothesis_citations_are_bounded(self):
        schema = decision_schema("hypothesis", self.handles)
        proposed = schema["oneOf"][0]
        self.assertEqual(proposed["properties"]["source_assertions"]["maxItems"], 2)
        self.assertEqual(OUTPUT_BUDGETS["hypothesis"], 960)
        self.assertEqual(OUTPUT_BUDGETS["refinement"], 800)
        self.assertEqual(PROMPT_CHARACTER_BUDGET, 11_000)

    def test_selection_cannot_name_a_candidate_outside_the_exposed_menu(self):
        decision = {"choice": "C9", "reason": "Select the unexplored pair.",
                    "test_question": "Compare its monthly changes."}
        with self.assertRaisesRegex(ValueError, "Invalid selection value for choice"):
            parse_decision(json.dumps(decision), "selection", self.handles)


class DecompositionAdapterTests(unittest.TestCase):
    def test_cpi_rate_bridges_only_to_same_native_item_and_scope_index(self):
        rate = SimpleNamespace(dataset="cpi", code="01.1.7.2.1.01", geography="Kerala",
                               population="Rural", frequency="monthly", base_year="2024",
                               measure="yoy", unit="percent_yoy")
        index = SimpleNamespace(**{**vars(rate), "measure": "index", "unit": "index_point"})
        self.assertTrue(_same_decomposition_identity(index, rate))
        self.assertFalse(_same_decomposition_identity(
            SimpleNamespace(**{**vars(index), "population": "Combined"}), rate,
        ))
        self.assertFalse(_same_decomposition_identity(
            SimpleNamespace(**{**vars(index), "geography": "Tamil Nadu"}), rate,
        ))


class DiscoveryApplicationTests(unittest.TestCase):
    def test_result_view_shows_unvisited_coverage_sensitivity_and_replay(self):
        state = {"result": {
            "run_id": "run:test", "question": "Compare Kerala CPI items",
            "execution_kind": "live_local_pinned_sources", "status": "partial",
            "final_disposition": "unresolved", "scope": ("state_or_ut", "India", "Kerala"),
            "agent_mode": "deterministic_fallback", "model_calls": 0,
            "coverage": {"full_pair_evaluations": 9, "full_pair_limit": 12,
                         "lag_cells_used": 9, "lag_cell_limit": 36,
                         "unvisited_eligible_pairs": 7, "unvisited_descriptor_pairs": 1,
                         "outside_frontier_coverage": "unknown"},
            "results": [{
                "operands": {"left": {"dataset": "cpi", "label": "Tomato"},
                             "right": {"dataset": "cpi", "label": "Brinjal"}},
                "profile_id": "monthly_index_change_short_v1",
                "relationship_class": "within_source_shared_capture",
                "classification": "weak_positive", "pearson": 0.26,
                "usable_paired_changes": 21,
                "sensitivity": {"pearson": 0.11, "excluded_month": "2025-11"},
                "stability": "sensitivity_magnitude_instability",
                "replay_receipt": {"status": "verified", "source_verified": True},
            }],
        }}
        with patch("src.axiom.local_ui.reader") as store_reader:
            store_reader.return_value.__enter__.return_value.execute.return_value = []
            html = page("/discovery", {}, SimpleNamespace(namespace="test"), state)
        self.assertIn("9/12 pair evaluations", html)
        self.assertIn("7 eligible pairs left unvisited", html)
        self.assertIn("1 descriptor opportunities unvisited", html)
        self.assertIn("leave-one-out r=0.1100 (2025-11)", html)
        self.assertIn("sensitivity_magnitude_instability", html)
        self.assertIn("verified · captured artifact True", html)


class ExploratoryGraphTests(unittest.TestCase):
    def test_graph_separates_replayed_relationship_from_semantic_authority(self):
        with TemporaryDirectory() as temporary:
            path = Path(temporary) / "semantic.sqlite"
            timestamp = now()
            series = {"dataset": "cpi", "series_id": "series-1", "capture_id": "capture-1",
                      "selector": {"measure": "index"}, "descriptor_digest": "d" * 64,
                      "term_id": "term:1"}
            with writer(path) as db:
                db.execute("INSERT INTO projection VALUES (?,?,?,?,?,?,?,?)",
                           ("projection:test", 1, timestamp, "p" * 64, "[]", 1, 0, "[]"))
                db.execute("INSERT INTO evidence VALUES (?,?,?,?,?,?,?)",
                           ("evidence:1", "cpi", "capture-1", "official", "catalogue", "e" * 64, "private"))
                db.execute("INSERT INTO source_term VALUES (?,?,?,?,?,?,?,?,?)",
                           ("projection:test", "term:1", "cpi", "native", "01", "Tomato", None,
                            "{}", "evidence:1"))
                db.execute("INSERT INTO native_binding VALUES (?,?,?,?,?,?,?)",
                           ("projection:test", "term:1", "cpi", "series-1", "capture-1",
                            json.dumps({"measure": "index"}), "d" * 64))
                db.execute("INSERT INTO semantic_run VALUES (?,?,?,?,?,?,?,?)",
                           ("run:test", "projection:test", "focused", "{}", "{}", timestamp,
                            "complete", ""))
                db.execute("INSERT INTO investigation_candidate VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                           ("candidate:1", "run:test", "projection:test", "frontier",
                            json.dumps(series), json.dumps({**series, "dataset": "des", "series_id": "series-2"}),
                            "cpi_des_price_change_short_v1", "{}", "{}", "{}", None, None,
                            "eligible", "[]", timestamp))
                db.execute("INSERT INTO investigation_hypothesis VALUES (?,?,?,?,?,?,?,?)",
                           ("hypothesis:1", "run:test", "projection:test", 1, None,
                            json.dumps({"id": "hypothesis:1", "candidate_id": "candidate:1",
                                        "statement": "A descriptive relation may exist.",
                                        "mechanism_hypothesis": "Unresolved.", "variables": []}),
                            "proposed", timestamp))
                db.execute("INSERT INTO investigation_plan VALUES (?,?,?,?,?,?)",
                           ("plan:1", "candidate:1", json.dumps({"profile_id": "test"}),
                            json.dumps({"lag_results": [{"lag_months": 0,
                                                          "usable_paired_changes": 8,
                                                          "pearson": 0.7}],
                                        "source_verification": {"status": "verified"}}),
                            json.dumps({"fully_verified": True, "status": "verified"}), timestamp))
            graph = build_exploratory_graph(run_id="run:test", limit=20, path=path)
            relationship = next(node for node in graph["nodes"]
                                if node["kind"] == "descriptive_relationship")
            hypothesis = next(node for node in graph["nodes"]
                              if node["kind"] == "mechanism_hypothesis")
            self.assertEqual(relationship["status"], "replayed_descriptive")
            self.assertFalse(relationship["is_semantic_or_causal"])
            self.assertEqual(hypothesis["authority"], "exploratory_hypothesis")
            self.assertTrue(graph["read_only"])
            self.assertFalse(graph["causal_or_semantic_promotion"])


if __name__ == "__main__":
    unittest.main()
