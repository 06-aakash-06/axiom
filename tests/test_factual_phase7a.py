from unittest import TestCase
from unittest.mock import patch

from src.axiom.factual import Intent, Session, resolve, run, verify_semantics
from src.axiom.registry import DEFAULT, Registry
from test_factual_phase6b import Model, proposal


class ScopeCoverageTests(TestCase):
    def test_unknown_modifiers_block_retrieval_and_verification(self):
        valid = "CPI index for Rice in Kerala (Rural) in September 2026"
        plan = resolve(valid, Intent(**proposal()))
        for scope in ("Kerala (Backwater Belt)", "Kerala Northern Foothills",
                      "Kerala Rural (Plantation households)", "Kerala - Orchard District",
                      "Backwater Belt Kerala"):
            question = valid.replace("Kerala (Rural)", scope)
            for fields in ({}, {"operation": "clarify", "sector": "Combined"},
                           {"geography": "Punjab", "sector": "Rural"}):
                with self.subTest(scope=scope, fields=fields), patch("src.axiom.factual.execute_plan") as execute:
                    result = run(question, Registry(DEFAULT), provider=Model(proposal(**fields)))
                    self.assertEqual(result["status"], "clarification_required")
                    self.assertEqual(result["claims"], [])
                    execute.assert_not_called()
                    self.assertFalse(verify_semantics(question, plan, None, None, None))

    def test_official_labels_and_distinct_leaf_codes(self):
        for label, expected in (("Rice", "01.1.1.1.1.01"), ("Rice PDS", "01.1.1.1.1.11"),
                                ("Milk: liquid", "01.1.4.1.1.01"),
                                ("Coffee: powder", "01.2.2.0.1.01")):
            with self.subTest(label=label):
                req = resolve(f"CPI index for {label} in Kerala in September 2026", Intent(**proposal()))
                self.assertEqual(req.scope.category, expected)

    def test_pending_measure_uses_new_scope_and_rejects_invalid_override(self):
        session = Session()
        def turn(text):
            return run(text, Registry(DEFAULT), session=session, provider=Model(proposal()))
        self.assertEqual(turn("CPI index for Rice in Kerala in September 2026")["status"], "answered")
        self.assertEqual(turn("In the CPI data, what was the rate for Sugar in Tripura (Rural) in September 2026?")["status"],
                         "clarification_required")
        result = turn("And the index for the same series.")
        self.assertEqual(result["status"], "answered")
        self.assertEqual(result["answer"]["scope"]["geography"], "Tripura")
        self.assertEqual(turn("And for Kerala (Orchard District)?")["claims"], [])
        self.assertEqual(turn("And in October 2026?")["claims"], [])
