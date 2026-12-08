"""Measure evidence must bind independently of the model and resolved request."""
from dataclasses import replace
import unittest

from src.axiom.factual import Intent, reconcile, verify_semantics, SemanticError
from test_factual_phase6b import proposal


class MeasureEvidenceTests(unittest.TestCase):
    def resolve(self, question, proposed="index"):
        return reconcile(question, Intent(**proposal(measure=proposed)))

    def test_explicit_rate_and_index_overrule_proposal(self):
        for wording, expected, proposed in (
            ("the rate from the provisional All India Combined headline CPI release", "yoy", "index"),
            ("the final All India Combined headline CPI rate", "yoy", "index"),
            ("the final All India Combined headline CPI index level", "index", "yoy"),
            ("the final All India Combined headline consumer price index inflation rate", "yoy", "index"),
        ):
            with self.subTest(wording=wording):
                question = f"For August 2026, retrieve {wording}."
                plan, evidence, reasons = self.resolve(question, proposed)
                self.assertEqual(plan.scope.measure, expected)
                self.assertEqual(plan.scope.edition, "final" if "final" in wording else "provisional")
                self.assertIn("used_explicit_statistical_semantics", [r["reason"] for r in reasons])
                self.assertTrue(verify_semantics(question, plan, None, None, None))
                bad = replace(plan, scope=replace(plan.scope, measure=proposed))
                evidence.values["measure"] = proposed
                self.assertFalse(verify_semantics(evidence, bad, None, None, None))

    def test_ambiguous_rate_and_conflicting_measure(self):
        for wording in ("the rate for All India Combined headline CPI",
                        "the All India Combined headline CPI index and inflation rate"):
            with self.subTest(wording=wording), self.assertRaises(SemanticError) as raised:
                self.resolve(f"For August 2026, retrieve {wording}.")
            self.assertIn("measure", [issue.field for issue in raised.exception.issues])

    def test_bare_cpi_remains_default(self):
        plan, evidence, _ = self.resolve("All India Combined headline CPI in August 2026")
        self.assertEqual(plan.scope.measure, "index")
        self.assertTrue(evidence.default_measure)
