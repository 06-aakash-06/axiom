import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from src.axiom.data import QueryError
from src.axiom.graph_neighborhood import graph_neighborhood
from src.axiom.semantic_ontology import Edge, Kind, Node, Ontology, Relation


class ConnectedGraphNeighborhoodTests(unittest.TestCase):
    projection_id = "projection:test"
    graph_id = "graph:test"

    def _query(self, nodes, edges, **kwargs):
        ontology = Ontology(nodes, edges)
        claims = kwargs.pop("claims", {})
        snapshot_edges = kwargs.pop("snapshot_edges", [])
        graph = SimpleNamespace(ontology=ontology, projection_id=self.projection_id,
                                path=":memory:", claim=lambda claim_id: claims.get(claim_id))
        version = {"id": self.graph_id, "projection_id": self.projection_id,
                   "edges_json": snapshot_edges}
        active = {**version, "edges_json": snapshot_edges}
        with patch("src.axiom.graph_neighborhood.NativeSemanticGraph", return_value=graph), \
             patch("src.axiom.graph_neighborhood.read_graph_version",
                   side_effect=lambda graph_id=None, path=None: version if graph_id else active), \
             patch("src.axiom.graph_neighborhood._latest_claim_reason", return_value=""), \
             patch("src.axiom.graph_neighborhood._claim_references", return_value={}):
            return graph_neighborhood(
                kwargs.pop("root", nodes[0].id), projection_id=self.projection_id,
                graph_version_id=self.graph_id, path=":memory:", **kwargs,
            )

    def test_native_identity_alias_returns_a_contiguous_depth_three_path(self):
        nodes = [Node("term:cpi:01", Kind.SOURCE_TERM, "CPI item",
                      attributes=(("dataset", "cpi"), ("namespace", "mospi"), ("native_code", "01"))),
                 Node("native-series:one", Kind.NATIVE_SERIES, "CPI item index",
                      native_identity=("cpi", "series-1", "capture-1")),
                 Node("concept:0", Kind.CONCEPT, "Food item"),
                 Node("concept:1", Kind.CONCEPT, "Consumer price concept")]
        evidence = ("publisher metadata",)
        edges = [Edge("term:cpi:01", Relation.HAS_NATIVE_SERIES, "native-series:one",
                      "Exact catalogue binding", "projection"),
                 Edge("term:cpi:01", Relation.DENOTES, "concept:0", "Scoped mapping", "claim:1",
                      evidence_requirements=evidence),
                 Edge("concept:0", Relation.RELATED_TO, "concept:1", "Scoped relation", "claim:2",
                      evidence_requirements=evidence)]

        result = self._query(nodes, edges, root="series:cpi:series-1:capture-1")

        terminal_path = next(path for path in result["paths"] if path["target_id"] == "concept:1")
        self.assertEqual(terminal_path["node_ids"],
                         ("native-series:one", "term:cpi:01", "concept:0", "concept:1"))
        self.assertEqual(len(terminal_path["edge_ids"]), 3)
        self.assertEqual(terminal_path["edge_directions"], ("reverse", "forward", "forward"))
        node_ids = {node["id"] for node in result["nodes"]}
        self.assertTrue(all({edge["source"], edge["target"]} <= node_ids
                            for edge in result["edges"]))
        self.assertLessEqual(len(result["nodes"]), 40)
        self.assertEqual(result["view"], "current")

    def test_continuation_keeps_each_page_connected_and_resumes_without_losing_nodes(self):
        nodes = [Node("concept:root", Kind.CONCEPT, "Root")]
        edges = []
        for index in range(9):
            node_id = f"concept:{index}"
            nodes.append(Node(node_id, Kind.CONCEPT, f"Neighbour {index}"))
            edges.append(Edge(node_id, Relation.RELATED_TO, "concept:root", "scoped link", "claim",
                              evidence_requirements=("publisher evidence",)))

        first = self._query(nodes, edges, node_limit=4)
        second = self._query(nodes, edges, node_limit=4, cursor=first["next_cursor"])

        self.assertEqual(len(first["nodes"]), 4)
        self.assertIsNotNone(first["next_cursor"])
        self.assertEqual(len(second["nodes"]), 4)
        self.assertIsNotNone(second["next_cursor"])
        self.assertTrue(all({edge["source"], edge["target"]} <=
                            {node["id"] for node in second["nodes"]}
                            for edge in second["edges"]))
        targets = {path["target_id"] for page in (first, second) for path in page["paths"]}
        self.assertEqual(len(targets), 7)

    def test_status_filter_preserves_native_binding_and_publisher_edges(self):
        nodes = [Node("term:root", Kind.SOURCE_TERM, "Root"),
                 Node("term:child", Kind.SOURCE_TERM, "Child"),
                 Node("series:child", Kind.NATIVE_SERIES, "Native series",
                      native_identity=("cpi", "s1", "c1"))]
        edges = [Edge("term:root", Relation.CLASSIFIED_UNDER, "term:child", "Publisher hierarchy", "publisher"),
                 Edge("term:child", Relation.HAS_NATIVE_SERIES, "series:child", "binding", "projection")]

        result = self._query(nodes, edges, statuses=("publisher_derived", "native_binding"))

        self.assertEqual({edge["status"] for edge in result["edges"]},
                         {"publisher_derived", "native_binding"})

    def test_fixture_claim_version_changes_the_retrievable_neighbourhood(self):
        nodes = [
            Node("term:root", Kind.SOURCE_TERM, "Root source concept",
                 attributes=(("dataset", "kerala_des"), ("native_code", "root-code"))),
            Node("concept:learned", Kind.CONCEPT, "Learned economic concept"),
        ]
        before = self._query(nodes, ())
        evidence_ids = ("evidence:root", "evidence:target")
        claim_id = "claim:fixture-reviewed"
        edge = Edge(
            "term:root", Relation.DENOTES, "concept:learned",
            "Fixture claim backed by publisher metadata.", "evidence:root",
            evidence_requirements=("definition_match",), claim_id=claim_id,
        )
        claim = {
            "id": claim_id, "run_id": "run:fixture", "version": 1,
            "current_status": "published", "evidence_ids": json.dumps(evidence_ids),
            "obligations": "[]", "alternatives": "[]",
        }
        after = self._query(
            nodes, (edge,), claims={claim_id: claim},
            snapshot_edges=[(claim_id, "published")],
        )

        self.assertEqual(len(before["paths"]), 1)
        self.assertFalse(before["edges"])
        learned_path = next(path for path in after["paths"]
                            if path["target_id"] == "concept:learned")
        self.assertEqual(learned_path["edge_ids"], (edge.id,))
        self.assertEqual(learned_path["evidence_ids"], evidence_ids)
        self.assertEqual(after["edges"][0]["authority"], "human_reviewed")
        self.assertEqual(after["edges"][0]["status"], "published")

    def test_projection_mismatch_and_wrong_cursor_fail_closed(self):
        nodes = [Node("concept:root", Kind.CONCEPT, "Root")]
        ontology = Ontology(nodes, ())
        graph = SimpleNamespace(ontology=ontology, projection_id=self.projection_id,
                                path=":memory:")
        version = {"id": self.graph_id, "projection_id": "projection:other", "edges_json": []}
        with patch("src.axiom.graph_neighborhood.read_graph_version", return_value=version):
            with self.assertRaises(QueryError):
                graph_neighborhood("concept:root", projection_id=self.projection_id,
                                   graph_version_id=self.graph_id, path=":memory:")

        with self.assertRaises(QueryError):
            self._query(nodes, (), cursor="not-a-cursor")

    def test_depth_and_node_bounds_are_enforced(self):
        nodes = [Node("concept:root", Kind.CONCEPT, "Root")]
        for invalid in (4, -1):
            with self.assertRaises(QueryError):
                self._query(nodes, (), depth=invalid)
        with self.assertRaises(QueryError):
            self._query(nodes, (), node_limit=41)


if __name__ == "__main__":
    unittest.main()
