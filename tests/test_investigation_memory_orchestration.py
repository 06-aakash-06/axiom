from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from src.axiom.data import Plan, QueryError
from src.axiom.investigation_memory import (
    ClarificationRequired, InvestigationStore, resolve_follow_up,
)
from src.axiom.investigation_orchestration import (
    InvestigationOrchestrator, InvestigationTask, TaskKind,
)


class PersistentInvestigationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store_path = Path(self.temp.name) / "investigation.sqlite"
        self.store = InvestigationStore(self.store_path)

    def tearDown(self):
        self.temp.cleanup()

    @staticmethod
    def verified_result(value, statement=""):
        return {
            "status": "answered", "context_action": "independent_scope",
            "executed_tools": ["official_cpi_retrieval", "independent_record_verification"],
            "findings": [{"claim": {"period": "2026-10", "geography": "Tamil Nadu"},
                          "answer": {"published": value},
                          "evidence_references": [{"id": "source-row-1"}],
                          "verification": {"verified": True}}],
        }

    def test_separate_memory_restart_isolation_and_reset(self):
        first = self.store.create("session-one")
        second = self.store.create("session-two")
        scope = {"geography": "Tamil Nadu", "period": "2026-10",
                 "selected_measure": {"measure": "yoy", "unit": "percent_yoy"}}
        self.store.append_turn(first, 0, "Tamil Nadu inflation October 2026",
                               self.verified_result("7.29"), active_scope=scope)
        self.store.append_turn(second, 0, "Kerala inflation October 2026",
                               self.verified_result("5.00"), active_scope={"geography": "Kerala"})
        unresolved = {"status": "clarification_required", "unresolved_question": "Compare with India?"}
        self.store.append_turn(first, 1, "Compare with India?", unresolved)
        self.store.append_turn(first, 2, "Compare with India?", self.verified_result("1.20"))

        # A separate Python process reopens the same SQLite store after the writer exits.
        check = subprocess.run(
            [sys.executable, "-c", (
                "import json; from src.axiom.investigation_memory import InvestigationStore; "
                f"print(json.dumps(InvestigationStore({str(self.store_path)!r}).load('session-one')))"
            )], capture_output=True, text=True, check=True,
        )
        recovered = __import__("json").loads(check.stdout)
        self.assertEqual(recovered["active_scope"]["geography"], "Tamil Nadu")
        self.assertEqual(recovered["verified_findings"][0]["answer"]["published"], "7.29")
        self.assertEqual(recovered["conversation"][0]["statement"], "Tamil Nadu inflation October 2026")
        self.assertEqual(recovered["graph_version_consulted"], {"status": "not_consulted", "version": None})
        self.assertEqual(recovered["unresolved_questions"], [])
        self.assertEqual(self.store.load(second)["active_scope"]["geography"], "Kerala")

        self.store.reset(first)
        self.assertIsNone(self.store.load(first)["active_scope"])
        self.assertEqual(self.store.load(first)["verified_findings"], [])
        self.assertEqual(self.store.load(first)["conversation"], [])
        self.assertEqual(self.store.load(second)["active_scope"]["geography"], "Kerala")

    def test_follow_up_resolution_and_stale_context_rejection(self):
        scope = {
            "period": "2026-10",
            "native_binding": {"geography": "Tamil Nadu", "population": "Combined",
                               "category_code": "GENERAL", "series": "Current"},
            "selected_measure": {"measure": "yoy", "unit": "percent_yoy"},
        }
        comparison, action = resolve_follow_up("How does it compare with national inflation?", scope)
        self.assertEqual(action, "compare_with_national_same_period")
        self.assertEqual((comparison.geography, comparison.other_geography), ("Tamil Nadu", "All India"))
        self.assertEqual((comparison.period, comparison.comparison_period), ("2026-10", "2026-10"))
        previous, action = resolve_follow_up("What was the previous month's inflation?", scope)
        self.assertEqual(action, "previous_month")
        self.assertEqual((previous.geography, previous.period), ("Tamil Nadu", "2026-09"))
        with self.assertRaises(ClarificationRequired):
            resolve_follow_up("What about Kerala?", scope)
        with self.assertRaises(ClarificationRequired):
            resolve_follow_up("What was food inflation for the previous month?", scope)
        with self.assertRaises(ClarificationRequired):
            resolve_follow_up("What was inflation in Kerala for the previous month?", scope)
        with self.assertRaises(ClarificationRequired):
            resolve_follow_up("Compare with national inflation", None)
        aggregate_scope = {**scope, "last_verified_claim": {"operation": "comparison"}}
        with self.assertRaises(ClarificationRequired):
            resolve_follow_up("What was the previous month's inflation?", aggregate_scope)
        with patch("src.axiom.investigation_memory._geography_in", return_value="Kerala"):
            changed, action = resolve_follow_up(
                "Switch geography to Kerala for the same period's CPI inflation.", scope)
        self.assertEqual(action, "explicit_same_period_geography_change")
        self.assertEqual((changed.geography, changed.period, changed.measure),
                         ("Kerala", "2026-10", "yoy"))


class OrchestrationTests(unittest.TestCase):
    @staticmethod
    def task(name):
        return InvestigationTask(name, TaskKind.FACTUAL_LOOKUP,
                                 Plan("fact", "2026-10", measure="yoy"))

    def run_with_worker(self, tasks, worker, *, workers=2, timeout=1.0, serial=False):
        with patch("src.axiom.contracts.snapshot_digest", return_value="a" * 64):
            return InvestigationOrchestrator(max_workers=workers, timeout_seconds=timeout,
                                             worker=worker).run(tasks, serial=serial)

    def test_independent_tasks_overlap_and_serial_comparison_is_equivalent(self):
        def worker(task, context, dependencies, cancelled):
            time.sleep(0.04)
            return {"value": task.task_id, "snapshot": context.source_snapshot_sha256,
                    "verification": {"verified": True, "verification_mode": "test-worker"}}

        tasks = (self.task("one"), self.task("two"))
        parallel = self.run_with_worker(tasks, worker)
        serial = self.run_with_worker(tasks, worker, serial=True)
        self.assertEqual(parallel["status"], "succeeded")
        self.assertEqual(parallel["overlap_pairs"], [["one", "two"]])
        self.assertEqual(serial["overlap_pairs"], [])
        self.assertEqual([r["output"] for r in parallel["receipts"]],
                         [r["output"] for r in serial["receipts"]])
        self.assertEqual(parallel["authoritative_graph_writes"], 0)

    def test_partial_failure_does_not_discard_verified_independent_work(self):
        a, b, bad = self.task("a"), self.task("b"), self.task("bad")
        contrast = InvestigationTask("aggregate", TaskKind.VERIFIED_COMPARISON,
                                     Plan("comparison", "2026-10", measure="yoy",
                                          comparison_period="2026-10", other_geography="All India"),
                                     depends_on=("a", "b"))

        def worker(task, context, dependencies, cancelled):
            if task.task_id == "bad":
                raise OSError("official capture missing at this scope")
            return {"verified": task.task_id, "dependency_ids": sorted(dependencies),
                    "verification": {"verified": True, "verification_mode": "test-worker"}}

        result = self.run_with_worker((a, b, bad, contrast), worker)
        by_id = {receipt["task_id"]: receipt for receipt in result["receipts"]}
        self.assertEqual(result["status"], "partial")
        self.assertEqual(by_id["bad"]["status"], "failed")
        self.assertEqual(by_id["a"]["status"], "succeeded")
        self.assertEqual(by_id["b"]["status"], "succeeded")
        self.assertEqual(by_id["aggregate"]["status"], "succeeded")
        self.assertEqual(by_id["aggregate"]["output"]["dependency_ids"], ["a", "b"])

    def test_timeout_requests_cancellation_without_losing_completed_result(self):
        slow, fast = self.task("slow"), self.task("fast")

        def worker(task, context, dependencies, cancelled):
            if task.task_id == "slow":
                cancelled.wait(1)
                return {"stopped": cancelled.is_set(),
                        "verification": {"verified": True, "verification_mode": "test-worker"}}
            return {"value": "verified-fast",
                    "verification": {"verified": True, "verification_mode": "test-worker"}}

        result = self.run_with_worker((slow, fast), worker, timeout=0.05)
        by_id = {receipt["task_id"]: receipt for receipt in result["receipts"]}
        self.assertEqual(by_id["slow"]["status"], "timed_out")
        self.assertIn("cancellation was requested", by_id["slow"]["error"])
        self.assertEqual(by_id["fast"]["status"], "succeeded")
        self.assertEqual(result["status"], "partial")

    def test_task_contract_rejects_authoritative_writes_and_cycles(self):
        with self.assertRaises(QueryError):
            InvestigationTask("write", TaskKind.FACTUAL_LOOKUP,
                              Plan("fact", "2026-10"), read_only=False)
        root = InvestigationTask("root", TaskKind.FACTUAL_LOOKUP, Plan("fact", "2026-10"))
        one = InvestigationTask("one", TaskKind.VERIFIED_COMPARISON,
                                Plan("comparison", "2026-10", comparison_period="2026-10",
                                     other_geography="All India"), depends_on=("root", "two"))
        two = InvestigationTask("two", TaskKind.VERIFIED_COMPARISON,
                                Plan("comparison", "2026-10", comparison_period="2026-10",
                                     other_geography="All India"), depends_on=("root", "one"))
        with self.assertRaises(QueryError):
            InvestigationOrchestrator._validate((root, one, two))


if __name__ == "__main__":
    unittest.main()
