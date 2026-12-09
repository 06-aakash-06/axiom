"""Deterministic grain and evidence checks for native economic observations."""
from dataclasses import dataclass
from enum import StrEnum

from src.axiom.datasets import U
from src.axiom.dataset_qualification import VintagePolicy, assess_vintage
from src.axiom.economic_catalogue import Intersection
from src.axiom.economic_model import EconomicSeries


class Compatibility(StrEnum):
    SAME_SERIES = 'same_native_series'
    DIRECT = 'directly_compatible'
    DESCRIPTIVE = 'qualified_descriptive_only'
    DISTINCT = 'distinct_native_products'
    CONTEXT = 'contextual_evidence_only'
    INCOMPATIBLE = 'incompatible_levels'
    INSUFFICIENT = 'insufficient_coverage'
    UNKNOWN = 'unknown_compatibility'


@dataclass(frozen=True)
class Assessment:
    status: Compatibility
    differences: tuple[str, ...]
    unknown_metadata: tuple[str, ...]
    overlap: Intersection
    direct_level_comparison: bool


DIMENSIONS = ('area', 'population', 'frequency', 'calendar', 'measure', 'unit', 'base_year',
              'native_edition', 'aggregation', 'measurement_method', 'sample_definition',
              'transaction_stage', 'market_class', 'aggregation_weights', 'derived')


def assess(left: EconomicSeries, right: EconomicSeries, overlap: Intersection, *,
           approved_identity=False, min_periods=1):
    """An approved identity is an explicit semantic-layer input. Equality of labels is insufficient."""
    if type(approved_identity) is not bool or type(min_periods) is not int or min_periods < 1:
        raise ValueError('Supply a boolean identity decision and positive minimum period count.')
    differences = tuple(k for k in DIMENSIONS if getattr(left, k) != getattr(right, k))
    unknown = tuple(k for k in (*DIMENSIONS, 'denominator_basis', 'transaction_quantities',
                                              'arrivals', 'dispatches', 'daily_quotations')
                    if U in (getattr(left, k), getattr(right, k)))
    if len(overlap.periods) < min_periods and not {'frequency', 'calendar'}.intersection(differences):
        status = Compatibility.INSUFFICIENT
    elif left.id == right.id:
        status = Compatibility.SAME_SERIES
    elif {'frequency', 'calendar', 'base_year', 'native_edition'}.intersection(differences):
        status = Compatibility.INCOMPATIBLE
    elif left.measure != right.measure or left.area != right.area:
        status = Compatibility.CONTEXT
    elif left.unit != right.unit and U not in (left.unit, right.unit):
        status = Compatibility.INCOMPATIBLE
    elif left.dataset == right.dataset and left.code != right.code:
        status = Compatibility.DISTINCT
    elif left.dataset != right.dataset and not approved_identity:
        status = Compatibility.UNKNOWN
    elif differences or unknown:
        status = Compatibility.DESCRIPTIVE
    else:
        status = Compatibility.DIRECT
    direct = status in {Compatibility.SAME_SERIES, Compatibility.DIRECT} and left.unit != U
    return Assessment(status, differences, unknown, overlap, direct)


def publication_qualification(observations, *, policy=VintagePolicy()):
    """Reuse the investigation layer's released-edition and finality policy."""
    return assess_vintage(observations, policy)
