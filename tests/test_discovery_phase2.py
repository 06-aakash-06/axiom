"""Regression and acceptance tests for the bounded discovery experiments."""
from dataclasses import replace
import json
import unittest

from src.discovery.expressions import Expr, Inapplicable, execute, parse
from src.discovery.fixtures import Case, OUTPUT, load, verify
from src.discovery.grammar import generate, make
from src.discovery.ontology import guarded, select_trusted
from src.discovery.search import Search, assess, race, select


class ExpressionTests(unittest.TestCase):
    def setUp(self):
        self.row = Case("test", 110, 10, {12: 100}, ((110, 1), (100, 3)),
                        .005, .005, "division:3", {"series": "Current", "parent_weight": "4",
                                                 "children": [1, 2], "same_release": True,
                                                 "matched_dimensions": True})

    def test_serialized_rate_expression(self):
        expr = make("relative", 12, 100).expr
        self.assertEqual(expr, parse(expr.export()))
        result = execute(expr, self.row)
        self.assertLess(result.low, self.row.y)
        self.assertGreater(result.high, self.row.y)

    def test_weighted_aggregation_enforces_partition(self):
        rule = guarded(make("weighted_mean"), "closed_partition")
        self.assertAlmostEqual(execute(rule.expr, self.row).center, 102.5)
        for row in (replace(self.row, children=self.row.children[1:]),
                    replace(self.row, source={**self.row.source, "children": [1, 1]})):
            self.assertEqual(assess(rule, row)["reason"], "closed_partition")

    def test_missing_vintage_and_lag_fail_closed(self):
        rule = guarded(make("relative", 12, 100), "same_release")
        self.assertEqual(assess(rule, replace(self.row, source={}))["reason"], "same_release")
        self.assertEqual(assess(rule, replace(self.row, history={}))["reason"], "missing_lag_12")
        self.assertEqual(assess(rule, replace(self.row, history={12: 0}))["reason"],
                         "denominator_contains_zero")

    def test_parse_rejects_unknown_ops_types_and_nonfinite_constants(self):
        for expression in [
            {"op": "run_python", "parameter": "1+1"},
            {"op": "weighted_mean", "args": [{"op": "field", "parameter": "x"}]},
            {"op": "constant", "parameter": float("inf")},
            {"op": "lag", "parameter": True},
            {"op": "when", "parameter": "hide_all_errors", "args": [{"op": "field", "parameter": "x"}]},
        ]:
            with self.subTest(expression=expression), self.assertRaises(ValueError):
                parse(expression)

    def test_numeric_overlap_is_boolean(self):
        expr = Expr("overlaps", (Expr("field", parameter="x"), Expr("constant", parameter=110)))
        self.assertTrue(execute(parse(expr.export()), self.row))


class DiscoveryAcceptance(unittest.TestCase):
    def test_official_splits_remain_disjoint_and_hash_verified(self):
        verify()
        for task in ("official_temporal", "official_hierarchy"):
            dev, test = list(load(task, "dev")), list(load(task, "test"))
            self.assertFalse({c.source["geo"] for c in dev} & {c.source["geo"] for c in test})
            self.assertLess(max(c.source["period"] for c in dev), min(c.source["period"] for c in test))

    def test_selector_choices_are_independent_of_target_values(self):
        candidates = generate("synthetic_temporal")[:10]
        sample = list(load("synthetic_temporal", "dev"))[:6]
        self.assertEqual(
            select(sample, candidates, dict.fromkeys((s.stratum for s in sample), 0), Search(None)).id,
            select([replace(s, y=99999) for s in sample], candidates,
                   dict.fromkeys((s.stratum for s in sample), 0), Search(None)).id,
        )

    def test_refinement_recovers_blinded_nonstandard_rule(self):
        cases = list(load("synthetic_temporal", "dev"))
        candidates = generate("synthetic_temporal")
        result = race(candidates, cases, seed=3)
        self.assertEqual(result.candidate.id, "symmetric:4:50")
        self.assertLessEqual(result.examined, 8)
        self.assertTrue({"propose", "refine", "counterexample", "freeze_selection"}
                        <= {event["event"] for event in result.trace})
        self.assertIsNone(race(candidates, cases, seed=3, refine=False).candidate)

    def test_artifacts_capture_support_and_pending_review(self):
        overlay = json.loads((OUTPUT / "ontology_overlay.json").read_text())
        versions = overlay["rules"]
        self.assertEqual(select_trusted(versions), [])
        proposals = [r for r in versions if r["namespace"] == "phase2-proposal"]
        self.assertEqual(len(proposals), 2)
        self.assertTrue(all(r["approval"]["state"] == "pending_human_review" for r in proposals))
        self.assertTrue(all(r["validation"]["pass"] == r["validation"]["size"] for r in proposals))
        self.assertTrue(any(r["supersedes_if_approved"] == "axiom:cpi-rate-reconciliation@1" for r in proposals))

    def test_real_precision_boundary_is_detected_and_repaired(self):
        evidence = json.loads((OUTPUT / "boundaries.json").read_text())
        self.assertGreater(evidence["initial_back_test"]["fail"], 0)
        self.assertEqual(evidence["after_back_test"]["inapplicable"], evidence["initial_back_test"]["size"])
        self.assertEqual(evidence["after_current_test"]["fail"], 0)
        self.assertGreater(evidence["applicability_correct_after"], evidence["applicability_correct_before"])
