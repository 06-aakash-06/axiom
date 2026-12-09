"""Independent semantic, statistical and causal qualification for graph candidates."""
from dataclasses import dataclass
import re

from src.axiom.economic_catalogue import EconomicCatalogue
from src.axiom.dataset_qualification import VintagePolicy
from src.axiom.economic_qualification import assess, publication_qualification
from src.axiom.semantic_projection import resolve_binding


@dataclass(frozen=True)
class AnalysisProfile:
    id: str
    version: int
    minimum_paired_changes: int
    allow_cross_geography: bool
    allow_index_price_growth: bool


PROFILES = {
    "same_geography_monthly_changes_v1": AnalysisProfile(
        "same_geography_monthly_changes_v1", 1, 24, False, False),
    "cross_geography_monthly_changes_v1": AnalysisProfile(
        "cross_geography_monthly_changes_v1", 1, 24, True, False),
    "index_price_monthly_changes_v1": AnalysisProfile(
        "index_price_monthly_changes_v1", 1, 24, False, True),
}


def register_profile(profile):
    if (not isinstance(profile, AnalysisProfile) or not profile.id
            or type(profile.version) is not int or profile.version < 1
            or type(profile.minimum_paired_changes) is not int or profile.minimum_paired_changes < 1):
        raise ValueError("Invalid analysis profile.")
    if profile.id in PROFILES and PROFILES[profile.id] != profile:
        raise ValueError("An analysis profile ID cannot be replaced in place.")
    PROFILES[profile.id] = profile


def _ordinal(period):
    match = re.fullmatch(r"(\d{4})-(\d{2})", period)
    if not match:
        raise ValueError("Expected calendar month period.")
    year, month = map(int, match.groups())
    return year * 12 + month - 1


def _profile_result(left_binding, right_binding, left_series, right_series, periods, profile, catalogue):
    differences = []
    if left_series.frequency != "monthly" or right_series.frequency != "monthly":
        differences.append("monthly_frequency_required")
    if left_series.calendar != "calendar" or right_series.calendar != "calendar":
        differences.append("calendar_month_required")
    exact_geography = left_series.area == right_series.area
    if not exact_geography and not profile.allow_cross_geography:
        differences.append("geography_must_match_exactly")
    index_price = {left_series.measure, right_series.measure} == {"index", "price"}
    if index_price and not profile.allow_index_price_growth:
        differences.append("index_price_growth_profile_required")
    if left_series.measure == right_series.measure == "index" and (
            left_series.base_year != right_series.base_year):
        differences.append("index_base_mismatch")
    if "price" in {left_series.measure, right_series.measure} and (
            left_series.native_unit == "unknown" or right_series.native_unit == "unknown"):
        differences.append("unknown_price_unit")
    contiguous = all(re.fullmatch(r"\d{4}-\d{2}", period) for period in periods)
    contiguous_pairs = sum(
        1 for previous, current in zip(periods, periods[1:])
        if _ordinal(current) - _ordinal(previous) == 1
    ) if contiguous else 0
    gaps = tuple(
        (previous, current) for previous, current in zip(periods, periods[1:])
        if _ordinal(current) - _ordinal(previous) > 1
    ) if contiguous else ()
    if gaps:
        differences.append("internal_monthly_gaps")
    if contiguous_pairs < profile.minimum_paired_changes:
        differences.append("insufficient_contiguous_monthly_changes")
    can_read = (left_series.frequency == right_series.frequency == "monthly" and len(periods) <= 400)
    left_history = (catalogue.history(left_series, capture=left_binding.capture_id, limit=400)
                    if can_read else ())
    right_history = (catalogue.history(right_series, capture=right_binding.capture_id, limit=400)
                     if can_read else ())
    left_values = {item.period: item for item in left_history if item.period in periods}
    right_values = {item.period: item for item in right_history if item.period in periods}
    paired_periods = tuple(period for period in periods
                           if period in left_values and period in right_values)
    left_changes = tuple(zip(paired_periods, paired_periods[1:]))
    valid_changes = tuple((previous, current) for previous, current in left_changes
                          if _ordinal(current) - _ordinal(previous) == 1)
    positive = all(left_values[period].value > 0 and right_values[period].value > 0
                   for pair in valid_changes for period in pair)
    if not positive and valid_changes:
        differences.append("nonpositive_level_prevents_percentage_change")
    left_vintage, left_vintage_finding = publication_qualification(
        tuple(left_values[period] for period in paired_periods), policy=VintagePolicy(),
    )
    right_vintage, right_vintage_finding = publication_qualification(
        tuple(right_values[period] for period in paired_periods), policy=VintagePolicy(),
    )
    eligible = not differences
    return {
        "profile_id": profile.id,
        "profile_version": profile.version,
        "eligible": eligible,
        "transformation": "separate percentage change within each native series",
        "matched_periods": tuple(periods),
        "paired_changes": contiguous_pairs,
        "exact_geography": exact_geography,
        "index_price_growth": index_price,
        "gaps": gaps,
        "reasons": tuple(differences),
        "positive_levels": positive,
        "publication_vintage": {
            "left": left_vintage.value, "right": right_vintage.value,
            "left_status": left_vintage_finding.status.value,
            "right_status": right_vintage_finding.status.value,
            "unknown_metadata_allowed_by_profile": True,
        },
    }


def qualify_relationship(left_binding, right_binding, claim, *, catalogue=None, profiles=None):
    """Return six independent axes. A semantic link never implies an analysis permission."""
    catalogue = catalogue or EconomicCatalogue()
    left = resolve_binding(left_binding, catalogue)
    right = resolve_binding(right_binding, catalogue)
    overlap = catalogue.intersection(
        left, right, left_capture=left_binding.capture_id, right_capture=right_binding.capture_id,
    )
    claim_status = claim.get("current_status", claim.get("status", "draft"))
    relation = claim["relation"]
    accepted = claim_status == "published"
    if relation == "semantic_equivalent" and accepted:
        semantic = {"status": "reviewed_equivalence", "authority": "human_published"}
    elif relation == "denotes" and accepted:
        semantic = {"status": "reviewed_denotation", "authority": "human_published"}
    elif relation == "distinct_from" and accepted:
        semantic = {"status": "reviewed_distinctness", "authority": "human_published"}
    elif relation in {"related_to", "variant_of", "is_a"} and accepted:
        semantic = {"status": "reviewed_relatedness", "authority": "human_published"}
    elif relation == "potentially_influences":
        semantic = {"status": "mechanism_hypothesis", "authority": claim_status}
    else:
        semantic = {"status": "draft_semantic_proposal", "authority": claim_status}

    identity = relation in {"semantic_equivalent", "denotes"} and accepted
    level = assess(left, right, overlap, approved_identity=identity)
    periods = overlap.periods
    if left.area != right.area:
        geography_status = "different_native_geographies"
    elif overlap.exact_geography:
        geography_status = "exact_same_geography"
    else:
        geography_status = "geography_intersection_unavailable"
    temporal = {
        "status": "overlap" if periods else "no_common_observed_periods",
        "frequency_calendar_compatible": (left.frequency, left.calendar) == (right.frequency, right.calendar),
        "common_period_count": len(periods),
        "first_period": periods[0] if periods else None,
        "last_period": periods[-1] if periods else None,
        "exact_geography": geography_status,
    }
    selected_profiles = tuple(profiles or ("same_geography_monthly_changes_v1",))
    profile_results = {}
    for profile_id in selected_profiles:
        profile = PROFILES.get(profile_id)
        if profile is None:
            profile_results[profile_id] = {"eligible": False, "reasons": ("unregistered_analysis_profile",)}
        else:
            profile_results[profile_id] = _profile_result(
                left_binding, right_binding, left, right, periods, profile, catalogue,
            )
    obligations = claim.get("obligations", ())
    if isinstance(obligations, str):
        import json
        obligations = json.loads(obligations)
    gaps = tuple(item["name"] for item in obligations
                 if item.get("status") in {"missing", "contradicted"})
    mechanism = {
        "status": ("proposed_hypothesis" if relation == "potentially_influences"
                   else "not_asserted"),
        "evidence_gaps": gaps,
        "causal_authority": False,
    }
    return {
        "semantic_identity": semantic,
        "raw_level_comparability": {
            "status": level.status.value,
            "direct_level_comparison": level.direct_level_comparison,
            "differences": level.differences,
            "unknown_metadata": level.unknown_metadata,
        },
        "temporal_overlap": temporal,
        "descriptive_eligibility": profile_results,
        "mechanism_plausibility": mechanism,
        "causal_evidence": {
            "status": "not_established",
            "authority": "requires separate causal design and review",
        },
    }
