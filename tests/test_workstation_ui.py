"""Regression checks for graph rendering in the shared workstation shell."""

from types import SimpleNamespace
import unittest
from unittest.mock import patch

from src.axiom.local_ui import page


class GraphWorkstationTests(unittest.TestCase):
    def test_graph_empty_scope_retains_version_receipt(self):
        version = {"id": "graph:test", "projection_id": "projection:test"}
        with patch("src.axiom.local_ui.read_graph_version", return_value=version):
            html = page("/graph", {}, SimpleNamespace(namespace="reviewer"))

        self.assertIn("<h2>Choose an entity</h2>", html)
        self.assertIn("<summary>Active graph and projection identifiers</summary>", html)
        self.assertIn('href="/graph" aria-current="page"', html)

    def test_graph_populated_scope_distinguishes_native_terms_and_series(self):
        result = {
            "root_id": "term:example", "view": "current",
            "nodes": [
                {"id": "term:example", "label": "Example", "kind": "source_term"},
                {"id": "series:example", "label": "Example index", "kind": "native_economic_series"},
            ],
            "edges": [{
                "source": "term:example", "target": "series:example",
                "relation": "has_native_series", "status": "native_binding",
                "authority": "publisher_derived",
            }],
        }
        with patch("src.axiom.local_ui.view", return_value=("", result)):
            html = page("/graph", {"root": ["term:example"]}, SimpleNamespace(namespace="reviewer"))

        self.assertIn("<td>Native term</td>", html)
        self.assertIn("<td>Exact native series</td>", html)
        self.assertIn("<td>has native series</td>", html)
        self.assertIn("<summary>Canonical identifiers, coverage and graph references</summary>", html)
