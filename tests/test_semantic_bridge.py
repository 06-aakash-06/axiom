"""Offline contracts. Any review here applies only to test-created fixture verdicts."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from src.axiom import methodology
from src.axiom.amendment_reader import freeze_reader, run_reader
from src.axiom.claim_amendment import prepare_amendment
from src.axiom.semantic_contracts import Claim, Obligation
from src.axiom.semantic_store import get_claim, reader as store_reader, save_claim
from src.axiom.graph_reader import build_reader_packet, validate_reader_response
from src.axiom.semantic_bridge import (
    FUEL_QUESTION, PRIMARY_MODEL, MeteredLocal, build_frame, budget,
    exact_choice, execute_reader_source_inspection, investigate,
)
from src.axiom.semantic_governance import review_claim, validate_claim
from src.axiom.semantic_projection import project
from src.axiom.semantic_store import graph_version
from src.discovery.fixtures import ROOT, STORE as CPI_STORE
from src.discovery.model import ModelCall


class BridgeContracts(unittest.TestCase):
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
        parent = get_claim(claim_id, self.path)
        amendment = prepare_amendment(claim_id, path=self.path)
        successor = amendment["claim"]
        self.assertEqual(get_claim(claim_id, self.path), parent)
        self.assertEqual(successor["predecessor"], claim_id)
        self.assertEqual(successor["version"], parent["version"] + 1)
        self.assertNotEqual(successor["id"], parent["id"])
        self.assertEqual(amendment["predecessor"]["rationale"], parent["rationale"])
        successor_scope = dict(json.loads(successor["scope"]))
        self.assertIn("unverified", successor_scope["lineage"])
        self.assertIn("series_id", json.loads(successor_scope["object_binding"]))

        wrong = Claim.create(
            successor["run_id"], successor["subject_id"], successor["relation"], successor["object_id"],
            scope=(successor_scope | {"lineage": "verified city input"}).items(),
            rationale="The Chennai PPAC series is used in the CPI observation.",
            evidence_ids=json.loads(successor["evidence_ids"]),
            obligations=tuple(Obligation(**item) for item in json.loads(successor["obligations"])),
            version=successor["version"], predecessor=claim_id,
        )
        save_claim(wrong, self.path)
        self.assertFalse(validate_claim(wrong.id, version["projection_id"], path=self.path)[0])
        with self.assertRaisesRegex(ValueError, "review digest"):
            review_claim(successor["id"], "publish", "Fixture only.", version["id"], path=self.path)
        plan = self.path.parent / "reader.json"
        freeze_reader(self.path, successor["id"], plan)
        public_action = {"status": "public_source_only", "action": "S0"}
        call = ModelCall(json.dumps(public_action), 0, 0, 0, 0, finish_reason="stop", done=True,
                         model_identity=PRIMARY_MODEL)
        with patch("src.discovery.model.Ollama.propose", return_value=call):
            baseline = run_reader(self.path, plan, "before")
        self.assertEqual(baseline["downstream"]["status"], "verified")
        with self.assertRaisesRegex(ValueError, "single|isolated human-approved"):
            run_reader(self.path, plan, "after")

        final = review_claim(successor["id"], "publish", "Fixture-only approval of the scoped amendment.",
                             version["id"], path=self.path, review_digest=amendment["review_digest"])
        self.assertEqual(graph_version(version["id"], self.path)["edges_json"], version["edges_json"])
        self.assertEqual(graph_version(final, self.path)["parent_id"], version["id"])
        self.assertEqual(get_claim(claim_id, self.path), parent)
        self.assertEqual(dict(graph_version(final, self.path)["edges_json"])[successor["id"]], "published")
        with store_reader(self.path) as db:
            self.assertEqual(db.execute("SELECT review_digest FROM amendment_review_receipt").fetchone()[0],
                             amendment["review_digest"])
        with self.assertRaisesRegex(ValueError, "current published version"):
            build_reader_packet(FUEL_QUESTION, root=self.root, projection_id=version["projection_id"],
                                graph_version_id=version["id"], path=self.path)
        frozen = json.loads(plan.read_text())
        published = build_reader_packet(graph_version_id=final, path=self.path, **frozen["config"])
        self.assertEqual(baseline["result"]["packet"]["public_source_context"],
                         published["packet"]["public_source_context"])
        server = published["server_bindings"]
        handle = next(key for key, item in server["paths"].items() if successor["id"] in item["claim_ids"])
        action = {"status": "answered", "path_decisions": [
            {"path_handle": handle, "permitted_use": "context_only", "next_action": "inspect_native_series"}
        ]}
        with self.assertRaisesRegex(ValueError, "path"):
            validate_reader_response({"status": "answered", "path_decisions": [
                {**action["path_decisions"][0], "path_handle": "P999"}]}, published["packet"], server)
        reader = validate_reader_response(action, published["packet"], server)
        result = execute_reader_source_inspection({**reader, "server_bindings": server}, path=self.path)
        self.assertEqual(result["status"], "verified")
        self.assertEqual(result["unit"], "INR/litre")
        self.assertEqual(result["claim_id"], successor["id"])
        call.response = json.dumps(action)
        with patch("src.discovery.model.Ollama.propose", return_value=call):
            after = run_reader(self.path, plan, "after")
        self.assertEqual(after["downstream"]["claim_id"], successor["id"])
        self.assertEqual(after["result"]["citations"][0]["claim_ids"], (successor["id"],))
