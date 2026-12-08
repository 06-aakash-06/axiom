"""Adversarial proposal, statistical metamorphic and conversational regressions."""

from dataclasses import replace
from decimal import Decimal
from fractions import Fraction
import unittest
from unittest.mock import patch

from src.axiom.factual import Intent, Session, reconcile, run, validate_answer, verify_semantics
from src.axiom.registry import DEFAULT, Registry
from test_factual_phase6b import Model, proposal


class TargetedHardening(unittest.TestCase):
    def turn(self, question, session=None, **changes):
        return run(question, Registry(DEFAULT), session=session, provider=Model(proposal(**changes)))

    def test_equivalent_and_reversed_signed_differences(self):
        scopes = (
            ("Haryana Urban carrot CPI", "April 2026", "May 2026", "2026-04", "2026-05"),
            ("Punjab Rural rice CPI", "May 2026", "June 2026", "2026-05", "2026-06"),
        )
        for scope, earlier, later, earlier_iso, later_iso in scopes:
            expected = None
            for reference, baseline, ref_iso, base_iso, sign in (
                (later, earlier, later_iso, earlier_iso, 1), (earlier, later, earlier_iso, later_iso, -1),
            ):
                variants = (
                    f"Subtract {baseline} from {reference} for {scope}",
                    f"{reference} minus {baseline} for {scope}",
                    f"Index-point change from {baseline} to {reference} for {scope}",
                    f"For {scope}, give {reference} compared with {baseline} in index points",
                    f"In index points, how much lower was {scope} in {reference} than {baseline}?",
                )
                for question in variants:
                    with self.subTest(question=question):
                        result = self.turn(question, operation="mom", period=baseline, comparison_period=reference)
                        self.assertEqual(result["status"], "answered", result)
                        answer = result["answer"]
                        self.assertEqual((answer["scope"]["period"], answer["comparison_period"], answer["unit"]),
                                         (ref_iso, base_iso, "index_point"))
                        value = Decimal(answer["value"])
                        if expected is None:
                            expected = value
                            self.assertNotEqual(expected, 0)
                        self.assertEqual(value, sign * expected)

    def test_swapped_roles_rejected_before_retrieval(self):
        question = "Subtract April 2026 from May 2026 for Haryana Urban carrot CPI"
        candidate = Intent(**proposal(operation="difference", period="April 2026", comparison_period="May 2026"))
        request, evidence, reasons = reconcile(question, candidate)
        swapped = replace(request, scope=replace(request.scope, period=request.comparison_period),
                          comparison_period=request.scope.period)
        # Even corrupted reconciliation evidence cannot cause semantic replay to accept the swap.
        evidence.values.update(period=swapped.scope.period, comparison_period=swapped.comparison_period)
        self.assertFalse(verify_semantics(evidence, swapped, None, None, None))
        with patch("src.axiom.factual.reconcile", return_value=(swapped, evidence, reasons)), \
                patch("src.axiom.factual.execute_plan") as retrieve:
            output = self.turn(question)
            self.assertEqual(output["status"], "verification_failed")
            retrieve.assert_not_called()

    def test_ambiguous_operation_clarifies_before_retrieval_and_resolves(self):
        session = Session()
        with patch("src.axiom.factual.execute_plan") as retrieve:
            for question in (
                "How much did Punjab rice CPI change from May to June 2026?",
                "How much higher was Punjab rice CPI in June 2026 than May 2026?",
                "Punjab rice CPI in June 2026 compared with May 2026?",
            ):
                with self.subTest(question=question):
                    result = self.turn(question, session, operation="difference")
                    self.assertEqual(result["status"], "clarification_required")
                    self.assertIn("index-point difference or a percentage change", result["answer"])
                    self.assertEqual(result["claims"], [])
            retrieve.assert_not_called()
        resolved = self.turn("Index points, please.", session, operation="clarify")
        self.assertEqual(resolved["status"], "answered", resolved)
        self.assertEqual(resolved["answer"]["value"], "1.66")
        unidentified = self.turn("Difference in index points for Punjab rice CPI between May and June 2026")
        self.assertEqual(unidentified["claims"], [])
        self.assertIn("subtracted", unidentified["answer"])

    def test_mom_uses_previous_month_as_denominator(self):
        question = "Month-on-month percentage change in Haryana Urban carrot CPI from April to May 2026"
        result = self.turn(question, operation="difference", period="April", comparison_period="May 2026")
        self.assertEqual(result["status"], "answered", result)
        actual = Fraction(result["answer"]["value"])
        reference, baseline = Fraction("107.68"), Fraction("95.21")
        expected = round((reference - baseline) * 100 / baseline, 4)
        reverse = round((baseline - reference) * 100 / reference, 4)
        self.assertEqual(actual, expected)
        self.assertNotEqual(actual, -reverse)
        request, _, _ = reconcile(question, Intent(**proposal(operation="difference")))
        self.assertFalse(validate_answer(request, result["claims"], {**result["answer"], "value": str(float(-reverse))}))
        reversed_question = "MoM change in Haryana Urban carrot CPI from May to April 2026"
        self.assertIn("preceding calendar month", self.turn(reversed_question)["answer"])

    def test_reference_overrides_and_pending_category_safety(self):
        session = Session()
        for question, field, expected in (
            ("Punjab Rural rice CPI index in May 2026", "sector", "Rural"),
            ("Use Urban for the same series", "sector", "Urban"),
            ("Now use Haryana as the state", "geography", "Haryana"),
            ("Give the inflation rate instead", "measure", "yoy"),
            ("Switch the commodity to potato", "category", "01.1.7.5.1.01"),
        ):
            result = self.turn(question, session, operation="clarify", category="same series")
            self.assertEqual(result["status"], "answered", result)
            self.assertEqual(result["answer"]["scope"][field], expected)
        verified = session.previous
        invalid = self.turn("Use CPI for durian in the same series", session, operation="lookup", category=None)
        self.assertEqual(invalid["status"], "clarification_required")
        self.assertIn("category", invalid["answer"])
        dependent = self.turn("And in June 2026?", session, operation="lookup")
        self.assertEqual(dependent["claims"], [])
        self.assertIs(session.previous, verified)
        corrected = self.turn("Rice instead", session, operation="clarify")
        self.assertEqual(corrected["status"], "answered", corrected)
        self.assertEqual(corrected["answer"]["scope"]["period"], "2026-06")
        self.assertIsNone(session.pending)
        self.assertEqual(self.turn("Use Urban for the same series", Session())["claims"], [])
        self.assertEqual(self.turn("Now switch to Rural", Session(), operation="clarify")["claims"], [])

    def test_edition_binding_distinguishes_as_issued_observations(self):
        operands = []
        for edition in ("final", "provisional"):
            result = self.turn(f"{edition} All India headline inflation in September 2026", operation="clarify")
            self.assertEqual(result["status"], "answered", result)
            claim, = result["claims"]
            operand, = claim["operands"]
            self.assertTrue(claim["verification"]["verified"])
            self.assertEqual(claim["claim"]["edition"], edition)
            self.assertEqual(operand["vintage_kind"], "as_issued")
            operands.append(operand["id"])
        self.assertNotEqual(*operands)
