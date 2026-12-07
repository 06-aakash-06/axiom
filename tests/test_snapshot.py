"""Acceptance checks for the prepared Phase 1 dataset and benchmark."""

from collections import Counter
from decimal import Decimal
import gzip
import json
import sqlite3
import unittest

from src.sources import PROCESSED, RAW, ROOT


class SnapshotValidation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db = sqlite3.connect(f"file:{PROCESSED / 'cpi.sqlite'}?mode=ro", uri=True)
        cls.addClassCleanup(cls.db.close)
        cls.profile = json.loads((PROCESSED / "quality.json").read_text())

    def test_completeness_and_unique_candidate_key(self):
        pagination = self.profile["pagination"]
        self.assertEqual(pagination["ordinary_current_total"], pagination["bulk_current_total"])
        self.assertEqual(self.profile["duplicate_keys"]["groups"], 0)
        self.assertEqual(self.profile["table_rows"]["observation"],
                         sum(row["observations"] for row in self.profile["coverage"]))
        self.assertEqual(self.profile["series_key_coverage"], [
            {"months": 22, "keys": pagination["bulk_current_total"] // 22}
        ])

    def test_chart_api_provenance_for_october_headline(self):
        raw_path, row, index_centi, yoy_centi = self.db.execute(
            """SELECT raw_path,source_row,index_centi,yoy_centi FROM cpi WHERE series='Current'
               AND period='2026-10' AND geography_id=1 AND sector_id=3 AND code='GENERAL'"""
        ).fetchone()
        with gzip.open(RAW / raw_path) as handle:
            observed = json.load(handle)["data"][row - 1]
        self.assertEqual(Decimal(observed["index"]) * 100, index_centi)
        self.assertEqual(Decimal(observed["inflation"]) * 100, yoy_centi)

    def test_weight_and_rounding_reconciliation(self):
        self.assertTrue(all(row["outside_rounding"] == 0 for row in self.profile["yoy_rounding_check"]
                            if row["series"] == "Current"))
        self.assertEqual(self.profile["workbook_weight_check"]["different"], 0)
        self.assertTrue(all(not row["weight_mismatches"] and not row["outside_rounding"]
                            for row in self.profile["october_parent_reconciliation"]))
        bridge = self.profile["legacy_bridge_test"]
        self.assertEqual(bridge["indices_reproduced_to_one_decimal"], bridge["linked_rows"])

    def test_benchmark_ids_and_evidence(self):
        path = ROOT / "docs/benchmark.jsonl"
        cases = [json.loads(line) for line in path.read_text().splitlines()]
        self.assertGreaterEqual(len(cases), 40)
        self.assertEqual(len({case["id"] for case in cases}), len(cases))
        categories = Counter(case["kind"] for case in cases)
        self.assertTrue(all(categories[k] for k in ("single_fact", "multi_fact", "geography",
            "temporal", "calculation", "category", "ambiguous", "missing", "compatibility", "causal", "prediction")))
        for case in cases:
            self.assertTrue(case["source_references"], case["id"])
            for citation in case["frozen_observation_evidence"]:
                self.assertTrue((RAW / citation["raw_path"]).exists(), case["id"])
