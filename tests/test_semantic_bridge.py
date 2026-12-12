"""Offline contracts. Any review here applies only to test-created fixture verdicts."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from src.axiom import methodology
from src.axiom.graph_reader import build_reader_packet, validate_reader_response
from src.axiom.semantic_bridge import (
    FUEL_QUESTION, PRIMARY_MODEL, MeteredLocal, build_frame, budget,
    _render_scope_verdict, exact_choice, execute_reader_source_inspection, investigate,
)
from src.axiom.semantic_governance import review_claim
from src.axiom.semantic_projection import project
from src.axiom.semantic_store import graph_version
from src.discovery.fixtures import ROOT, STORE as CPI_STORE
from src.discovery.model import ModelCall


class BridgeContracts(unittest.TestCase):
    def test_typed_verdict_preserves_model_facets_and_rejects_unsupported_claims(self):
        left = {"measure": "index", "unit": "index_point", "frequency": "monthly",
                "transaction_stage": "not_applicable"}
        right = {"measure": "price", "unit": "INR/kg", "frequency": "monthly",
                 "transaction_stage": "retail"}
        evidence = {"S1": {"content": left}, "S2": {"content": right}}
        original = {"relation": "distinct_from", "left_scope": "S1", "right_scope": "S2",
                    "basis": ["unit"], "rejected_alternative": "direct_substitution",
                    "unresolved": "input_lineage", "next_action": "exclude_direct_join"}
        rendered = _render_scope_verdict(original, evidence)
        self.assertEqual(rendered["basis"], ["unit"])
        self.assertIn("index_point versus INR/kg", rendered["interpretation"])
        self.assertNotIn("interpretation", original)
        for invalid in ({"basis": ["frequency"]}, {"basis": ["unit", "unit"]},
                        {"rejected_alternative": "documented_input_lineage"},
                        {"unresolved": "transaction_stage"}, {"right_scope": "none"}):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                _render_scope_verdict({**original, **invalid}, evidence)

    def test_choice_entire_action_and_whitespace(self):
        self.assertEqual(exact_choice(" \tC1\r\n", ("C1", "abstain")), "C1")
        for bad in ('"C1"', "**C1**", "C1 C2", "C100", "C1\u00a0"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                exact_choice(bad, ("C1", "abstain"))

    def test_budget_persists_failed_provider_without_retry(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "semantic.sqlite"
            provider = MeteredLocal(path, "reader_before", "reader:fixture")
            with patch("src.discovery.model.Ollama.propose", side_effect=OSError("unavailable")) as call:
                with self.assertRaises(OSError):
                    provider.propose("fixture", None)
                with self.assertRaisesRegex(ValueError, "budget exhausted"):
                    provider.propose("fixture", None)
            self.assertEqual(call.call_count, 1)
            self.assertEqual(budget(path)["reader_before"]["submitted_or_reserved"], 1)
            self.assertEqual(provider.receipts[0]["status"], "failed")

    def test_publisher_scope_does_not_match_cross_wired_fuel(self):
        good = {"dataset": "cpi", "code": "07.2.2.2.1.01"}
        ppac = {"dataset": "ppac", "code": "petrol"}
        self.assertTrue(methodology.matched_fuel(good, ppac))
        self.assertFalse(methodology.matched_fuel(good, {**ppac, "code": "diesel"}))
        self.assertFalse(methodology.matched_fuel(ppac, good))
        self.assertFalse(methodology.matched_fuel({**good, "code": "07.2.2.2"}, ppac))


@unittest.skipUnless(CPI_STORE.is_file() and (ROOT / "data/raw/publications/retail_sample.pdf").is_file(),
                     "Pinned CPI and PPAC captures required for native binding checks.")
class BridgeWorkbench(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory = TemporaryDirectory()
        cls.addClassCleanup(cls.directory.cleanup)
        cls.path = Path(cls.directory.name) / "semantic.sqlite"
        project(path=cls.path)
        cls.frame = build_frame(FUEL_QUESTION, "evidence", path=cls.path)
        cls.root = cls.frame["menu"][0]["endpoints"][0]["id"]
        cls.ids = [term["id"] for term in cls.frame["menu"][0]["endpoints"]]

    def test_evidence_fallback_and_passage_counts(self):
        result = investigate(self.frame, path=self.path)
        self.assertEqual(result["disposition"], "evidence_workspace")
        self.assertEqual(result["receipts"], [])
        self.assertEqual(result["tool_calls"], 3)
        self.assertEqual(len(result["evidence"]), 4)
        self.assertFalse(result.get("claim"))

    def test_foreign_endpoint_and_unsupported_measure_are_refused(self):
        with self.assertRaisesRegex(ValueError, "two terms"):
            build_frame(FUEL_QUESTION, "guided", path=self.path, endpoints=(self.root, "foreign"))
        with self.assertRaisesRegex(ValueError, "exact scope again"):
            investigate({**self.frame, "graph_version": "graph:foreign"}, path=self.path)

    def test_same_typed_source_claim_governance_and_reader_replay(self):
        version = graph_version(path=self.path)
        original = build_reader_packet(FUEL_QUESTION, root=self.root, projection_id=version["projection_id"],
                                       graph_version_id=version["id"], path=self.path)
        frame = build_frame(FUEL_QUESTION, "methodology", path=self.path, endpoints=self.ids)
        verdict = {
            "relation": methodology.RELATION,
            "left_scope": "S1", "right_scope": "S2",
            "left_document": "S3", "right_document": "S4",
            "interpretation": "Fixture: Consult PPAC as the publisher named in the CPI methodology.",
            "alternative": "Fixture: The specific public table could differ from the inputs used.",
            "uncertainty": "Fixture: Individual input observations and aggregation weights are unknown.",
            "next_action": "inspect_source",
        }

        def fixture(decision):
            call = ModelCall(json.dumps(decision), 0, 0, 0, 0, finish_reason="stop", done=True,
                             model_identity=PRIMARY_MODEL)
            with patch("src.discovery.model.Ollama.propose", return_value=call):
                return investigate(frame, path=self.path, allocation="primary")

        for bad, error in (({"left_document": "S99"}, "enum"),
                           ({"right_document": "none"}, "both official"),
                           ({"relation": "causes"}, "enum")):
            with self.subTest(bad=bad):
                result = fixture({**verdict, **bad})
                self.assertEqual(result["disposition"], "failed")
                self.assertIn(error, result["reason"])
        result = fixture(verdict)
        self.assertEqual(result["disposition"], "reviewable_candidate", result.get("reason"))
        claim_id = result["claim"]["claim_id"]
        pending = build_reader_packet(FUEL_QUESTION, root=self.root,
                                      projection_id=version["projection_id"],
                                      graph_version_id=version["id"], path=self.path)
        self.assertNotIn(claim_id, pending["server_bindings"]["claim_ids"])
        self.assertEqual(original["server_bindings"]["claim_ids"], pending["server_bindings"]["claim_ids"])
        with self.assertRaises(PermissionError):
            review_claim(claim_id, "publish", "simulated review", version["id"],
                         reviewer="non-operator", path=self.path)
        with self.assertRaises(ValueError):
            review_claim(claim_id, "publish", "simulation of stale authorization", "graph:stale",
                         path=self.path)
        final = review_claim(claim_id, "publish", "Fixture-only publication of a synthetic model response.",
                             version["id"], path=self.path)
        with self.assertRaisesRegex(ValueError, "current published version"):
            build_reader_packet(FUEL_QUESTION, root=self.root, projection_id=version["projection_id"],
                                graph_version_id=version["id"], path=self.path)
        published = build_reader_packet(FUEL_QUESTION, root=self.root,
                                        projection_id=version["projection_id"],
                                        graph_version_id=final, path=self.path)
        server = published["server_bindings"]
        handle = next(key for key, item in server["paths"].items() if claim_id in item["claim_ids"])
        action = {"status": "answered", "path_decisions": [
            {"path_handle": handle, "permitted_use": "context_only", "next_action": "inspect_native_series"}
        ]}
        reader = validate_reader_response(action, published["packet"], server)
        result = execute_reader_source_inspection({**reader, "server_bindings": server}, path=self.path)
        self.assertEqual(result["status"], "verified")
        self.assertEqual(result["unit"], "INR/litre")
        self.assertEqual(result["claim_id"], claim_id)
