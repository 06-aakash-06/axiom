"""Regression coverage for the recorded and asynchronous workbench boundaries."""

from http.client import HTTPConnection
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Thread
from time import monotonic, sleep
import unittest
from unittest.mock import patch

from scripts import complete_agentic_slice as runner
from src.axiom.investigation_workbench import Workbench
from src.axiom.local_ui import make_server
from src.axiom.workbench_ui import page


class WorkbenchTests(unittest.TestCase):
    def setUp(self):
        runtime = TemporaryDirectory()
        self.addCleanup(runtime.cleanup)
        self.runtime = Path(runtime.name)
        self.book = Workbench(runtime=self.runtime, reviewed_store=self.runtime / "absent.sqlite")

    def terminal(self, identity):
        deadline = monotonic() + 8
        job = self.book.get(identity)
        while job["status"] == "running" and monotonic() < deadline:
            sleep(.02)
            job = self.book.get(identity)
        self.assertNotEqual(job["status"], "running")
        return job

    def test_recorded_navigation_uses_pinned_receipts_without_execution(self):
        with patch.object(runner, "live") as live:
            for stage in ("objective", "sources", "storage", "ontology", "graph", "trace",
                          "tools", "controller", "findings"):
                with self.subTest(stage=stage):
                    html = page("/demo", {"stage": [stage]}, self.book)
                    self.assertIn("Historical run", html)
                    self.assertIn("Evidence inspector", html)
            chart = page("/demo", {"stage": ["tools"]}, self.book)
            self.assertIn("Detailed chart unavailable", chart)
            self.assertNotIn('class="wb-point ', chart)
            self.assertIn("+0.045443", chart)
            live.assert_not_called()
        self.assertFalse(self.book.jobs.exists())

    def test_regression_executes_actual_gate_and_is_recoverable(self):
        identity = self.book.start("regression", "transport")
        job = self.terminal(identity)
        self.assertEqual(job["status"], "complete")
        self.assertEqual(job["result"]["local_submissions"], 0)
        arms = job["result"]["arms"]
        self.assertEqual(arms["graph"]["completion_gate"]["outstanding"], ["division_accounting"])
        self.assertEqual(arms["public"]["completion_gate"]["outstanding"],
                         ["publisher_sourcing", "division_accounting"])
        self.assertTrue(all(result["finish_rejected"] and result["model_pattern_contradicted"]
                            for result in arms.values()))
        self.assertEqual(Workbench(runtime=self.runtime).get(identity), job)

    def test_missing_model_and_store_do_not_enter_live_runner(self):
        with patch.object(runner.fuel, "model_version", side_effect=OSError("Ollama unavailable")),                 patch.object(runner, "live") as live:
            identity = self.book.start("live", "transport")
            job = self.terminal(identity)
        self.assertEqual(job["status"], "unavailable")
        self.assertFalse(job.get("has_report"))
        self.assertIn("Reviewed graph", job["error"])
        self.assertIn("Local inference", job["error"])
        live.assert_not_called()

    def test_separate_service_rejects_concurrent_submission(self):
        entered, release = Event(), Event()

        def slow_replay():
            entered.set()
            if not release.wait(5):
                raise RuntimeError("Regression test release signal was missing.")
            return {"arms": {}}

        with patch.object(runner, "saved_regression", side_effect=slow_replay):
            identity = self.book.start("regression", "transport")
            try:
                self.assertTrue(entered.wait(5))
                other = Workbench(runtime=self.runtime)
                self.assertEqual(other.get(identity)["status"], "running")
                with self.assertRaisesRegex(RuntimeError, "already running"):
                    other.start("live", "transport")
            finally:
                release.set()
            self.assertEqual(self.terminal(identity)["status"], "complete")
        other_identity = self.book.start("regression", "transport")
        self.assertNotEqual(identity, other_identity)
        self.assertEqual(self.terminal(other_identity)["status"], "complete")

    def test_http_rejects_foreign_origin_bad_ids_and_unsupported_scope(self):
        with make_server(None, workbench=self.book) as server:
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            conn = HTTPConnection("127.0.0.1", server.server_address[1], timeout=5)
            good = {"Content-Type": "application/json", "X-Axiom-Workbench": "1"}
            payload = {"operation": "live", "objective": "a different economic case"}
            try:
                for method, path, body, headers, expected in (
                    ("POST", "/workbench/run", json.dumps(payload), good | {"Origin": "http://foreign.example"}, 403),
                    ("POST", "/workbench/run", json.dumps(payload), good, 400),
                    ("POST", "/workbench/run", "{", good, 400),
                    ("GET", "/workbench/run?id=../outside", None, {}, 400),
                    ("GET", "/workbench/run?id=" + "a" * 32, None, {}, 404),
                ):
                    conn.request(method, path, body, headers)
                    response = conn.getresponse()
                    self.assertEqual(response.status, expected)
                    self.assertIn("error", json.loads(response.read()))
                self.assertFalse(self.book.jobs.exists())
            finally:
                conn.close()
                server.shutdown()
                thread.join(timeout=5)


if __name__ == "__main__":
    unittest.main()
