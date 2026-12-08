"""Typed contract expectations independent of the demonstration runner."""
from collections import Counter
from dataclasses import replace
from fractions import Fraction
import unittest

from src.axiom.data import QueryError
from src.axiom.dataset_qualification import Status, VintagePolicy, VintageStatus, geography_id, qualify
from src.axiom.datasets import CoverageError, Request
from src.axiom.graph import Direction, GraphQuery, Obligation, SemanticGraph
from src.axiom.semantic_evidence import (
    AnnualChangeRequest, ComparatorRequest, ComparisonRequest, comparator_effect, observed_relationship,
    verify_comparator, verify_observed_relationship,
)
from src.axiom.semantic_ontology import Edge, Kind, Node, Ontology, Relation, Review, scope_for, series_id
from src.axiom.semantic_review import MappingDecision, MappingProposal, review_mappings

SEP, OCT = "2026-09", "2026-10"
WINDOW = (SEP, OCT)
ONION, BRINJAL = "01.1.7.4.1.01", "01.1.7.2.1.03"


def cpi(code, place="Kerala", unit="percent_yoy", population="Combined"):
    return Request("cpi", code, place, OCT, unit, population=population)


def mapping_proposals(graph):
    original = graph.resolve(Request("ppac", "petrol", "Chennai", OCT, "INR/litre"))[0]
    request = replace(original.request, frequency="daily", period="2026-10-01")
    node = Node(series_id(request), Kind.SERIES, "Chennai daily petrol", request=request)
    edge = Edge("concept:petrol", Relation.MEASURED_BY, node.id, "Native daily PPAC petrol.",
                "Phase 6C PPAC adapter", scope_for(graph.data.series(request)),
                ("Use an exact observation date.",), ("Evidence covers Chennai only.",),
                ("Verify the PPAC source hash and row.",), Review.PROPOSED)
    return MappingProposal(node, edge, "fixture author"), MappingProposal(
        node, replace(edge, subject="concept:diesel"), "fixture author")


def decisions(proposal, final):
    return (MappingDecision(proposal.digest, Review.REVIEWED, "fixture reviewer", "Checked native contract."),
            MappingDecision(proposal.digest, final, "fixture reviewer", "Applied mapping scope policy."))


class SemanticTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.graph = SemanticGraph()

    def query(self, target, **kwargs):
        return self.graph.query(GraphQuery(target, WINDOW, **kwargs))

    def test_frozen_candidate_expectations(self):
        expected = (
            (cpi("07", "Tamil Nadu"), {
                ("wpi", "1204010001", "All India"): Status.CONTEXT,
                ("ppac", "petrol", "Chennai"): Status.CONTEXT,
                ("ppac", "diesel", "Chennai"): Status.CONTEXT,
            }, 10),
            (cpi(ONION), {
                ("wpi", "1101020103", "All India"): Status.CONTEXT,
                ("kerala_des", "4500", "Kerala"): Status.CONTEXT,
                ("kerala_des", "4487", "Kerala"): Status.CONTEXT,
            }, 2),
            (cpi(BRINJAL), {
                ("wpi", "1101020104", "All India"): Status.CONTEXT,
                ("kerala_des", "4501", "Kerala"): Status.CONTEXT,
            }, 2),
            (cpi(ONION, "All India"), {
                ("wpi", "1101020103", "All India"): Status.CONTEXT,
                ("kerala_des", "4500", "Kerala"): Status.INCOMPATIBLE,
                ("kerala_des", "4487", "Kerala"): Status.INCOMPATIBLE,
            }, 2),
            (cpi(ONION, "Tamil Nadu", population="Urban"), {
                ("wpi", "1101020103", "All India"): Status.CONTEXT,
                ("kerala_des", "4500", "Kerala"): Status.INCOMPATIBLE,
                ("kerala_des", "4487", "Kerala"): Status.INCOMPATIBLE,
            }, 2),
        )
        for request, complements, cpi_count in expected:
            with self.subTest(request=request):
                result = self.query(request)
                other = {(r.dataset, r.code, r.geography): item.qualification.status
                         for item in result.candidates if (r := item.requests[0]).dataset != "cpi"}
                self.assertEqual(other, complements)
                self.assertEqual(sum(item.requests[0].dataset == "cpi" for item in result.candidates), cpi_count)
                self.assertEqual(Counter(item.permitted_use for item in result.candidates)["direct_native_calculation"], 1)
                self.assertTrue(all((row.requests[0].geography, row.requests[0].population) ==
                                    (request.geography, request.population) for row in result.candidates
                                    if row.requests[0].dataset == "cpi"))

    def test_ids_schema_and_identity(self):
        original = cpi(ONION)
        a, = self.graph.resolve(original)
        b, = self.graph.resolve(replace(original, period=SEP))
        self.assertEqual(a.id, b.id)
        self.assertEqual({node.kind for node in self.graph.resolve("onion")}, {Kind.CATEGORY, Kind.CONCEPT})
        self.assertEqual(self.graph.resolve("concept:onion")[0].kind, Kind.CONCEPT)
        with self.assertRaisesRegex(QueryError, "unique"):
            self.query(original, start="onion")
        native = self.query(original)
        scoped = self.query(original, start="cpi:category:" + ONION)
        self.assertEqual({c.series for c in native.candidates}, {c.series for c in scoped.candidates})
        self.assertEqual(scoped.candidates[0].path[-1].destination, a.id)
        shared = self.query(original, start="concept:onion")
        self.assertEqual({c.series for c in native.candidates}, {c.series for c in shared.candidates})
        self.assertEqual([step.edge.relation for step in shared.candidates[0].path],
                         [Relation.IS_A, Relation.MEASURED_BY])
        spec = self.graph.ontology
        with self.assertRaisesRegex(QueryError, "Duplicate node"):
            Ontology((*spec.nodes.values(), a), spec.edges)
        with self.assertRaisesRegex(QueryError, "Invalid relationship endpoint"):
            Ontology(tuple(spec.nodes.values()), (*spec.edges, Edge(a.id, Relation.COMPONENT_OF,
                     "concept:onion", "Invalid", "Fixture")))

    def test_depth_cycles_and_direction(self):
        transport = cpi("07", "Tamil Nadu")
        shallow = self.query(transport, max_depth=0)
        self.assertEqual(len(shallow.candidates), 1)
        self.assertFalse(shallow.hypotheses)
        self.assertFalse(self.query(transport, direction=Direction.NONE).hypotheses)
        upstream = self.query(transport)
        self.assertTrue(upstream.hypotheses)
        for hypothesis in upstream.hypotheses:
            step = hypothesis.path[-1]
            self.assertFalse(step.forward)
            self.assertEqual(step.edge.status, Review.PROPOSED)
            self.assertEqual(step.destination, step.edge.subject)
            self.assertTrue(hypothesis.missing_evidence)
        petrol = cpi("07.2.2.2.1.01", "Tamil Nadu")
        downstream = self.query(petrol, direction=Direction.DOWNSTREAM)
        self.assertTrue(any(h.path[-1].edge.object == "cpi:category:07.3" and h.path[-1].forward
                            for h in downstream.hypotheses))
        with self.assertRaises(QueryError):
            self.query(transport, max_depth=9)
        # Explicit reverse potential pathways create a cycle for upstream traversal.
        base = self.graph.ontology
        edge = next(e for e in base.edges if e.relation == Relation.POTENTIALLY_INFLUENCES
                    and e.object == "cpi:category:07.2.2" and e.subject == "concept:petrol")
        cyclic = Ontology(tuple(base.nodes.values()), (*base.edges, replace(
            edge, subject=edge.object, object=edge.subject)))
        result = SemanticGraph(cyclic).query(GraphQuery(transport, WINDOW))
        self.assertEqual(len(result.candidates), len({c.series for c in result.candidates}))
        self.assertEqual(len(result.hypotheses), len({h.path[-1].edge.id for h in result.hypotheses}))
        self.assertTrue(all(len(c.path) <= 8 for c in result.candidates))

    def test_market_grades_and_non_substitution(self):
        self.assertEqual(geography_id("Kerala", "state"), geography_id("Kerala", "state_or_ut"))
        self.assertNotEqual(geography_id("Chennai", "city"), geography_id("Tamil Nadu", "state_or_ut"))
        scopes = self.query(cpi(ONION)).candidates
        des = [candidate for candidate in scopes if candidate.requests[0].dataset == "kerala_des"]
        self.assertEqual(len(des), 2)
        self.assertEqual(len({candidate.series for candidate in des}), 2)
        for candidate in des:
            findings = {f.dimension: f.status for f in candidate.qualification.findings}
            self.assertEqual(findings["geography"], Status.DIRECT)
            self.assertEqual(findings["sector_or_population"], Status.CONTEXT)
            self.assertEqual(findings["measure_unit_and_base"], Status.CONTEXT)
        self.assertEqual({edge.object for edge in self.graph.ontology.edges
                          if edge.subject in {candidate.series for candidate in scopes}
                          and edge.relation == Relation.MARKET_STAGE},
                         {"market:household_consumer", "market:wholesale", "market:sampled_commodity_retail"})
        petrol = next(c for c in self.query(cpi("07", "Tamil Nadu")).candidates
                      if c.requests[0].code == "petrol")
        self.assertEqual((petrol.requests[0].geography, petrol.permitted_use),
                         ("Chennai", "contextual_same_series_calculation"))
        with self.assertRaises(QueryError):
            self.graph.data.compare(petrol.requests[0], cpi("07", "Tamil Nadu"), "difference")

    def test_obligation_periods_and_vintage(self):
        request = cpi(ONION)
        result = self.query(request, comparators=True)
        direct, = [c for c in result.candidates if c.obligation == Obligation.COMPARATORS]
        self.assertEqual({r.unit for r in direct.requests}, {"index_point"})
        self.assertEqual({r.period for r in direct.requests}, {*WINDOW, "2025-09", "2025-10"})
        self.assertEqual(direct.qualification.status, Status.DIRECT)
        self.assertEqual(len(result.dependencies), 2)
        self.assertTrue(all(len(dep.operand_roles) == 4 for dep in result.dependencies))
        self.assertEqual(result.candidates[0].qualification.status, Status.DIRECT)
        older = replace(request, period="2025-10")
        blocked = qualify(older, request, ("2025-10",), evidence_obligation=True, datasets=self.graph.data)
        self.assertEqual(blocked.status, Status.INSUFFICIENT)
        wpi = next(c for c in result.candidates if c.requests[0].dataset == "wpi")
        self.assertEqual(wpi.qualification.vintage, VintageStatus.ALLOWED_UNKNOWN)
        restricted = self.query(request, vintage=VintagePolicy(allow_unknown=False))
        self.assertEqual(next(c for c in restricted.candidates if c.series == wpi.series).qualification.status,
                         Status.UNKNOWN)
        ppac = Request("ppac", "diesel", "Chennai", OCT, "INR/litre")
        for policy, expected in (
            (VintagePolicy(edition="posted table", require_final=True), VintageStatus.INCOMPATIBLE),
            (VintagePolicy(edition="posted table", vintage="2026-11-07"), VintageStatus.UNAVAILABLE),
            (VintagePolicy(edition="posted table", vintage="2026-11-06"), VintageStatus.ALLOWED_UNKNOWN),
        ):
            self.assertEqual(qualify(ppac, ppac, WINDOW, vintage_policy=policy,
                                     datasets=self.graph.data).vintage, expected)
        known = self.graph.data.retrieve(request)
        self.assertEqual(qualify(request, request, (OCT,), vintage_policy=VintagePolicy(vintage=known.vintage),
                                 datasets=self.graph.data).vintage, VintageStatus.COMPATIBLE)

    def test_independent_comparator_arithmetic(self):
        b = cpi("07", "Tamil Nadu", "index_point")
        a = replace(b, period=SEP)
        request = ComparatorRequest(a, b)
        result = comparator_effect(request, self.graph.data)
        # Frozen 6C transport CPI operands, expressed in hundredths.
        x, y, u, v = map(Fraction, (10530, 10068, 10545, 10013))
        self.assertEqual(result.numerator_effect_pp, 100 * (u-x) / y)
        self.assertEqual(result.denominator_effect_pp, 100*u*(y-v)/(y*v))
        self.assertEqual(result.total_pp, result.numerator_effect_pp + result.denominator_effect_pp)
        self.assertTrue(verify_comparator(request, result, self.graph.data))
        self.assertFalse(verify_comparator(replace(request, vintage=VintagePolicy(require_final=True)),
                                           result, self.graph.data))
        self.assertFalse(verify_comparator(request, replace(result, total_pp=0), self.graph.data))
        with self.assertRaises(CoverageError):
            comparator_effect(ComparatorRequest(replace(a, period="2025-09"), b), self.graph.data)
        with self.assertRaises(QueryError):
            comparator_effect(ComparatorRequest(replace(a, geography="Kerala"), b), self.graph.data)

    def test_divergences_are_window_specific(self):
        def movement(r):
            return ComparisonRequest(r, replace(r, period=SEP), "percent_change")

        onion = (movement(cpi(ONION, "All India", "index_point")),
                 movement(Request("wpi", "1101020103", "All India", OCT, "index_point")))
        brinjal = tuple(AnnualChangeRequest(r, replace(r, period=SEP)) for r in
                        (cpi(BRINJAL), Request("kerala_des", "4501", "Kerala", OCT, "INR/kg")))
        for a, b in (onion, brinjal):
            result = observed_relationship(a, b, self.graph.data)
            self.assertEqual(result.alignment, "directional_divergence")
            self.assertEqual(result.edge.scope.periods, WINDOW)
            self.assertTrue(verify_observed_relationship(a, b, result, self.graph.data))
            self.assertFalse(verify_observed_relationship(a, b, replace(result, alignment="both_flat"), self.graph.data))

    def test_extension_review_and_rejection(self):
        valid, invalid = mapping_proposals(self.graph)
        base = self.graph.ontology
        pending, audits = review_mappings(base, (valid, invalid))
        self.assertNotIn(valid.node.id, pending.nodes)
        self.assertEqual(audits[0].status, Review.PROPOSED)
        self.assertIsNotNone(audits[1].validation_error)
        reviewed, _ = review_mappings(base, (valid,), decisions(valid, Review.ACCEPTED)[:1])
        self.assertNotIn(valid.node.id, reviewed.nodes)
        active, audits = review_mappings(base, (valid, invalid),
                                         (*decisions(valid, Review.ACCEPTED), *decisions(invalid, Review.REJECTED)))
        self.assertIn(valid.node.id, active.nodes)
        self.assertEqual([record.status for record in audits], [Review.ACCEPTED, Review.REJECTED])
        extended = SemanticGraph(active)
        result = extended.query(GraphQuery(cpi("07", "Tamil Nadu"), WINDOW))
        daily = next(c for c in result.candidates if c.series == valid.node.id)
        self.assertEqual(daily.permitted_use, "rejected")
        self.assertEqual(daily.requests, ())
        directly = extended.query(GraphQuery(valid.node.request, ("2026-10-01", "2026-10-02")))
        self.assertEqual(directly.candidates[0].qualification.status, Status.DIRECT)
        with self.assertRaisesRegex(QueryError, "Invalid mapping cannot be accepted"):
            review_mappings(base, (invalid,), decisions(invalid, Review.ACCEPTED))
        with self.assertRaisesRegex(QueryError, "independent reviewer"):
            review_mappings(base, (valid,), (replace(decisions(valid, Review.ACCEPTED)[0],
                                                    reviewer=valid.author),))


if __name__ == "__main__":
    unittest.main()
