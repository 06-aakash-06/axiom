import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from src.axiom.local_ui import page, view


class _Registry:
    namespace = "test-sandbox"


class Phase10KnowledgeReviewTests(unittest.TestCase):
    def test_review_page_is_read_only_and_shows_exact_governance_choices(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            run_root = root / "runs"
            run_root.mkdir()
            store = root / "semantic.sqlite"
            store.write_bytes(b"isolated test marker")
            run = {
                "case_id": "open", "run_id": "run:private", "status": "reviewable_candidate",
                "model_calls": 3, "tool_calls": 2, "comparator_candidate_id": "C0",
                "decision": {
                    "selection": {"action": "select", "candidate_id": "C3"},
                    "evidence_request": {"action": "inspect", "facet": "publisher_hierarchy"},
                    "verdict": {"decision": "distinct_from", "downstream_action": "exclude_as_direct_comparison"},
                },
                "compiler": {
                    "disposition": "reviewable_candidate",
                    "claim": {"claim_id": "claim:local-test", "relation": "distinct_from",
                              "status": "draft", "evidence_ids": ["evidence:local-only"]},
                    "evidence_integrity": "run-scoped evidence integrity passed",
                    "semantic_sufficiency": "awaiting independent human evaluation",
                },
            }
            (run_root / "open.json").write_text(json.dumps(run), encoding="utf-8")
            with patch("src.axiom.local_ui.PHASE10_RUNS", run_root), \
                 patch("src.axiom.local_ui.PHASE10_STORE", store), \
                 patch("src.axiom.local_ui.read_graph_version",
                       return_value={"id": "graph:isolated-v1"}):
                _, result = view("/knowledge-review", {}, _Registry())
                html = page("/knowledge-review", {}, _Registry())

            self.assertEqual(result["status"], "ready")
            self.assertTrue(result["human_review_required"])
            self.assertFalse(result["published_automatically"])
            self.assertEqual(set(result["runs"][0]["review_commands"]),
                             {"publish", "reject", "leave_unresolved"})
            self.assertIn("READ ONLY", html)
            self.assertIn("claim:local-test", html)
            self.assertIn("graph:isolated-v1", html)
            self.assertNotIn("/review?", html)

    def test_absent_phase10_workspace_is_reported_without_side_effects(self):
        with TemporaryDirectory() as temporary:
            with patch("src.axiom.local_ui.PHASE10_RUNS", Path(temporary) / "missing"), \
                 patch("src.axiom.local_ui.PHASE10_STORE", Path(temporary) / "missing.sqlite"):
                _, result = view("/knowledge-review", {}, _Registry())
            self.assertEqual(result["status"], "not_prepared")


if __name__ == "__main__":
    unittest.main()
