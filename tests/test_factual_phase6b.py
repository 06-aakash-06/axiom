import json
import unittest

from src.axiom.data import Plan
from src.axiom.factual import FIELDS, Intent, Session, run, resolve, validate_answer, verify_binding
from src.axiom.registry import DEFAULT, Registry
from src.axiom.runtime import execute_plan
from src.discovery.model import ModelCall


def proposal(operation="lookup", measure="yoy", **spans):
    return {"operation": operation, "measure": measure, **dict.fromkeys(FIELDS), **spans}


class Model:
    def __init__(self, payload):
        self.payload = payload

    def propose(self, prompt, schema):
        return ModelCall(json.dumps(self.payload), 0, 0, 0, 0)


class Factual(unittest.TestCase):
    def setUp(self):
        self.registry = Registry(DEFAULT)

    def test_conversation_and_isolation(self):
        session = Session()
        turns = [
            ("What was onion inflation in Tamil Nadu in October 2026?",
             proposal(geography="Tamil Nadu", category="onion", period="October 2026"), "104.31"),
            ("How has it changed since September?",
             proposal("difference", None, comparison_period="September"), "-0.73"),
            ("What about Kerala?", proposal(measure=None, geography="Kerala"), "2.05"),
            ("What was the onion CPI index instead?", proposal(measure="index", category="onion"), "138.01"),
            ("What about brinjal?", proposal(measure=None, category="brinjal"), "101.98"),
        ]
        for question, payload, expected in turns:
            with self.subTest(question=question):
                result = run(question, self.registry, session=session, provider=Model(payload))
                self.assertEqual(result["status"], "answered", result)
                self.assertEqual(result["answer"]["value"], expected)
        for isolated in (Session(), session):
            isolated.reset()
            self.assertNotEqual(run("What about Kerala?", self.registry, session=isolated,
                                    provider=Model(turns[2][1]))["status"], "answered")

    def test_bad_scope_does_not_replace_context(self):
        old = Plan("fact", "2026-10", geography="Kerala")
        for question, status in [
            ("What was CPI inflation in Atlantis?", "clarification_required"),
            ("What was Suburban CPI inflation?", "clarification_required"),
            ("What was unobtainium inflation?", "clarification_required"),
            ("What was CPI inflation as of 2026-09-01?", "unsupported"),
            ("What was CPI inflation in December 2027?", "unavailable"),
        ]:
            with self.subTest(question=question):
                session = Session()
                session.scope = old
                payload = proposal(period="December 2027" if "December" in question else None)
                result = run(question, self.registry, session=session, provider=Model(payload))
                self.assertEqual(result["status"], status, result)
                self.assertEqual(session.scope, old)

    def test_resolver(self):
        for question, spans, expected in [
            ("Kerala Rural aubergine inflation October 2026", {}, ("Kerala", "Rural", "01.1.7.2.1.03")),
            ("Tamil Nadu Urban Food and beverages inflation October 2026", {},
             ("Tamil Nadu", "Urban", "01")),
            ("National Combined headline inflation October 2026", {}, ("All India", "Combined", "GENERAL")),
        ]:
            with self.subTest(question=question):
                req = resolve(question, Intent(**proposal(period="October 2026", **spans)))
                self.assertEqual((req.scope.geography, req.scope.sector, req.scope.category), expected)

    def test_monthly(self):
        response = run("Month-on-month onion movement in Kerala in October 2026", self.registry,
                       provider=Model(proposal("mom", "index", period="October 2026")))
        self.assertEqual(response["status"], "answered", response)
        self.assertEqual(response["answer"]["unit"], "percent_mom")
        self.assertEqual(response["answer"]["value"], "-3.0761")

    def test_independent_binding_and_render(self):
        expected = Plan("fact", "2026-10", geography="Kerala")
        wrong = execute_plan(Plan("fact", "2026-10"), self.registry)
        self.assertFalse(verify_binding(expected, wrong, self.registry)["verified"])
        payload = proposal(period="October 2026")
        q = "Kerala headline inflation in October 2026"
        result = run(q, self.registry, provider=Model(payload))
        request = resolve(q, Intent(**payload))
        self.assertTrue(validate_answer(request, result["claims"], result["answer"]))
        answer = {**result["answer"], "scope": wrong["claim"]}
        self.assertFalse(validate_answer(request, result["claims"], answer))

    def test_question_constraints_reconcile_conflicting_model(self):
        cases = [
            ("What was onion inflation in Kerala in October 2026?",
             proposal(geography="Tamil Nadu", period="October 2026"), "percent_yoy"),
            ("What was onion CPI index in Kerala in October 2026?", proposal(period="October 2026"), "index_point"),
            ("What was monthly price movement for onion in October 2026?", proposal(period="October 2026"), "percent_mom"),
        ]
        for question, payload, unit in cases:
            with self.subTest(question=question):
                result = run(question, self.registry, provider=Model(payload))
                self.assertEqual(result["status"], "answered", result)
                self.assertEqual(result["answer"]["unit"], unit)
        result = run("What was inflation in 2026-13?", self.registry, provider=Model(proposal()))
        self.assertEqual(result["status"], "clarification_required")
        self.assertEqual(result["claims"], [])

    def test_time_override_and_archive_edition(self):
        session = Session()
        session.scope = Plan("fact", "2026-10")
        result = run("What about final September 2026?", self.registry, session=session,
                     provider=Model(proposal(measure=None, period="September 2026", edition="final")))
        self.assertEqual(result["status"], "answered", result)
        self.assertEqual(result["answer"]["value"], "5.54")
        self.assertEqual(result["claims"][0]["operands"][0]["vintage_kind"], "as_issued")
