"""Run the typed graph cases and export source-bound, compact evaluation evidence."""
import argparse
from collections import Counter
from dataclasses import asdict, is_dataclass, replace
from fractions import Fraction
import hashlib
import json
from pathlib import Path

from artifacts.phase6c.investigate import independent_values
from src.axiom.data import QueryError
from src.axiom.dataset_qualification import Status, VintagePolicy
from src.axiom.datasets import Request
from src.axiom.graph import GraphQuery, Obligation, SemanticGraph
from src.axiom.semantic_evidence import (
    AnnualChangeRequest, ComparatorRequest, ComparisonRequest, annual_change, comparator_effect,
    observation_ids, observed_relationship, verify_comparator, verify_observed_relationship,
)
from src.axiom.semantic_ontology import Edge, Kind, Node, Review, Relation, scope_for, series_id, VERSION
from src.axiom.semantic_review import MappingDecision, MappingProposal, review_mappings

SEP, OCT = "2026-09", "2026-10"
WINDOW = (SEP, OCT)


def safe_id(value):
    """Hash the native observation ID to avoid republishing locators or capture paths."""
    return hashlib.sha256(value.encode()).hexdigest()


def encode(value):
    if isinstance(value, Fraction):
        return str(value)
    if isinstance(value, Edge):
        return {**asdict(value), "id": value.id, "semantics": value.semantics}
    if is_dataclass(value):
        # Preserve edge identity and semantics for recursively encoded paths.
        return vars(value)
    raise TypeError(type(value).__name__)


def save(folder, name, payload):
    (folder / name).write_text(json.dumps(payload, default=encode, indent=2, sort_keys=True) + "\n")


def request(code, place, population="Combined"):
    return Request("cpi", code, place, OCT, "percent_yoy", population=population)


def relative(request, period):
    return replace(request, period=period)


def cases():
    onion, brinjal = "01.1.7.4.1.01", "01.1.7.2.1.03"
    return {
        "transport_tamil_nadu": request("07", "Tamil Nadu"),
        "onion_kerala": request(onion, "Kerala"),
        "brinjal_kerala": request(brinjal, "Kerala"),
        "onion_all_india": request(onion, "All India"),
        "onion_tamil_nadu_urban": request(onion, "Tamil Nadu", "Urban"),
    }


def verify_case(graph, result, oracle):
    checks = Counter()
    evidence = {}
    for candidate in result.candidates:
        if candidate.permitted_use == "rejected":
            continue
        rows = tuple(graph.data.retrieve(native) for native in candidate.requests)
        for native, row in zip(candidate.requests, rows):
            assert graph.data.verify(native, row)
            checks["source_replays"] += 1
            if native in oracle:
                assert row.value == oracle[native]
                checks["independently_extracted_operands"] += 1
        if candidate.obligation == Obligation.COMPARATORS:
            by_period = {native.period: native for native in candidate.requests}
            command = ComparatorRequest(by_period[SEP], by_period[OCT], result.query.vintage)
            derived = comparator_effect(command, graph.data)
            assert verify_comparator(command, derived, graph.data)
            evidence[candidate.id] = {
                "index_derived_baseline_yoy_percent": derived.baseline_yoy,
                "index_derived_reference_yoy_percent": derived.reference_yoy,
                "numerator_effect_pp": derived.numerator_effect_pp,
                "denominator_effect_pp": derived.denominator_effect_pp,
                "total_pp": derived.total_pp,
                "convention": derived.convention,
                "authority": derived.authority,
            }
            published = result.candidates[0]
            if published.permitted_use != "rejected":
                rate_change = annual_change(AnnualChangeRequest(*reversed(published.requests)), graph.data)
                evidence[candidate.id].update(
                    published_change_pp=rate_change.value,
                    published_minus_index_derived_change_pp=rate_change.value-derived.total_pp)
            checks["comparator_replays"] += 1
        else:
            operation = "difference" if rows[0].series.measure == "yoy" else "percent_change"
            comparison = graph.data.compare(*reversed(candidate.requests), operation)
            assert graph.data.verify_comparison(*reversed(candidate.requests), comparison)
            checks["comparison_replays"] += 1
            if all(native in oracle for native in candidate.requests):
                a, b = (oracle[native] for native in candidate.requests)
                expected = b-a if operation == "difference" else 100*(b-a)/a
                assert comparison.value == expected
                checks["independently_reproduced_changes"] += 1
            evidence[candidate.id] = {"operation": operation, "change": comparison.value, "unit": comparison.unit}
        evidence[candidate.id]["observations"] = [
            {"observation_id_sha256": safe_id(row.id), "source_sha256": row.source.digest, "period": row.period,
             "edition": row.edition, "vintage": row.vintage, "publication_status": row.publication_status,
             "observed": row.observed, "expected": row.expected} for row in rows
        ]
    return checks, evidence


def scoped_relationships(graph):
    def movement(native):
        return ComparisonRequest(native, relative(native, SEP), "percent_change")

    def annual(native):
        return AnnualChangeRequest(native, relative(native, SEP))

    brinjal = cases()["brinjal_kerala"]
    india = replace(cases()["onion_all_india"], unit="index_point")
    brinjal_wpi = Request("wpi", "1101020104", "All India", OCT, "index_point")
    onion_wpi = replace(brinjal_wpi, code="1101020103")
    pairs = {
        "onion_national_monthly": (movement(india), movement(onion_wpi)),
        "onion_national_annual": (annual(cases()["onion_all_india"]), annual(onion_wpi)),
        "brinjal_kerala_annual": (annual(brinjal), annual(Request("kerala_des", "4501", "Kerala", OCT, "INR/kg"))),
        "brinjal_kerala_cpi_and_national_wpi_monthly": (
            movement(replace(brinjal, unit="index_point")), movement(brinjal_wpi)),
        "crude_wpi_and_chennai_petrol_monthly": (
            movement(replace(brinjal_wpi, code="1204010001")),
            movement(Request("ppac", "petrol", "Chennai", OCT, "INR/litre"))),
    }
    expected = ("directional_divergence", "directional_divergence", "directional_divergence",
                "directional_alignment", "one_flat")
    records = {}
    for (case, (a, b)), expectation in zip(pairs.items(), expected):
        result = observed_relationship(a, b, graph.data)
        assert verify_observed_relationship(a, b, result, graph.data)
        assert result.alignment == expectation
        records[case] = {
            "edge": replace(result.edge, evidence_requirements=tuple(map(safe_id, result.edge.evidence_requirements))),
            "alignment": result.alignment,
            "inputs": (a, b),
            "evidence": [{"change": row.value, "unit": row.unit,
                          "rate_kind": getattr(row, "rate_kind", "native_monthly_change"),
                          "observation_id_sha256": tuple(map(safe_id, observation_ids(row)))}
                         for row in (result.left, result.right)],
        }
    return records


def extension(graph):
    daily = Request("ppac", "petrol", "Chennai", "2026-10-01", "INR/litre", frequency="daily")
    node = Node(series_id(daily), Kind.SERIES, "PPAC Chennai daily petrol", request=daily)
    edge = Edge("concept:petrol", Relation.MEASURED_BY, node.id, "Existing native PPAC daily retrieval.",
                "Phase 6C PPAC dataset contract", scope_for(graph.data.series(daily)),
                ("Exact daily dates.",), ("Chennai pump prices only.",),
                ("Verify the frozen PPAC PDF row and source hash.",), Review.PROPOSED)
    good = MappingProposal(node, edge, "demonstration proposal author")
    bad = MappingProposal(node, replace(edge, subject="concept:diesel"), "demonstration proposal author")
    reviews = (
        MappingDecision(good.digest, Review.REVIEWED, "simulated reviewer", "Native code and scope verified."),
        MappingDecision(good.digest, Review.ACCEPTED, "simulated reviewer", "Accept same-series context only."),
        MappingDecision(bad.digest, Review.REJECTED, "simulated reviewer", "Petrol cannot be mapped to diesel."),
    )
    pending, pending_records = review_mappings(graph.ontology, (good, bad))
    active, records = review_mappings(graph.ontology, (good, bad), reviews)
    assert node.id not in pending.nodes and node.id in active.nodes
    query = SemanticGraph(active).query(GraphQuery(daily, (daily.period, "2026-10-02")))
    assert query.candidates[0].qualification.status == Status.DIRECT
    return {"namespace": "simulated review demonstration", "proposals": (good, bad), "pending": pending_records,
            "decisions": reviews, "outcomes": records, "daily_query": query}


def main():
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("output", type=Path)
    folder = args.parse_args().output
    folder.mkdir(parents=True, exist_ok=True)
    graph = SemanticGraph()
    ontology = graph.ontology
    save(folder, "ontology.json", {"version": VERSION, "nodes": tuple(ontology.nodes.values()),
                                   "edges": ontology.edges})
    oracle = independent_values()
    totals, results = Counter(), {}
    for name, target in cases().items():
        query = GraphQuery(target, WINDOW, comparators=True)
        result = graph.query(query)
        checks, evidence = verify_case(graph, result, oracle)
        totals.update(checks)
        results[name] = {"result": result, "verification": checks, "evidence": evidence}
    old = relative(cases()["onion_kerala"], "2025-10")
    missing = graph.query(GraphQuery(old, ("2025-09", "2025-10"), comparators=True))
    assert missing.candidates[0].qualification.status == Status.INSUFFICIENT
    assert next(c for c in missing.candidates if c.obligation == Obligation.COMPARATORS
                ).qualification.status == Status.INSUFFICIENT
    strict_vintage = graph.query(GraphQuery(cases()["onion_kerala"], WINDOW,
                                           vintage=VintagePolicy(allow_unknown=False)))
    assert any(row.qualification.status == Status.UNKNOWN for row in strict_vintage.candidates)
    save(folder, "demonstrations.json", results)
    save(folder, "negative-cases.json", {"missing_required_observations": missing,
                                        "unknown_vintage_disallowed": strict_vintage})
    relationships = scoped_relationships(graph)
    save(folder, "observed-relationships.json", relationships)
    save(folder, "mapping-review.json", extension(graph))
    summary = {
        "ontology_nodes": len(ontology.nodes), "ontology_edges": len(ontology.edges),
        "node_kinds": Counter(node.kind for node in ontology.nodes.values()),
        "edge_types": Counter(edge.relation for edge in ontology.edges),
        "verification": totals, "descriptive_relationship_replays": len(relationships),
        "cases": {name: {"uses": Counter(c.permitted_use for c in value["result"].candidates),
                         "hypotheses": len(value["result"].hypotheses),
                         "dependencies": len(value["result"].dependencies)}
                  for name, value in results.items()},
    }
    save(folder, "summary.json", summary)
    print(json.dumps(summary, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
