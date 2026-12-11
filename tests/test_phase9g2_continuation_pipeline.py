"""Offline pipeline proof on captured metadata and an isolated temporary graph."""
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import unittest

from src.axiom.graph_neighborhood import graph_neighborhood
from src.axiom.graph_reader import (
    build_reader_packet, reader_response_schema, validate_reader_response,
)
from src.axiom.semantic_agent import SemanticAgents
from src.axiom.semantic_graph import NativeSemanticGraph
from src.axiom.semantic_governance import review_claim, validate_claim
from src.axiom.semantic_projection import project
from src.axiom.semantic_store import graph_version, projection_terms
from src.discovery.model import ModelCall
from src.discovery.fixtures import STORE as CPI_STORE
from src.axiom.economic_store import STORE as ECONOMIC_STORE


class _FixtureProvider:
    def __init__(self, responses, model):
        self.responses = list(responses)
        self.model = model
        self.calls = 0

    def propose(self, prompt, schema):
        value = self.responses.pop(0)
        response = value(prompt, schema) if callable(value) else value
        self.calls += 1
        return ModelCall(
            response=response, input_tokens=500, output_tokens=100, elapsed_s=0.01,
            billed_usd=0, finish_reason="stop", done=True, model_identity=self.model,
            requested_output_tokens=768, requested_context_tokens=8192,
            provider_metadata={"fixture": True},
        )


@unittest.skipUnless(CPI_STORE.is_file() and ECONOMIC_STORE.is_file(),
                     "Pinned captured economic inputs are unavailable.")
class ContinuationPipelinePreflightTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "semantic.sqlite"
        self.receipt, self.coverage = project(path=self.path)
        self.terms = projection_terms(self.receipt.id, self.path)

    @staticmethod
    def _select_pair(prompt, schema):
        page = json.loads(prompt.rsplit("Catalogue page: ", 1)[1])
        terms = page["terms"]
        agriculture = next(item["term_handle"] for item in terms
                           if item["label"] == "Ginger" and item["publisher"] == "Kerala agriculture")
        cpi = next(item["term_handle"] for item in terms
                   if item["label"] == "Ginger" and item["publisher"] == "MoSPI CPI")
        return json.dumps({"action": "compare_terms", "left_term_handle": agriculture,
                           "right_term_handle": cpi})

    @staticmethod
    def _assess_pair(prompt, schema):
        proposal = schema["anyOf"][0]
        terms = proposal["properties"]["subject"]["enum"]
        evidence = proposal["properties"]["evidence_handles"]["items"]["enum"]
        citations = list(evidence[:2])
        return json.dumps({
            "action": "propose", "subject": terms[0], "relation": "related_to",
            "object": terms[1],
            "interpretation": "Both publisher terms refer to ginger as an economic crop family; one is a CPI item and the other exposes crop measures, so this contextual relation does not imply equivalent observations.",
            "evidence_handles": citations,
            "supported_obligations": [
                {"name": "relationship_basis", "evidence_handles": citations},
                {"name": "non_equivalence_check", "evidence_handles": citations},
            ],
            "distinctions": ["CPI item scope differs from area, production and yield measures."],
            "alternatives": ["The shared label may be lexical rather than a useful shared concept."],
            "missing_evidence": ["A direct cross-publisher concept definition."],
        })

    def test_agent_to_human_fixture_publication_to_reader_on_captured_data(self):
        explorer = _FixtureProvider([self._select_pair, self._assess_pair], "offline-explorer-fixture")
        adjudicator = _FixtureProvider([
            json.dumps({"decision": "request_counterexample", "term_handle": "T0",
                        "facet": "measure", "reason": "Inspect the crop measure scope."}),
            json.dumps({"decision": "unresolved",
                        "reason": "The metadata supports a contextual crop relation but not observation equivalence."}),
        ], "offline-adjudicator-fixture")
        result = SemanticAgents(explorer, adjudicator, path=self.path).run(
            self.receipt.id, mode="targeted", query="ginger", max_calls=6,
            max_tools=12, batches=1, strategy="pairwise", stop_after_first_claim=True,
            compact_workspace=True,
        )
        self.assertEqual(result.status, "complete", result.failures)
        self.assertEqual(result.model_calls, 4)
        self.assertEqual((explorer.calls, adjudicator.calls), (2, 2))
        self.assertEqual(len(result.claims), 1)
        claim = result.claims[0]
        self.assertEqual(claim["relation"], "related_to")
        self.assertEqual(claim["current_status"], "unresolved")

        stored = NativeSemanticGraph(self.receipt.id, path=self.path).claim(claim["id"])
        valid, reason = validate_claim(claim["id"], self.receipt.id, path=self.path)
        self.assertTrue(valid, reason)
        self.assertEqual(set(stored["evidence_ids"]),
                         {evidence_id for item in stored["obligations"]
                          if item["status"] == "model_asserted"
                          for evidence_id in item["evidence_ids"]})
        with self.assertRaises(PermissionError):
            review_claim(claim["id"], "publish", "fixture", graph_version(path=self.path)["id"],
                         reviewer="not-the-local-operator", path=self.path)
        with self.assertRaises(ValueError):
            review_claim(claim["id"], "publish", "stale fixture", "graph:stale",
                         path=self.path)

        before = graph_version(path=self.path)
        before_view = graph_neighborhood(
            claim["subject_id"], projection_id=self.receipt.id,
            graph_version_id=before["id"], path=self.path,
        )
        self.assertFalse(any(edge["claim_id"] == claim["id"] for edge in before_view["edges"]))
        published_version = review_claim(
            claim["id"], "publish", "Isolated offline governance fixture only.", before["id"],
            path=self.path,
        )
        after_view = graph_neighborhood(
            claim["subject_id"], projection_id=self.receipt.id,
            graph_version_id=published_version, path=self.path,
        )
        edge = next(edge for edge in after_view["edges"] if edge["claim_id"] == claim["id"])
        node_ids = {node["id"] for node in after_view["nodes"]}
        self.assertTrue({edge["source"], edge["target"]} <= node_ids)
        self.assertEqual(edge["status"], "published")
        path_record = next(item for item in after_view["paths"]
                           if claim["id"] in item["claim_ids"])
        self.assertEqual(path_record["node_ids"][0], claim["subject_id"])
        self.assertEqual(set(path_record["evidence_ids"]), set(stored["evidence_ids"]))

        question = "What metadata relationship connects the CPI Ginger item and the Kerala crop term?"
        packet_result = build_reader_packet(
            question, root=claim["subject_id"], projection_id=self.receipt.id,
            graph_version_id=published_version, path=self.path,
        )
        packet = packet_result["packet"]
        schema = reader_response_schema(packet)
        self.assertTrue(packet["ordered_paths"], packet_result["neighborhood"])
        valid_reader = {
            "status": "answered",
            "path_decisions": [{
                "path_handle": packet["ordered_paths"][0]["handle"],
                "evidence_handles": packet["ordered_paths"][0]["evidence_handles"],
                "permitted_use": "context_only", "next_action": "inspect_native_series",
                "reason_code": "related_context",
            }],
        }
        accepted = validate_reader_response(valid_reader, packet, packet_result["server_bindings"])
        self.assertEqual(accepted["status"], "answered")
        self.assertEqual(accepted["citations"][0]["path_id"],
                         packet_result["server_bindings"]["paths"]
                         [valid_reader["path_decisions"][0]["path_handle"]]["path_id"])
        self.assertIn("answered", json.dumps(schema))
        invalid_reader = {"status": "answered", "path_decisions": [dict(
            valid_reader["path_decisions"][0], path_handle="P999",
        )]}
        with self.assertRaises(ValueError):
            validate_reader_response(invalid_reader, packet, packet_result["server_bindings"])


if __name__ == "__main__":
    unittest.main()
