from dataclasses import replace
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from src.axiom.data import QueryError
from src.axiom.economic_mechanisms import (
    EdgeAuthority, MechanismEdge, association_evidence, investigate_paths,
    refuse_event_attribution,
)

MODULE = "src.axiom.economic_mechanisms"


class MechanismEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.research = {"authority": "primary_economic_research"}
        self.method = {"authority": "official_publisher_methodology"}
        self.pump = MechanismEdge("crude", "pump", EdgeAuthority.DOCUMENTED_MECHANISM,
                                  ("rbi",), "An established general channel.", ("tax dates",))
        self.cpi = MechanismEdge("pump", "cpi", EdgeAuthority.OFFICIAL_FACT,
                                 ("mospi",), "Publisher-level source.", ("exact lineage",))
        self.event = MechanismEdge("pump", "cpi", EdgeAuthority.HYPOTHESIS,
                                   ("rbi",), "Potential cost pressure.", ("confounder controls",))

    @patch(f"{MODULE}.checked_bytes")
    def test_walk_applies_document_authority_and_does_not_infer_event_effect(self, checked):
        output = investigate_paths((self.pump, self.cpi), {"rbi": self.research, "mospi": self.method},
                                   start="crude", end="cpi")
        self.assertEqual([edge["authority"] for edge in output["paths"][0]],
                         [EdgeAuthority.DOCUMENTED_MECHANISM, EdgeAuthority.OFFICIAL_FACT])
        self.assertEqual(checked.call_count, 2)
        self.assertFalse(output["event_effect_identified"])
        self.assertFalse(output["authoritative_publication"])
        self.assertIsNone(refuse_event_attribution("Fuel caused the movement.")["causal_estimate"])

    @patch(f"{MODULE}.checked_bytes", side_effect=QueryError("Official source digest mismatch."))
    def test_digest_and_scope_fail_closed(self, _checked):
        with self.assertRaisesRegex(QueryError, "digest mismatch"):
            investigate_paths((self.event,), {"rbi": self.research}, start="pump", end="cpi")
        with self.assertRaisesRegex(QueryError, "source authority"):
            investigate_paths((self.cpi,), {"mospi": self.research}, start="pump", end="cpi")
        with self.assertRaisesRegex(QueryError, "No directed"):
            investigate_paths((self.pump, self.cpi), {}, start="cpi", end="crude")
        with self.assertRaisesRegex(QueryError, "evidence needed"):
            replace(self.event, missing=())

    @patch(f"{MODULE}.create_coverage_candidate", return_value=SimpleNamespace(qualification={}))
    @patch(f"{MODULE}.run_investigation")
    def test_failed_source_replay_withholds_coefficient_and_nested_recomputation(self, run, _candidate):
        run.return_value = (
            {"id": "plan:fixture"}, {"status": "computed", "lag_results": [{"pearson": 0.99}]},
            {"status": "rejected", "fully_verified": False, "source_verified": False,
             "lag_checks": [{"recomputed_pearson": 0.99}]},
        )
        receipt = association_evidence(None, None, profile=None, start="2025-01", end="2026-10",
                                       projection_id="fixture", run_id="fixture", catalogue=None, path=None)
        self.assertEqual(receipt["status"], "withheld")
        self.assertNotIn("pearson", receipt)
        self.assertNotIn("lag_checks", receipt["replay"])
