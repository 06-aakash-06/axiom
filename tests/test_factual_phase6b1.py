import unittest
from dataclasses import replace

from src.axiom.data import Plan
from src.axiom.factual import (
    Intent, Session, reconcile, run, validate_answer, verify_semantics,
)
from src.axiom.registry import DEFAULT, Registry
from src.discovery.model import ModelCall
from test_factual_phase6b import Model, proposal


class Reconciliation(unittest.TestCase):
    def turn(self, text, session=None, **changes):
        return run(text, Registry(DEFAULT), session=session, provider=Model(proposal(**changes)))

    def test_dimensions_aliases_and_nonliteral_defaults(self):
        cases = [
            ("Published onion inflation in rural Odisha in July 2026",
             {"measure": "index", "geography": "rural", "sector": "Combined"},
             ("Odisha", "Rural", "01.1.7.4.1.01", "yoy")),
            ("Give the August 2026 urban CPI index of potatoes in Gujarat",
             {"category": "potato", "measure": "yoy"},
             ("Gujarat", "Urban", "01.1.7.5.1.01", "index")),
            ("Annual CPI rate for aubergines in Maharashtra in October 2026",
             {"sector": "Combined", "category": "eggplants"},
             ("Maharashtra", "Combined", "01.1.7.2.1.03", "yoy")),
            ("Eggplant inflation in Kerala in October 2026", {"measure": "index"},
             ("Kerala", "Combined", "01.1.7.2.1.03", "yoy")),
            ("Transport inflation across India in August 2026", {"category": "headline"},
             ("All India", "Combined", "07", "yoy")),
        ]
        for question, changes, expected in cases:
            with self.subTest(question=question):
                output = self.turn(question, **changes)
                self.assertEqual(output["status"], "answered", output)
                scope = output["answer"]["scope"]
                self.assertEqual(tuple(scope[k] for k in ("geography", "sector", "category", "measure")), expected)
                plan = next(event for event in output["trace"] if event["stage"] == "accepted_plan")
                self.assertEqual(plan["origins"]["sector"], "defaulted" if expected[1] == "Combined" else "explicit")

    def test_comparison_contract_and_calendar_boundary(self):
        result = self.turn("MoM potato CPI in urban Gujarat in January 2026",
                           operation="difference", comparison_period="December 2025")
        self.assertEqual(result["status"], "answered", result)
        answer = result["answer"]
        self.assertEqual((answer["unit"], answer["comparison_period"]), ("percent_mom", "2025-12"))
        accepted = next(event for event in result["trace"] if event["stage"] == "accepted_plan")
        self.assertEqual(accepted["origins"]["comparison_period"], "derived")
        explicit = self.turn("Change in potato CPI index from December 2025 to January 2026 in Gujarat Urban")
        self.assertEqual(explicit["status"], "answered", explicit)
        self.assertEqual((explicit["answer"]["unit"], explicit["answer"]["scope"]["period"],
                          explicit["answer"]["comparison_period"]), ("index_point", "2026-01", "2025-12"))
        rates = self.turn("Percentage points of change in national headline inflation in September 2026 versus August 2026",
                          measure="index")
        self.assertEqual((rates["status"], rates["answer"]["unit"]), ("answered", "percentage_point"))
        conflicting = self.turn("MoM potato CPI in January 2026 compared to November 2025")
        self.assertIn("preceding calendar month", conflicting["answer"])
        self.assertEqual(conflicting["claims"], [])

    def test_clear_follow_up_survives_model_clarification(self):
        session = Session()
        self.turn("Combined rice CPI index in Assam in June 2026", session)
        override = self.turn("Urban instead, please.", session, operation="clarify", sector="Urban")
        self.assertEqual(override["status"], "answered", override)
        next_month = self.turn("And in September 2026?", session, operation="clarify")
        self.assertEqual(next_month["status"], "answered", next_month)
        self.assertEqual(next_month["answer"]["scope"]["sector"], "Urban")

    def test_model_can_interpret_a_grounded_comparison(self):
        question = "How much higher was the potato CPI in Gujarat in June 2026 than May 2026?"
        result = self.turn(question, operation="difference", period="June 2026", comparison_period="May 2026")
        self.assertEqual(result["status"], "answered", result)
        plan = next(event for event in result["trace"] if event["stage"] == "accepted_plan")
        self.assertEqual(plan["origins"]["operation"], "model_interpreted")
        self.assertEqual(self.turn(question)["status"], "clarification_required")

    def test_pending_override_blocks_then_recovers_without_losing_evidence(self):
        session = Session()
        self.assertEqual(self.turn("Urban rice index in Assam in August 2026", session)["status"], "answered")
        verified = session.previous
        invalid = self.turn("What about suburban?", session, geography="suburban")
        self.assertIn("sector", invalid["answer"])
        dependent = self.turn("And in September 2026?", session)
        self.assertEqual(dependent["claims"], [])
        self.assertIn("sector", dependent["answer"])
        self.assertIs(session.previous, verified)
        recovered = self.turn("Rural instead", session, operation="clarify", geography="Rural")
        self.assertEqual(recovered["status"], "answered", recovered)
        self.assertEqual(recovered["answer"]["scope"]["sector"], "Rural")
        self.assertEqual(recovered["answer"]["scope"]["period"], "2026-09")
        self.assertIsNone(session.pending)

    def test_known_override_survives_failed_retrieval(self):
        session = Session()
        self.turn("Combined potato index in Gujarat in August 2026", session)
        rejected = self.turn("Rural instead, in December 2027", session)
        self.assertEqual(rejected["status"], "unavailable")
        self.assertEqual(session.scope.sector, "Combined")
        result = self.turn("And in September 2026?", session)
        self.assertEqual(result["status"], "answered", result)
        self.assertEqual(result["answer"]["scope"]["sector"], "Rural")

    def test_failed_independent_scope_cannot_borrow_an_unrelated_geography(self):
        session = Session()
        self.turn("Rural potato inflation in Gujarat in August 2026", session)
        result = self.turn("Give rice inflation in December 2027", session)
        self.assertEqual(result["status"], "unavailable")
        continued = self.turn("July 2026 instead", session)
        self.assertEqual(continued["status"], "answered", continued)
        scope = continued["answer"]["scope"]
        self.assertEqual((scope["geography"], scope["sector"]), ("All India", "Combined"))

    def test_independent_question_cancel_reset_and_isolation(self):
        session = Session()
        self.turn("Rural potato inflation in Gujarat in August 2026", session)
        self.turn("What about suburban?", session)
        independent = self.turn("What was the combined tomato CPI index in Karnataka in March 2026?", session)
        self.assertEqual(independent["status"], "answered", independent)
        self.assertEqual(independent["answer"]["scope"]["geography"], "Karnataka")
        self.turn("What about suburban?", session)
        self.assertEqual(self.turn("Never mind", session)["status"], "cancelled")
        continued = self.turn("And in July 2026?", session)
        self.assertEqual(continued["answer"]["scope"]["sector"], "Combined")
        self.assertIsNone(session.pending)
        self.turn("What about suburban?", session)
        fresh = Session()
        self.assertNotEqual(self.turn("And in July 2026?", fresh)["status"], "answered")
        self.assertIsNone(fresh.scope)
        session.reset()
        self.assertEqual(vars(session), {"scope": None, "previous": None, "pending": None})

    def test_unsafe_or_ambiguous_constraints_never_default(self):
        cases = {
            "CPI in the Republic of Nowhere for July 2026": "geography",
            "CPI in Bihar and Atlantis in July 2026": "geography",
            "Show unobtainium inflation in Odisha in October 2026": "category",
            "Show suburban potato index in June 2026": "sector",
            "CPI for 2026-00": "month",
            "August 2026-08-12 CPI": "month",
            "CPI for August 2026 as of 2026-09-13": "as-of",
            "Only use releases published by 12 September 2026 for June 2026 CPI": "as-of",
            "CPI for Kerala versus Karnataka in August 2026": "geography",
            "Monthly inflation in Maharashtra in October 2026": "month-on-month",
            "Headline CPI between July 2026 and August 2026": "subtracted",
            "Urban and Rural CPI in Bihar in October 2026": "sector",
            "WPI for rice in August 2026": "outside",
            "Why did rice inflation increase in August 2026": "outside",
        }
        for question, message in cases.items():
            with self.subTest(question=question):
                response = self.turn(question)
                self.assertEqual(response["claims"], [])
                self.assertIn(message, response["answer"])

    def test_malformed_proposals_leave_no_claims_or_old_scope_fallback(self):
        session = Session()
        self.turn("Combined onion CPI in Kerala in August 2026", session)
        question = "Rural instead"
        for response in ("not JSON", "null", "[]", '{"operation":"lookup"}'):
            with self.subTest(response=response):
                class Raw:
                    def propose(self, prompt, schema):
                        return ModelCall(response, 0, 0, 0, 0)
                result = run(question, Registry(DEFAULT), session=session, provider=Raw())
                self.assertEqual(result["status"], "unavailable")
                self.assertEqual(result["claims"], [])
                self.assertEqual(session.scope.sector, "Combined")
        following = self.turn("And in July 2026?", session)
        self.assertEqual(following["claims"], [])

    def test_boundary_rejects_valid_data_in_wrong_conversational_scope(self):
        base = Plan("fact", "2026-08", geography="Bihar", sector="Rural", measure="index")
        candidate = Intent(**proposal(measure=None))
        request, evidence, _ = reconcile("And in July 2026?", candidate, base)
        corrupted = replace(request, scope=replace(request.scope, sector="Combined"))
        self.assertFalse(verify_semantics(evidence, corrupted, base, None, None))
        self.assertTrue(verify_semantics(evidence, request, base, None, None))
        result = self.turn("MoM potato CPI in urban Gujarat in January 2026")
        request, _, _ = reconcile("MoM potato CPI in urban Gujarat in January 2026", candidate)
        self.assertFalse(validate_answer(request, result["claims"][::-1], result["answer"]))
        self.assertFalse(validate_answer(request, result["claims"], {**result["answer"], "unit": "index_point"}))


if __name__ == "__main__":
    unittest.main()
