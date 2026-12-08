import json
from dataclasses import replace
from fractions import Fraction
from threading import Barrier, current_thread
import unittest

from src.axiom.data import QueryError, catalogue
from src.axiom.dataset_qualification import Status, VintagePolicy
from src.axiom.datasets import CITIES, Request
from src.axiom.graph import CatalogueGraph, GraphQuery, Obligation
from src.axiom.investigation_agent import confirm, investigate, stage_override, stage_question
from src.axiom.investigation_contracts import Budget, InvestigationRequest, InvestigationSession, Objective, Purpose
from src.axiom.investigation_tools import AvailableSources
from src.axiom.semantic_ontology import Kind
from src.discovery.model import ModelCall


def target(code="01.1.7.2.1.01", geography="Kerala", population="Rural", unit="percent_yoy",
           period="2026-10", baseline="2026-09", purpose=Purpose.CONTEXT, **options):
    return InvestigationRequest(Request("cpi", code, geography, period, unit, population=population),
                                baseline, Objective.MOVEMENT, purpose, **options)


def choice(first, parallel=(), findings=(), plan="establish_movement"):
    return {"plan": plan, "first": first, "parallel": list(parallel), "findings": list(findings)}


class Proposals:
    def __init__(self, *steps):
        self.steps = iter(steps)
        self.contexts = []

    def propose(self, prompt, schema):
        context = json.loads(prompt.split(" Context: ", 1)[1])
        self.contexts.append(context)
        action = next(self.steps)
        if callable(action):
            action = action(context, schema)
        return ModelCall(json.dumps(action), 0, 0, 0, 0)


def finish_headline(context, _):
    ref, *_ = next(row for row in context["prior_results"] if row[1] == "compare c0")
    return choice(f"report {ref}", plan="finish")


def compare_native(*args, **kwargs):
    return Proposals(choice("discover"), choice("compare c0"), finish_headline)


def select(context, *, dataset, unit=None, label=None, geography=None, eligibility="eligible"):
    return next(row[0] for row in context["candidates"]
                if row[2] == dataset and row[-1] == eligibility and (unit is None or row[4] == unit)
                and (label is None or row[1] == label) and (geography is None or row[3] == geography))


class CatalogueInvestigations(unittest.TestCase):
    def test_any_catalogue_target_resolves_without_cartesian_materialisation(self):
        r = target("03", "Maharashtra", "Urban")
        graph = CatalogueGraph(r.target)
        self.assertEqual(len(catalogue()["categories"]),
                         sum(n.kind == Kind.CATEGORY for n in graph.ontology.nodes.values()))
        self.assertLess(sum(n.kind == Kind.SERIES for n in graph.ontology.nodes.values()), 80)
        self.assertEqual(graph.resolve(r.target)[0].label, "Clothing and footwear")
        discovery = graph.query(GraphQuery(r.target, (r.baseline, r.target.period), comparators=True))
        self.assertTrue(discovery.structure)
        self.assertEqual(len(discovery.dependencies), 2)
        self.assertTrue(any(c.obligation == Obligation.COMPARATORS for c in discovery.candidates))
        with self.assertRaises(QueryError):
            graph.query(GraphQuery(replace(r.target, geography="Kerala"), (r.baseline, r.target.period)))

    def test_known_scope_missing_observations_and_unknown_series(self):
        r = target("03", "Maharashtra", "Urban", period="2025-10", baseline="2025-09")
        graph = CatalogueGraph(r.target)
        self.assertTrue(graph.resolve(r.target))
        d = graph.query(GraphQuery(r.target, (r.baseline, r.target.period), comparators=True))
        self.assertEqual(d.candidates[0].qualification.status, Status.INSUFFICIENT)
        with self.assertRaises(QueryError):
            CatalogueGraph(replace(r.target, code="unknown"))
        with self.assertRaises(QueryError):
            CatalogueGraph(replace(r.target, population="District"))

    def test_ppac_all_cities_and_conservative_des_scope(self):
        data = AvailableSources()
        for city in CITIES:
            for frequency, period in (("daily", "2026-10-01"), ("monthly", "2026-10")):
                r = Request("ppac", "diesel", city, period, "INR/litre", frequency)
                self.assertTrue(CatalogueGraph(r).resolve(r))
                self.assertTrue(data.verify(r, data.retrieve(r)))
        for place, permitted in (("Kerala", "contextual_same_series_calculation"), ("West Bengal", "rejected")):
            r = target(geography=place)
            d = CatalogueGraph(r.target).query(GraphQuery(r.target, (r.baseline, r.target.period)))
            des = next(c for c in d.candidates if c.series.startswith("series:kerala_des:4513:"))
            self.assertEqual(des.permitted_use, permitted)
        r = target("07.2.2.2.1.01", "Maharashtra", "Urban", "index_point")
        d = CatalogueGraph(r.target).query(GraphQuery(r.target, (r.baseline, r.target.period)))
        self.assertEqual([c.requests[0].geography for c in d.candidates
                          if c.series.startswith("series:ppac") and c.permitted_use != "rejected"], ["Mumbai"])

    def test_vintage_policy_and_impossible_dates(self):
        with self.assertRaises(QueryError):
            target(baseline="2026-10")
        with self.assertRaises(QueryError):
            target(baseline="2026-13")
        r = target(vintage=VintagePolicy(allow_unknown=False))
        d = CatalogueGraph(r.target).query(GraphQuery(r.target, (r.baseline, r.target.period), vintage=r.vintage))
        self.assertTrue(any(c.qualification.status == Status.UNKNOWN and c.series.startswith("series:kerala_des:")
                            for c in d.candidates))


class AgentInvestigations(unittest.TestCase):
    def test_iterative_invalid_evidence_replan_and_unsupported_claim_rejection(self):
        r = target(geography="West Bengal")

        def rejected(context, _):
            return choice("compare " + select(context, dataset="kerala_des", eligibility="excluded"))

        def repair(context, _):
            self.assertEqual(context["prior_results"][-1][2], "failed")
            return choice("compare c0")

        def unsupported(context, _):
            return choice("report causal-effect=42%", plan="finish")

        provider = Proposals(choice("discover"), rejected, repair, unsupported, finish_headline)
        result = investigate(r, provider=provider)
        self.assertEqual(result["termination"], "model_finished")
        self.assertEqual(result["model_calls"], 5)
        self.assertTrue(result["findings"]["headline"])
        self.assertFalse(result["findings"]["contextual"])
        self.assertIn("complementary", result["gaps"])
        self.assertIn("verified publishable", result["model_rounds"][3]["error"])
        self.assertTrue(all(item["series"].geography == "West Bengal" for item in result["sources"]))

    def test_physical_overlap_and_calculation_dependencies(self):
        synchronized = Barrier(2)

        class RendezvousSources(AvailableSources):
            def retrieve(self, request):
                if current_thread().name.startswith("ThreadPoolExecutor") and not getattr(self, "joined", False):
                    self.joined = True
                    synchronized.wait(timeout=5)
                return super().retrieve(request)

        def batch(context, _):
            des = select(context, dataset="kerala_des")
            decomp = next(row[0] for row in context["candidates"] if row[6] == "cpi_index_comparators")
            return choice("compare c0", ("compare " + des, "decompose " + decomp))

        def finish(context, _):
            ids = [row[0] for row in context["prior_results"] if row[2] == "verified"]
            return choice("report " + ids[0], findings=ids[1:])

        result = investigate(target(), provider=Proposals(choice("discover"), batch, finish),
                             budget=Budget(workers=2), source_factory=RendezvousSources)
        calls = {c.id: c for c in result["trace"]}
        retrieves = [c for c in calls.values() if c.action.startswith("retrieve ")]
        self.assertGreater(min(retrieves[0].end_ns, retrieves[1].end_ns),
                           max(retrieves[0].start_ns, retrieves[1].start_ns))
        for row in calls.values():
            self.assertTrue(row.success, row.error)
            self.assertTrue(all(calls[ref].end_ns <= row.start_ns for ref in row.dependencies))
        comparator, = result["findings"]["mathematical"]
        self.assertEqual(comparator["derived_rate_change"],
                         comparator["current_index_effect"] + comparator["prior_year_index_effect"])
        self.assertIsInstance(comparator["derived_rate_change"], Fraction)
        self.assertEqual(len(comparator["observation_ids"]), 4)

    def test_missing_capture_still_returns_verified_cpi(self):
        class MissingCapture(AvailableSources):
            def retrieve(self, request):
                if request.dataset == "kerala_des":
                    from src.axiom.datasets import CoverageError
                    raise CoverageError("Frozen DES capture is unavailable.")
                return super().retrieve(request)

        result = investigate(target(), provider=compare_native(), source_factory=MissingCapture)
        self.assertEqual(result["status"], "partial_findings")
        self.assertIn("mechanical_comparators", result["completeness"]["missing_obligations"])
        self.assertIn("complementary", result["gaps"])
        self.assertTrue(any("DES capture" in " ".join(messages) for messages in result["gaps"].values()))

    def test_annual_divergence_preserves_units_and_deduplicates_relationship(self):
        r = target("01.1.7.2.1.03", "Kerala", "Combined")

        def annual(context, _):
            des = select(context, dataset="kerala_des")
            return choice("annual c0", ("annual " + des,))

        def compare(context, _):
            first, second = (row[0] for row in context["prior_results"] if row[1].startswith("annual "))
            return choice(f"relate {first} {second}", (f"relate {second} {first}",))

        def finish(context, _):
            relation = next(row[0] for row in context["prior_results"] if row[1].startswith("relate "))
            headline = next(row[0] for row in context["prior_results"] if row[1] == "annual c0")
            return choice("report " + headline, findings=(relation,))

        result = investigate(r, provider=Proposals(choice("discover"), annual, compare, finish))
        relation, = result["findings"]["relationships"]
        self.assertEqual(relation["observed_direction"], "directional_divergence")
        self.assertEqual(relation["left"]["rate_kind"], "published")
        self.assertEqual(relation["right"]["rate_kind"], "derived_from_native_levels")
        self.assertEqual(sum(c.action.startswith("relate") for c in result["trace"]), 1)

    def test_tool_budget_round_budget_and_repeated_unproductive_plan(self):
        r = target()
        limited = investigate(r, provider=Proposals(choice("discover"), choice("compare c0")),
                              budget=Budget(tools=4))
        self.assertEqual(limited["termination"], "tool_budget")
        self.assertLessEqual(limited["tool_calls"], 4)
        rounds = investigate(r, provider=Proposals(choice("discover")), budget=Budget(rounds=1))
        self.assertEqual(rounds["termination"], "round_budget")
        stalled = investigate(r, provider=Proposals(choice("discover"), choice("sql arbitrary"), choice("sql arbitrary")))
        self.assertEqual(stalled["termination"], "no_progress")
        self.assertEqual(sum(not c.success for c in stalled["trace"]), 1)
        self.assertFalse(stalled["sources"])

    def test_sessions_confirmation_revision_history_and_reset(self):
        one, two = InvestigationSession(), InvestigationSession()
        prompt = "Explain Tomato CPI annual inflation in Kerala (Rural) from 2026-09 to 2026-10 with qualified context."
        self.assertIsNone(stage_question(one, "Why did it rise?").token)
        proposal = stage_question(one, prompt)
        proposal_two = stage_question(two, prompt)
        self.assertIsNotNone(proposal.token)
        self.assertIsNone(one.current)
        with self.assertRaises(QueryError):
            confirm(one, proposal_two.token)
        previous = confirm(one, proposal.token, provider=compare_native())
        self.assertIsNone(two.current)
        bad = stage_override(one, target={"geography": "Chennai"})
        self.assertIsNone(bad.token)
        self.assertIs(one.current, previous)
        revised = stage_override(one, target={"geography": "West Bengal", "population": "Combined", "unit": "index_point"})
        next_result = confirm(one, revised.token, provider=compare_native())
        self.assertEqual(one.history, [previous])
        self.assertTrue(all(row["series"].geography == "West Bengal" for row in next_result["sources"]))
        self.assertTrue(all(row["series"].unit == "index_point" for row in next_result["sources"]))
        with self.assertRaises(QueryError):
            confirm(one, revised.token)
        one.reset()
        self.assertIsNone(one.current)
        self.assertEqual(one.history, [])
        self.assertIsNotNone(two.pending)

    def test_native_purpose_disallows_complement_even_when_qualified(self):
        def forbidden(context, _):
            return choice("observe " + select(context, dataset="kerala_des", eligibility="excluded"))

        result = investigate(target(purpose=Purpose.NATIVE),
                             provider=Proposals(choice("discover"), forbidden, choice("compare c0"), finish_headline))
        self.assertTrue(result["findings"]["headline"])
        self.assertTrue(any(not c.success and "evidence purpose" in c.error for c in result["trace"]))
        self.assertFalse(any(":kerala_des:" in c.action for c in result["trace"] if c.action.startswith("retrieve")))
