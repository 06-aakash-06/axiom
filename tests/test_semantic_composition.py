"""Regression checks for proof replay and publication of disposable test fixtures."""
from dataclasses import replace
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from scripts.semantic_completion import selectors
from src.axiom.graph_reader import build_reader_packet
from src.axiom.semantic_composition import (
    compile_composition, composition_package, evidence_frame, model_frame, save_composition,
)
from src.axiom.semantic_contracts import digest
from src.axiom.semantic_governance import review_claim, validate_claim
from src.axiom.semantic_projection import project
from src.axiom.semantic_store import graph_version, save_claim
from src.discovery.fixtures import STORE as CPI_STORE

SOURCE = {"operator": "publisher_navigation", "bindings": ["B3", "B4"], "premises": ["D0", "D1"]}
DISTINCTION = {"operator": "measurement_distinction", "bindings": ["B2", "B0"],
               "premises": ["measure", "unit", "frequency"]}


@unittest.skipUnless(CPI_STORE.is_file(), "Pinned compact CPI and PPAC inputs required.")
class CompositionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        directory = TemporaryDirectory()
        cls.addClassCleanup(directory.cleanup)
        cls.path = Path(directory.name) / "fixture.sqlite"
        projection, _ = project(path=cls.path)
        cls.projection = projection.id
        cls.frame = evidence_frame(cls.projection, selectors(), path=cls.path)
        cls.frame_digest = digest(model_frame(cls.frame))

    def test_publisher_proof_rejects_wrong_product_scope_direction_and_premises(self):
        for variant in ({"bindings": ["B0", "B4"]}, {"bindings": ["B4", "B3"]},
                        {"bindings": ["B0", "B5"]}, {"premises": ["D0"]},
                        {"premises": ["D0", "D0"]}, {"premises": ["D0", "observation_lineage"]},
                        {"rationale": "Uses the exact city observations."}):
            with self.subTest(variant=variant), self.assertRaises(ValueError):
                compile_composition("fixture", self.frame, SOURCE | variant)

    def test_unknown_and_measurement_difference_do_not_entail_exclusion(self):
        unknown = {"operator": "unknown", "bindings": [], "premises": []}
        self.assertIsNone(compile_composition("fixture", self.frame, unknown))
        with self.assertRaises(ValueError):
            compile_composition("fixture", self.frame, unknown | {"bindings": SOURCE["bindings"]})
        for premises in (["frequency"], ["measure", "unit", "source_exclusion"]):
            with self.subTest(premises=premises), self.assertRaises(ValueError):
                compile_composition("fixture", self.frame, DISTINCTION | {"premises": premises})
        bindings, documents = self.frame
        cpi = bindings["B0"]
        missing = {**bindings, "B0": (cpi[0], cpi[1], cpi[2] | {"unit": "unknown"}, cpi[3])}
        with self.assertRaisesRegex(ValueError, "known differences"):
            compile_composition("fixture", (missing, documents), DISTINCTION)
        claim = compile_composition("fixture", self.frame, DISTINCTION)
        reverse = compile_composition("fixture", self.frame, DISTINCTION | {"bindings": ["B0", "B2"]})
        self.assertEqual(reverse, claim)
        scope = dict(claim.scope)
        self.assertEqual(scope["authority_scope"], "exact native measurement distinction")
        for role, identity in (("subject", claim.subject_id), ("object", claim.object_id)):
            binding = json.loads(scope[role + "_binding"])
            endpoint = next(item for item in bindings.values() if item[0]["id"] == identity)
            self.assertEqual(binding["series_id"], endpoint[1].series_id)
            self.assertEqual(binding["capture_id"], endpoint[1].capture_id)

    def test_versioned_fixture_publishes_only_with_exact_review_and_verified_proof(self):
        before = graph_version(path=self.path)
        claim = save_composition("Fixture-only diesel scope", self.projection, selectors(), SOURCE,
                                 frame_digest=self.frame_digest, path=self.path)
        self.assertEqual(before, graph_version(path=self.path))
        valid, detail = validate_claim(claim.id, self.projection, path=self.path)
        self.assertTrue(valid, detail)
        altered = replace(claim, id="claim:fixture-altered", rationale="Exact CPI input lineage established.")
        save_claim(altered, self.path)
        self.assertFalse(validate_claim(altered.id, self.projection, path=self.path)[0])
        original = build_reader_packet("Find a diesel source", root=claim.subject_id,
                                       projection_id=self.projection, graph_version_id=before["id"],
                                       path=self.path)
        self.assertNotIn(claim.id, original["server_bindings"]["claim_ids"])
        packet = composition_package(claim.id, path=self.path)
        with self.assertRaisesRegex(ValueError, "exact composition review digest"):
            review_claim(claim.id, "publish", "Fixture only", before["id"], path=self.path)
        version = review_claim(claim.id, "publish", "Fixture only", before["id"], path=self.path,
                               review_digest=packet["review_digest"])
        after = graph_version(version, self.path)
        self.assertEqual(after["parent_id"], before["id"])
        self.assertEqual(dict(after["edges_json"]), {claim.id: "published"})
        observed = build_reader_packet("Find a diesel source", root=claim.subject_id,
                                       projection_id=self.projection, graph_version_id=version,
                                       path=self.path)
        self.assertIn(claim.id, observed["server_bindings"]["claim_ids"])
        self.assertTrue(any(edge["scope"].get("binding_role") == "scope examples only"
                            for edge in observed["packet"]["relationships"]))
