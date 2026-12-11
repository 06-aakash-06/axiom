import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from src.axiom.data import QueryError
from src.axiom.graph_reader import (
    build_reader_packet, reader_response_schema, validate_reader_response,
)


ROOT = "term:fixture:tomato"
TARGET = "term:fixture:tomato-price"
EVIDENCE = ("evidence:fixture:tomato", "evidence:fixture:price")
EDGE_ID = "claim-edge:fixture"
PATH_ID = "Pfixture"
VERSION = "graph:fixture-published"
PROJECTION = "projection:fixture"


def _neighborhood(*, status="published", authority="human_reviewed", include_edge=True):
    nodes = [
        {"id": ROOT, "kind": "source_term", "label": "Tomato",
         "attributes": {"dataset": "kerala_des", "native_code": "item-17",
                        "evidence_id": EVIDENCE[0]}},
        {"id": TARGET, "kind": "concept", "label": "Kerala tomato price",
         "attributes": {"definition": "State level tomato price observation",
                        "evidence_id": EVIDENCE[1]}},
    ]
    edge = {
        "id": EDGE_ID, "source": ROOT, "target": TARGET, "relation": "denotes",
        "authority": authority, "status": status, "view": "current",
        "scope": {"geography": ["Kerala"]}, "rationale": "Publisher scoped concept mapping",
        "evidence_ids": EVIDENCE, "claim_id": "claim:fixture",
    }
    edges = [edge] if include_edge else []
    paths = [{
        "path_id": PATH_ID, "root_id": ROOT, "target_id": TARGET,
        "node_ids": (ROOT, TARGET), "edge_ids": (EDGE_ID,),
        "edge_directions": ("forward",),
        "evidence_ids": EVIDENCE, "claim_ids": ("claim:fixture",),
        "authorities": (authority,),
    }] if include_edge else []
    return {
        "root_id": ROOT, "projection_id": PROJECTION, "graph_version_id": VERSION,
        "view": "current", "nodes": nodes, "edges": edges, "paths": paths,
        "gaps": [], "omissions": {
            "reachable_nodes": 2, "included_nodes": 2 if include_edge else 1,
            "omitted_nodes": 0, "reachable_edges": 1 if include_edge else 0,
            "included_edges": len(edges), "omitted_edges": 0,
            "continuation_available": False,
        },
    }


def _evidence_rows(ids, path):
    records = []
    for index, evidence_id in enumerate(ids):
        records.append({
            "id": evidence_id, "dataset": "kerala_des", "capture_id": f"capture-private-{index}",
            "authority": "official_catalogue_metadata", "locator": f"private-locator-{index}",
            "digest": f"private-digest-{index}",
            "content": [["label", "Tomato" if index == 0 else "Tomato (Kg.)"],
                        ["code", f"native-private-{index}"]],
        })
    return tuple(records)


class GraphReaderPacketTests(unittest.TestCase):
    def _build(self, *, status="published", authority="human_reviewed", include_edge=True):
        version = {"id": VERSION, "projection_id": PROJECTION}
        with (
            patch("src.axiom.graph_reader.read_graph_version",
                  side_effect=lambda graph_id=None, path=None: version),
            patch("src.axiom.graph_reader.graph_neighborhood",
                  return_value=_neighborhood(status=status, authority=authority,
                                             include_edge=include_edge)),
            patch("src.axiom.graph_reader.evidence_rows", side_effect=_evidence_rows),
        ):
            return build_reader_packet(
                "Which source-grounded concept connects the root to the price term?",
                root=ROOT, projection_id=PROJECTION, graph_version_id=VERSION,
                path=Path(":memory:"),
            )

    def test_model_packet_omits_exact_native_and_capture_identities(self):
        result = self._build()
        packet_json = json.dumps(result["packet"])
        self.assertIn('"handle": "P0"', packet_json)
        self.assertIn('"handle": "E0"', packet_json)
        self.assertNotIn("term:fixture", packet_json)
        self.assertNotIn("capture-private", packet_json)
        self.assertNotIn("private-locator", packet_json)
        self.assertNotIn("native-private", packet_json)
        self.assertIn("Kerala DES state prices", packet_json)
        self.assertEqual(result["server_bindings"]["graph_version_id"], VERSION)

    def test_only_applicable_ordered_path_and_source_evidence_can_be_cited(self):
        result = self._build()
        packet = result["packet"]
        bindings = result["server_bindings"]
        valid = {
            "status": "answered",
            "path_decisions": [{
                "path_handle": "P0", "evidence_handles": ["E0", "E1"],
                "permitted_use": "metadata_identity_only",
                "next_action": "inspect_native_series", "reason_code": "identity_only",
            }],
        }
        accepted = validate_reader_response(valid, packet, bindings)
        self.assertEqual(accepted["status"], "answered")
        self.assertEqual(accepted["citations"][0]["path_id"], PATH_ID)
        self.assertEqual(accepted["citations"][0]["edge_directions"], ("forward",))
        self.assertEqual({item["evidence_id"] for item in accepted["evidence"]}, set(EVIDENCE))

        wrong_path = {"status": "answered", "path_decisions": [dict(
            valid["path_decisions"][0], path_handle="P9",
        )]}
        with self.assertRaisesRegex(ValueError, "missing or duplicate graph path"):
            validate_reader_response(wrong_path, packet, bindings)
        wrong_evidence = {"status": "answered", "path_decisions": [dict(
            valid["path_decisions"][0], evidence_handles=["E0"],
        )]}
        with self.assertRaisesRegex(ValueError, "incomplete"):
            validate_reader_response(wrong_evidence, packet, bindings)

    def test_reader_requires_every_evidence_handle_for_each_selected_path(self):
        result = self._build()
        invalid = {"status": "answered", "path_decisions": [{
            "path_handle": "P0", "evidence_handles": ["E0"],
            "permitted_use": "metadata_identity_only",
            "next_action": "inspect_native_series", "reason_code": "identity_only",
        }]}
        with self.assertRaisesRegex(ValueError, "incomplete"):
            validate_reader_response(invalid, result["packet"], result["server_bindings"])

    def test_drafts_cannot_be_answered_as_authoritative_knowledge(self):
        result = self._build(status="draft", authority="unpublished_semantic_proposal")
        self.assertEqual(result["packet"]["ordered_paths"], [])
        self.assertEqual(reader_response_schema(result["packet"])["oneOf"][0]["properties"]["status"]["enum"],
                         ["abstain"])
        with self.assertRaises(ValueError):
            validate_reader_response({
                "status": "answered", "path_decisions": [{
                    "path_handle": "P0", "evidence_handles": ["E0"],
                    "permitted_use": "context_only", "next_action": "retain_as_context",
                    "reason_code": "related_context",
                }],
            }, result["packet"], result["server_bindings"])

    def test_semantic_evidence_cannot_escalate_to_causality(self):
        result = self._build()
        invalid = {
            "status": "answered",
            "answer": "The source metadata proves this relationship causes price changes.",
            "path_handles": ["P0"], "evidence_handles": ["E0"],
            "limitations": [],
        }
        with self.assertRaisesRegex(ValueError, "bounded answer/abstention contract"):
            validate_reader_response(invalid, result["packet"], result["server_bindings"])

    def test_reader_use_is_relation_limited_and_facts_are_server_rendered(self):
        result = self._build()
        invalid = {"status": "answered", "path_decisions": [{
            "path_handle": "P0", "evidence_handles": ["E0", "E1"],
            "permitted_use": "block_direct_join", "next_action": "exclude_direct_join",
            "reason_code": "direct_join_blocked",
        }]}
        with self.assertRaisesRegex(ValueError, "requires a published distinct_from"):
            validate_reader_response(invalid, result["packet"], result["server_bindings"])

        accepted = validate_reader_response({"status": "answered", "path_decisions": [{
            "path_handle": "P0", "evidence_handles": ["E0", "E1"],
            "permitted_use": "metadata_identity_only",
            "next_action": "inspect_native_series", "reason_code": "identity_only",
        }]}, result["packet"], result["server_bindings"])
        self.assertEqual(accepted["decisions"][0]["facts"][0]["subject"], "Tomato")
        self.assertEqual(accepted["decisions"][0]["facts"][0]["object"], "Kerala tomato price")
        self.assertFalse(accepted["authority_limits"]["statistical_association_authorized"])
        self.assertNotIn("answer", accepted)

    def test_reader_abstention_is_reason_coded(self):
        result = self._build(include_edge=False)
        accepted = validate_reader_response({
            "status": "abstain", "reason_code": "no_published_path",
            "missing_evidence_handles": [],
        }, result["packet"], result["server_bindings"])
        self.assertEqual(accepted["status"], "abstain")
        self.assertEqual(accepted["reason_code"], "no_published_path")

    def test_historical_graph_versions_are_rejected_for_authoritative_reading(self):
        current = {"id": "graph:current", "projection_id": PROJECTION}
        historical = {"id": VERSION, "projection_id": PROJECTION}
        with patch("src.axiom.graph_reader.read_graph_version",
                   side_effect=lambda graph_id=None, path=None: (
                       historical if graph_id == VERSION else current
                   )):
            with self.assertRaisesRegex(QueryError, "current published version"):
                build_reader_packet(
                    "Question", root=ROOT, projection_id=PROJECTION,
                    graph_version_id=VERSION, path=":memory:",
                )


if __name__ == "__main__":
    unittest.main()
