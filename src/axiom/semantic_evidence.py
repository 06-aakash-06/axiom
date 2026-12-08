"""Bound statistical diagnostics and scoped evidence relations for Phase 6E."""
from dataclasses import dataclass, replace
from fractions import Fraction
from subprocess import SubprocessError

from src.axiom.data import QueryError, shift
from src.axiom.dataset_qualification import Status, VintagePolicy, qualify
from src.axiom.datasets import Comparison, FrozenDatasets, Observation, Request
from src.axiom.registry import fingerprint
from src.axiom.semantic_ontology import Edge, EdgeScope, Kind, Node, Relation, geography_id


@dataclass(frozen=True)
class ComparatorRequest:
    baseline: Request
    reference: Request
    vintage: VintagePolicy = VintagePolicy()

    def __post_init__(self):
        if (not isinstance(self.baseline, Request) or not isinstance(self.reference, Request)
                or not isinstance(self.vintage, VintagePolicy) or self.baseline.dataset != "cpi"
                or self.baseline.unit != "index_point" or self.baseline.frequency != "monthly"
                or self.baseline.period >= self.reference.period):
            raise QueryError("Use ordered monthly CPI index requests and a typed vintage policy.")


@dataclass(frozen=True)
class ComparatorResult:
    request: ComparatorRequest
    operands: tuple[Observation, ...]
    baseline_yoy: Fraction
    reference_yoy: Fraction
    numerator_effect_pp: Fraction
    denominator_effect_pp: Fraction
    total_pp: Fraction
    convention: str = "numerator_first"
    authority: str = "diagnostic_unregistered"


def comparator_effect(request: ComparatorRequest, datasets: FrozenDatasets | None = None) -> ComparatorResult:
    """Calculate the exact mechanical movement, updating the numerator first."""
    if not isinstance(request, ComparatorRequest):
        raise QueryError("Use a typed ComparatorRequest.")
    data = datasets or FrozenDatasets()
    a, b = request.baseline, request.reference
    if data.series(a) != data.series(b):
        raise QueryError("Comparator operands require identical native scope and measure.")
    a_lag, b_lag = (replace(r, period=shift(r.period, -12)) for r in (a, b))
    requests = (a, a_lag, b, b_lag)
    rows = tuple(data.retrieve(r) for r in requests)
    if len({row.edition for row in rows}) != 1:
        raise QueryError("Comparator operands require a single captured edition basis.")
    qualification = qualify(b, b, tuple(dict.fromkeys(r.period for r in requests)),
                            vintage_policy=request.vintage, datasets=data)
    if qualification.status != Status.DIRECT:
        raise QueryError("Comparator publication policy or required observation coverage failed.")
    a_current, a_prior, b_current, b_prior = (row.value for row in rows)
    if min(a_current, a_prior, b_current, b_prior) <= 0:
        raise QueryError("CPI index operands must be positive.")
    start = 100 * (a_current / a_prior - 1)
    intermediate = 100 * (b_current / a_prior - 1)
    end = 100 * (b_current / b_prior - 1)
    return ComparatorResult(request, rows, start, end, intermediate - start, end - intermediate, end - start)


def verify_comparator(request: ComparatorRequest, result: ComparatorResult,
                      datasets: FrozenDatasets | None = None) -> bool:
    """Replay the source-bound operands and verify an independent closed form."""
    if (not isinstance(request, ComparatorRequest) or not isinstance(result, ComparatorResult)
            or result.request != request or len(result.operands) != 4 or result.convention != "numerator_first"
            or result.authority != "diagnostic_unregistered"):
        return False
    a, b = request.baseline, request.reference
    data = datasets or FrozenDatasets()
    try:
        requests = (a, replace(a, period=shift(a.period, -12)), b, replace(b, period=shift(b.period, -12)))
        if (data.series(a) != data.series(b) or len({row.edition for row in result.operands}) != 1
                or not all(data.verify(native, row) for native, row in zip(requests, result.operands))
                or qualify(b, b, tuple(dict.fromkeys(r.period for r in requests)),
                           vintage_policy=request.vintage, datasets=data).status != Status.DIRECT):
            return False
        x, y, u, v = (row.value for row in result.operands)
        return min(x, y, u, v) > 0 and (
            result.baseline_yoy, result.reference_yoy, result.numerator_effect_pp,
            result.denominator_effect_pp, result.total_pp
        ) == (100 * (x-y) / y, 100 * (u-v) / v, 100 * (u-x) / y,
              100 * u * (y-v) / (v*y), 100 * (u*y-x*v) / (v*y))
    except (QueryError, OSError, ValueError, SubprocessError):
        return False


@dataclass(frozen=True)
class ComparisonRequest:
    reference: Request
    baseline: Request
    operation: str


@dataclass(frozen=True)
class AnnualChangeRequest:
    reference: Request
    baseline: Request


@dataclass(frozen=True)
class AnnualChange:
    reference: Observation
    baseline: Observation
    reference_rate: Fraction
    baseline_rate: Fraction
    lag_comparisons: tuple[Comparison, ...]
    value: Fraction
    rate_kind: str
    operation: str = "annual_rate_change"
    unit: str = "percentage_point"


def annual_change(request: AnnualChangeRequest, datasets: FrozenDatasets | None = None) -> AnnualChange:
    data = datasets or FrozenDatasets()
    a, b = request.reference, request.baseline
    series = data.series(a)
    if series != data.series(b) or series.frequency != "monthly" or b.period >= a.period:
        raise QueryError("Annual movement requires ordered monthly requests for the same native series.")
    if series.measure == "yoy":
        change = data.compare(a, b, "difference")
        reference, baseline = change.reference, change.baseline
        return AnnualChange(reference, baseline, reference.value, baseline.value, (), change.value, "published")
    current, prior = (data.compare(native, replace(native, period=shift(native.period, -12)), "percent_change")
                      for native in (a, b))
    return AnnualChange(current.reference, prior.reference, current.value, prior.value,
                        (current, prior), current.value - prior.value, "derived_from_native_levels")


def verify_annual_change(request: AnnualChangeRequest, result: AnnualChange,
                         datasets: FrozenDatasets | None = None) -> bool:
    try:
        return isinstance(result, AnnualChange) and annual_change(request, datasets) == result
    except (QueryError, OSError, ValueError, SubprocessError):
        return False


def observation_ids(result: Comparison | AnnualChange) -> tuple[str, ...]:
    ids = (result.reference.id, result.baseline.id)
    if isinstance(result, AnnualChange):
        ids += tuple(comparison.baseline.id for comparison in result.lag_comparisons)
    return ids


@dataclass(frozen=True)
class ObservedRelationship:
    edge: Edge
    alignment: str
    endpoints: tuple[Node, Node]
    left: Comparison | AnnualChange
    right: Comparison | AnnualChange


def observed_relationship(left: ComparisonRequest | AnnualChangeRequest,
                          right: ComparisonRequest | AnnualChangeRequest,
                          datasets: FrozenDatasets | None = None) -> ObservedRelationship:
    """Bind a descriptive relationship to two verified same-series comparisons."""
    data = datasets or FrozenDatasets()
    periods = (left.baseline.period, left.reference.period)
    if (periods != (right.baseline.period, right.reference.period) or periods[0] >= periods[1]
            or left.reference.frequency != right.reference.frequency):
        raise QueryError("Descriptive comparisons require the same ordered reference window and frequency.")
    a, b = (annual_change(request, data) if isinstance(request, AnnualChangeRequest)
            else data.compare(request.reference, request.baseline, request.operation)
            for request in (left, right))
    if (a.operation != b.operation
            or (a.operation == "difference" and (a.unit, a.reference.series.measure)
                != (b.unit, b.reference.series.measure))):
        raise QueryError("Comparison directions require the same calculation family.")
    alignment = ("both_flat" if not a.value and not b.value else
                 "one_flat" if not a.value or not b.value else
                 "directional_divergence" if (a.value > 0) != (b.value > 0) else "directional_alignment")
    a_series, b_series = a.reference.series, b.reference.series
    a_id, b_id = ("comparison:" + fingerprint((observation_ids(x), x.operation))
                  for x in (a, b))
    if a_id == b_id:
        raise QueryError("Select two distinct verified comparisons.")
    edge = Edge(a_id, Relation.OBSERVED_COMPARISON, b_id,
                "Comparison directions over the same reference window.", "FrozenDatasets.compare",
                EdgeScope(tuple(dict.fromkeys(geography_id(s.geography, s.granularity)
                                              for s in (a_series, b_series))),
                          tuple(dict.fromkeys(s.population for s in (a_series, b_series))),
                          tuple(dict.fromkeys(s.concept for s in (a_series, b_series))), periods),
                ("Native comparisons use complete same-series operands.",),
                ("Directional evidence is descriptive and does not establish causal support or contradiction.",
                 "Retain all geography, population, market stage and measure differences."),
                (*observation_ids(a), *observation_ids(b)))
    endpoints = tuple(Node(key, Kind.COMPARISON, f"{row.reference.series.label} movement", (
        ("reference_observation", row.reference.id), ("baseline_observation", row.baseline.id),
        ("operation", row.operation),
    )) for key, row in ((a_id, a), (b_id, b)))
    return ObservedRelationship(edge, alignment, endpoints, a, b)


def verify_observed_relationship(left: ComparisonRequest | AnnualChangeRequest,
                                 right: ComparisonRequest | AnnualChangeRequest,
                                 result: ObservedRelationship, datasets: FrozenDatasets | None = None) -> bool:
    try:
        return isinstance(result, ObservedRelationship) and observed_relationship(left, right, datasets) == result
    except (QueryError, OSError, ValueError, SubprocessError):
        return False
