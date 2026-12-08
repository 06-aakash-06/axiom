from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from fractions import Fraction
import unittest

from src.axiom.data import QueryError
from src.axiom.dataset_qualification import VintagePolicy
from src.axiom.investigation_agent import bind_findings, investigate
from src.axiom.investigation_contracts import Budget, InvestigationSession, Objective
from src.axiom.investigation_tools import InvestigationTools
from src.axiom.local_ui import INVESTIGATION_EXAMPLE, investigation_view
from test_investigation_phase6e import Proposals, choice, compare_native, finish_headline, target


def native_tools(request):
    tools = InvestigationTools(request, Budget())
    with ThreadPoolExecutor() as pool:
        tools.execute(["discover", "compare c0"], pool)
    return tools


class ClaimVerification(unittest.TestCase):
    def test_rejects_wrong_scope_unit_value_and_swapped_operands(self):
        tools = native_tools(target())
        call = tools.history["compare c0"]
        finding, sources = bind_findings(tools, [call.id])
        self.assertEqual(finding["headline"][0]["observation_ids"], [row["id"] for row in sources])
        result = call.result
        wrong_series = replace(result.reference.series, geography="Delhi")
        other_measure = replace(result.reference.series, unit="index_point")
        for mutated in (
            replace(result, reference=replace(result.reference, series=wrong_series)),
            replace(result, reference=replace(result.reference, series=other_measure)),
            replace(result, unit="percent"),
            replace(result, value=Fraction(123)),
            replace(result, baseline=result.reference, reference=result.baseline),
            replace(result, reference=replace(result.reference, locators=result.baseline.locators)),
        ):
            with self.subTest(mutated=mutated):
                rogue = replace(call, result=mutated)
                tools.history[call.action] = rogue
                tools.trace[-1] = rogue
                with self.assertRaises(QueryError):
                    bind_findings(tools, [call.id])

    def test_rejects_changed_discovery_and_unverified_publication(self):
        request = target()
        tools = native_tools(request)
        original = tools.discovery
        call = tools.history["compare c0"]
        tools.discovery = replace(original, query=replace(original.query, start="concept:other"))
        with self.assertRaises(QueryError):
            bind_findings(tools, [call.id])
        tools.discovery = original
        native = request.target
        old = tools.observations[native]
        changed = replace(old, result=replace(old.result, publication_status="provisional"))
        tools.request = replace(request, vintage=VintagePolicy(require_final=True))
        tools.discovery = replace(original, query=tools.graph_query)
        tools.observations[native] = changed
        tools.trace[tools.trace.index(old)] = changed
        with self.assertRaises(QueryError):
            bind_findings(tools, [call.id])

    def test_fabricated_and_cross_run_handles_fail_even_for_same_scope(self):
        first = native_tools(target())
        second = native_tools(target())
        for ref in (first.history["compare c0"].id, "t999-fabricated"):
            with self.assertRaises(QueryError):
                bind_findings(second, [ref])
        self.assertTrue(bind_findings(second, [second.history["compare c0"].id])[1])


class ObjectiveCompletion(unittest.TestCase):
    def test_native_headline_only_is_partial_for_annual_explanation(self):
        result = investigate(target(), provider=compare_native())
        self.assertEqual(result["status"], "partial_findings")
        self.assertEqual(result["completeness"]["missing_obligations"], ["mechanical_comparators"])
        self.assertTrue(result["findings"]["headline"])

    def test_mechanism_remains_unresolved_despite_native_movement(self):
        request = replace(target(), objective=Objective.MECHANISM, mechanism="Retail supply constraints")
        result = investigate(request, provider=compare_native())
        self.assertEqual(result["status"], "insufficient_mechanism_evidence")
        self.assertFalse(result["completeness"]["objective_addressed"])
        self.assertIn("mechanism_identification", result["completeness"]["missing_obligations"])
        self.assertIn("mechanism", result["gaps"])

    def test_early_abstention_and_exhausted_rounds(self):
        abstained = investigate(target(), provider=Proposals(choice("abstain")))
        self.assertEqual(abstained["status"], "bounded_abstention")
        exhausted = investigate(target(), provider=Proposals(choice("discover")), budget=Budget(rounds=1))
        self.assertEqual(exhausted["status"], "execution_failure")

    def test_preview_and_reset_are_session_local(self):
        one, two = InvestigationSession(), InvestigationSession()
        _, preview = investigation_view({"scope": [INVESTIGATION_EXAMPLE]}, one)
        self.assertEqual(preview["status"], "confirmation_required")
        self.assertEqual(preview["scope"].target.geography, "Kerala")
        with self.assertRaises(QueryError):
            investigation_view({"confirm": [one.pending.token]}, two)
        investigation_view({"reset": ["1"]}, one)
        self.assertIsNone(one.pending)
