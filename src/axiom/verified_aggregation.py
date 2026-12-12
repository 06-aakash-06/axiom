"""Verified arithmetic aggregation over independently replayed published CPI facts."""

from decimal import Decimal, localcontext
from fractions import Fraction

from src.axiom.data import Plan, QueryError
from src.axiom.registry import Registry
from src.axiom.runtime import claim_metadata
from src.axiom.verifier import verify_record


def fact_plans(comparison):
    """Return the two exact native fact requests represented by a typed contrast."""
    if not isinstance(comparison, Plan) or comparison.operation != "comparison":
        raise QueryError("Published-fact aggregation requires a typed comparison plan.")
    first = Plan("fact", comparison.period, geography=comparison.geography, sector=comparison.sector,
                 category=comparison.category, measure="yoy", series=comparison.series)
    second = Plan("fact", comparison.comparison_period,
                  geography=comparison.other_geography or comparison.geography,
                  sector=comparison.other_sector or comparison.sector,
                  category=comparison.category, measure="yoy", series=comparison.series)
    return first, second


def aggregate_verified_facts(comparison, records, registry=None):
    """Check two source-bound facts, then derive their exact percentage-point difference."""
    if not isinstance(registry, Registry):
        registry = registry or Registry()
    if not isinstance(comparison, Plan) or comparison.operation != "comparison" or len(records) != 2:
        raise QueryError("A comparison needs exactly two independently retrieved fact records.")
    expected_plans = fact_plans(comparison)
    expected_claims = [claim_metadata(plan) for plan in expected_plans]
    verified = []
    for record, expected in zip(records, expected_claims, strict=True):
        if record.get("claim") != expected:
            raise QueryError("An aggregation dependency does not match the requested native scope.")
        verdict = verify_record(record, registry)
        if not verdict.get("verified"):
            raise QueryError(verdict.get("error", "A published fact did not independently verify."))
        verified.append(verdict)
    first, second = records
    if (first.get("snapshot_sha256") != second.get("snapshot_sha256")
            or len(first["operands"]) != 1 or len(second["operands"]) != 1):
        raise QueryError("Comparison facts must have one operand each from the same pinned snapshot.")
    a, b = first["operands"][0], second["operands"][0]
    same_dimensions = (a["period"] == b["period"] == comparison.period == comparison.comparison_period
                      and a["category"] == b["category"]
                      and a["sector"] == b["sector"]
                      and a["series"] == b["series"] == comparison.series
                      and a["base_year"] == b["base_year"] == 2024
                      and a["vintage_kind"] == b["vintage_kind"]
                      and a.get("status") == b.get("status"))
    expected_geographies = (comparison.geography, comparison.other_geography or comparison.geography)
    expected_sectors = (comparison.sector, comparison.other_sector or comparison.sector)
    if (not same_dimensions or (a["geography"], b["geography"]) != expected_geographies
            or (a["sector"], b["sector"]) != expected_sectors):
        raise QueryError("Comparison evidence differs in geography, population, period, vintage or native measure.")
    if (first["result"].get("published") is None or second["result"].get("published") is None
            or first["claim"].get("unit") != "percent_yoy" or second["claim"].get("unit") != "percent_yoy"):
        raise QueryError("Only two published YoY CPI rates can be aggregated as percentage points.")
    x = Fraction(Decimal(first["result"]["published"]))
    y = Fraction(Decimal(second["result"]["published"]))
    if (Fraction(a["yoy_centi"], 100) != x or Fraction(b["yoy_centi"], 100) != y):
        raise QueryError("Displayed published rates differ from their source-bound operands.")
    result = {"first": _format(x), "second": _format(y), "first_minus_second": _format(x - y)}
    document_by_identity = {}
    for record in records:
        for document in record["documents"]:
            document_by_identity[(document["path"], document.get("page"))] = document
    aggregate_record = {
        "schema_version": 2,
        "snapshot_sha256": first["snapshot_sha256"],
        "claim": claim_metadata(comparison),
        "rule": {"key": "verified-published-fact-difference@1", "mode": "exact_fact_aggregation",
                 "expression": "published YoY rate A minus published YoY rate B"},
        "operands": [a, b],
        "documents": list(document_by_identity.values()),
        "result": result,
        "source_claims": expected_claims,
        "verification": "independently_replayed_fact_dependencies_and_exact_fraction_difference",
    }
    return aggregate_record, {
        "verified": True,
        "verification_mode": "independent_published_fact_aggregation",
        "verified_fact_claims": expected_claims,
        "source_operands": 2,
        "formula": "published YoY rate A minus published YoY rate B",
        "exact_difference": result["first_minus_second"],
    }, verified


def execute_verified_comparison(comparison, registry=None):
    """Retrieve and replay the two facts before aggregating them; no semantic rule or model call."""
    from src.axiom.runtime import execute_plan

    registry = registry or Registry()
    records = [execute_plan(plan, registry) for plan in fact_plans(comparison)]
    aggregate, verdict, fact_verdicts = aggregate_verified_facts(comparison, records, registry)
    return aggregate, verdict, records, fact_verdicts


def _format(value):
    decimal = Decimal(value.numerator) / Decimal(value.denominator)
    with localcontext() as context:
        context.prec = 32
        return str(decimal.quantize(Decimal("0.000001")))
