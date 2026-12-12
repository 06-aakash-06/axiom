"""Bounded, replayable descriptive analyses over exact native series."""
from dataclasses import asdict, dataclass
from fractions import Fraction
from itertools import combinations
import math
import re

from src.axiom.data import QueryError
from src.axiom.dataset_qualification import VintagePolicy, VintageStatus
from src.axiom.economic_catalogue import EconomicCatalogue
from src.axiom.economic_model import calendar_periods
from src.axiom.economic_qualification import publication_qualification
from src.axiom.semantic_contracts import NativeBinding, digest
from src.axiom.semantic_graph import InvestigationCandidate
from src.axiom.semantic_projection import list_bindings, resolve_binding
from src.axiom.semantic_store import (
    STORE, append_event, list_claims, save_investigation_candidate,
    save_investigation_plan,
)
from src.axiom.semantic_frontier import _projection_captures


@dataclass(frozen=True)
class AnalysisProfile:
    id: str
    version: int
    minimum_usable_changes: int
    lags: tuple[int, ...]
    minimum_half_window_changes: int
    allow_index_price_growth: bool = False
    scope: str = "same_native"
    sensitivity: str = "half_windows"


MONTHLY_CHANGE_PROFILE = AnalysisProfile(
    "monthly_percent_change_lags_v1", 1, 24, (-1, 0, 1), 12, False,
)
SHORT_INDEX_PROFILE = AnalysisProfile(
    "monthly_index_change_short_v1", 1, 18, (0,), 0, False,
    "cpi_index", "leave_one_influential_month_out",
)
WPI_INDEX_SHORT_PROFILE = AnalysisProfile(
    "monthly_wpi_index_change_short_v1", 1, 18, (0,), 0, False,
    "wpi_index", "leave_one_influential_month_out",
)
CPI_DES_CROSS_SOURCE_PROFILE = AnalysisProfile(
    "cpi_des_price_change_short_v1", 1, 18, (0,), 0, True,
    "cpi_des", "leave_one_influential_month_out",
)
CPI_WPI_CROSS_SOURCE_PROFILE = AnalysisProfile(
    "cpi_wpi_index_change_short_v1", 1, 18, (0,), 0, True,
    "cpi_wpi", "leave_one_influential_month_out",
)
PROFILES = {profile.id: profile for profile in (
    MONTHLY_CHANGE_PROFILE, SHORT_INDEX_PROFILE, WPI_INDEX_SHORT_PROFILE,
    CPI_DES_CROSS_SOURCE_PROFILE, CPI_WPI_CROSS_SOURCE_PROFILE,
)}


def register_profile(profile):
    if (not isinstance(profile, AnalysisProfile) or not profile.id
            or type(profile.version) is not int or profile.version < 1
            or type(profile.minimum_usable_changes) is not int or profile.minimum_usable_changes < 1
            or type(profile.minimum_half_window_changes) is not int
            or (profile.sensitivity == "half_windows" and profile.minimum_half_window_changes < 1)
            or (profile.sensitivity != "half_windows" and profile.minimum_half_window_changes != 0)
            or profile.scope not in {"same_native", "cpi_index", "wpi_index", "cpi_des", "cpi_wpi"}
            or profile.sensitivity not in {"half_windows", "leave_one_influential_month_out"}
            or tuple(sorted(set(profile.lags))) != profile.lags
            or any(type(lag) is not int or abs(lag) > 12 for lag in profile.lags)):
        raise ValueError("Invalid analysis profile.")
    if profile.id in PROFILES and PROFILES[profile.id] != profile:
        raise ValueError("An analysis profile ID cannot be replaced.")
    PROFILES[profile.id] = profile


def _is_contiguous(periods):
    if not periods:
        return False
    expected = calendar_periods(periods[0], periods[-1], "monthly", "calendar")
    return tuple(periods) == expected


def _product_key(label):
    value = re.sub(r"\s*\([^()]*\)\s*$", "", label.casefold()).strip()
    return " ".join(re.findall(r"[a-z0-9]+", value))


def _cpi_item(series):
    return (series.dataset == "cpi" and series.measure == "index"
            and series.base_year == "2024" and series.population == "Combined"
            and series.native_edition == "Current" and series.category_level == "item"
            and not series.derived and len(series.code.split(".")) >= 5)


def _profile_scope_blockers(left, right, profile):
    if profile.scope == "same_native":
        return ()
    if profile.scope == "cpi_index":
        if not (_cpi_item(left) and _cpi_item(right)):
            return ("cpi_current_combined_base_2024_item_indices_required",)
        if left.base_year != right.base_year or left.population != right.population:
            return ("cpi_index_scope_mismatch",)
        return ()
    if profile.scope == "wpi_index":
        if not (_wpi_item(left, require_scope=False) and _wpi_item(right, require_scope=False)):
            return ("all_india_wpi_base_2022_23_item_indices_required",)
        if left.area.key != ("national", "India") or right.area.key != ("national", "India"):
            return ("exact_all_india_scope_required",)
        return ()

    pair = (left, right)
    cpi = next((series for series in pair if series.dataset == "cpi"), None)
    other = next((series for series in pair if series.dataset != "cpi"), None)
    if cpi is None or other is None or not _cpi_item(cpi):
        return ("cpi_current_combined_base_2024_item_index_required",)
    if _product_key(cpi.label) != _product_key(other.label):
        return ("literal_item_name_mapping_required",)
    if profile.scope == "cpi_des":
        if other.dataset != "kerala_des" or other.measure != "price":
            return ("kerala_des_monthly_price_required",)
        if cpi.area.key != ("state_or_ut", "India", "Kerala"):
            return ("kerala_cpi_scope_required",)
        if other.area.key != cpi.area.key:
            return ("exact_kerala_state_scope_required",)
        if str(other.unit) == "unknown" or str(other.native_unit) == "unknown":
            return ("known_native_price_unit_required",)
        return ()
    if not _wpi_item(other, require_scope=False):
        return ("all_india_wpi_base_2022_23_item_index_required",)
    if cpi.area.key != ("national", "India") or other.area.key != cpi.area.key:
        return ("exact_all_india_scope_required",)
    return ()


def _wpi_item(series, *, require_scope=True):
    eligible = (series.dataset == "wpi" and series.measure == "index"
                and series.base_year == "2022-23"
                and series.category_level == "item" and not series.derived)
    return eligible and (not require_scope or series.area.key == ("national", "India"))


def _profile_blockers(left, right, overlap, *, min_levels=25, allow_index_price=False,
                     allow_index_base_difference=False):
    blockers = []
    if left.id == right.id:
        blockers.append("same_native_series")
    if left.area != right.area:
        blockers.append("geography_must_match_exactly")
    if left.frequency != "monthly" or right.frequency != "monthly":
        blockers.append("monthly_frequency_required")
    if left.calendar != "calendar" or right.calendar != "calendar":
        blockers.append("calendar_month_required")
    if (left.measure, right.measure) in {("price", "index"), ("index", "price")} and not allow_index_price:
        blockers.append("index_price_profile_required")
    if left.measure not in {"price", "index"} or right.measure not in {"price", "index"}:
        blockers.append("unsupported_measure_for_monthly_change_profile")
    if "price" in {left.measure, right.measure} and (
            left.native_unit == "unknown" or right.native_unit == "unknown"
            or left.unit == "unknown" or right.unit == "unknown"):
        blockers.append("unknown_price_unit")
    if (left.measure == right.measure == "index" and left.base_year != right.base_year
            and not allow_index_base_difference):
        blockers.append("index_base_mismatch")
    if len(overlap.periods) < min_levels:
        blockers.append(f"fewer_than_{min_levels}_common_monthly_levels")
    elif not _is_contiguous(overlap.periods):
        blockers.append("internal_monthly_gaps")
    return tuple(dict.fromkeys(blockers))


def qualify_pair(left_binding, right_binding, *, profile=MONTHLY_CHANGE_PROFILE, catalogue=None):
    catalogue = catalogue or EconomicCatalogue()
    if profile.id not in PROFILES or PROFILES[profile.id] != profile:
        raise QueryError("The analysis profile is not registered.")
    left = resolve_binding(left_binding, catalogue)
    right = resolve_binding(right_binding, catalogue)
    overlap = catalogue.intersection(
        left, right, left_capture=left_binding.capture_id, right_capture=right_binding.capture_id,
    )
    blockers = list(_profile_blockers(
        left, right, overlap, min_levels=profile.minimum_usable_changes + 1,
        allow_index_price=profile.allow_index_price_growth,
        allow_index_base_difference=profile.scope == "cpi_wpi",
    ))
    blockers.extend(_profile_scope_blockers(left, right, profile))
    blockers = tuple(dict.fromkeys(blockers))
    qualification = {
        "profile_id": profile.id,
        "profile_version": profile.version,
        "eligible": not blockers,
        "blockers": blockers,
        "left_series_id": left.id,
        "right_series_id": right.id,
        "exact_geography": left.area == right.area,
        "left_geography": left.area.key,
        "right_geography": right.area.key,
        "frequency_calendar_compatible": (left.frequency, left.calendar) == (
            right.frequency, right.calendar),
        "measurements": (left.measure, right.measure),
        "units": (left.unit, right.unit),
        "common_period_count": len(overlap.periods),
        "common_start": overlap.periods[0] if overlap.periods else None,
        "common_end": overlap.periods[-1] if overlap.periods else None,
        "raw_level_comparison": "not_authorized_by_monthly_change_profile",
        "product_name_mapping": "literal_normalized_item_label_only",
        "interpretation_limits": ("Distinct native measures and collection stages remain separate.",
                                  "No semantic equivalence, unit conversion or causal authority."),
        "causal_authority": False,
    }
    return left, right, overlap.periods, qualification


def _binding_from_frontier(term, capture_id, catalogue):
    source_term = {
        "dataset": term["dataset"],
        "code": term.get("code", term.get("native_code")),
    }
    rows, next_offset = list_bindings(source_term, capture_id, catalogue, limit=50)
    return rows, next_offset


def _binding_key(binding):
    return binding.dataset, binding.series_id, binding.capture_id


def _candidate_identity(projection_id, run_id, origin, left, right, profile_id):
    return "investigation:" + digest((
        projection_id, run_id, origin,
        _binding_key(left), _binding_key(right), profile_id,
    ))


def _candidate_from_pair(projection_id, run_id, origin, left_binding, right_binding,
                         qualification, lineage, *, hypothesis_id=None, claim_id=None):
    blockers = tuple(qualification["blockers"])
    status = "eligible" if qualification["eligible"] else "blocked"
    if origin == "coverage_screen":
        authority = {"status": "unassessed", "authority": "coverage_only"}
        claim_id = None
        hypothesis_id = None
    elif origin == "agent_hypothesis":
        authority = {"status": "proposed_hypothesis", "authority": "model_proposed"}
    else:
        raise ValueError("Unknown investigation candidate origin.")
    return InvestigationCandidate(
        _candidate_identity(projection_id, run_id, origin, left_binding, right_binding,
                            qualification["profile_id"]),
        run_id, projection_id, origin, left_binding, right_binding,
        qualification["profile_id"], qualification, lineage, authority,
        hypothesis_id, claim_id, status, blockers,
    )


def create_coverage_candidate(projection_id, run_id, left_binding, right_binding,
                             selection_lineage, *, profile, path=STORE, catalogue=None,
                             qualification=None):
    if profile.id not in PROFILES or PROFILES[profile.id] != profile:
        raise QueryError("The analysis profile is not registered.")
    if qualification is None:
        _, _, periods, qualification = qualify_pair(
            left_binding, right_binding, profile=profile, catalogue=catalogue,
        )
    else:
        periods = tuple(range(qualification["common_period_count"]))
    candidate = _candidate_from_pair(
        projection_id, run_id, "coverage_screen", left_binding, right_binding,
        qualification,
        {**selection_lineage, "common_calendar_levels": len(periods),
         "numeric_values_read_for_selection": False},
    )
    save_investigation_candidate(candidate, path)
    return candidate


def _prequalify(left_binding, right_binding, left_series, right_series, common, profile):
    blockers = []
    if left_series.id == right_series.id:
        blockers.append("same_native_series")
    if left_series.area != right_series.area:
        blockers.append("geography_must_match_exactly")
    if left_series.frequency != "monthly" or right_series.frequency != "monthly":
        blockers.append("monthly_frequency_required")
    if left_series.calendar != "calendar" or right_series.calendar != "calendar":
        blockers.append("calendar_month_required")
    if ({left_series.measure, right_series.measure} == {"price", "index"}
            and not profile.allow_index_price_growth):
        blockers.append("index_price_profile_required")
    if left_series.measure not in {"price", "index"} or right_series.measure not in {"price", "index"}:
        blockers.append("unsupported_measure_for_monthly_change_profile")
    if "price" in {left_series.measure, right_series.measure} and (
            str(left_series.native_unit) == "unknown" or str(right_series.native_unit) == "unknown"
            or str(left_series.unit) == "unknown" or str(right_series.unit) == "unknown"):
        blockers.append("unknown_price_unit")
    if left_series.measure == right_series.measure == "index" and left_series.base_year != right_series.base_year:
        blockers.append("index_base_mismatch")
    if len(common) < profile.minimum_usable_changes + 1:
        blockers.append(f"fewer_than_{profile.minimum_usable_changes + 1}_common_monthly_levels")
    elif not _is_contiguous(common):
        blockers.append("internal_monthly_gaps")
    blockers = tuple(dict.fromkeys(blockers))
    return {
        "profile_id": profile.id,
        "profile_version": profile.version,
        "eligible": not blockers,
        "blockers": blockers,
        "left_series_id": left_series.id,
        "right_series_id": right_series.id,
        "exact_geography": left_series.area == right_series.area,
        "left_geography": left_series.area.key,
        "right_geography": right_series.area.key,
        "frequency_calendar_compatible": (left_series.frequency, left_series.calendar) == (
            right_series.frequency, right_series.calendar),
        "measurements": (left_series.measure, right_series.measure),
        "units": (left_series.unit, right_series.unit),
        "common_period_count": len(common),
        "common_start": common[0] if common else None,
        "common_end": common[-1] if common else None,
        "raw_level_comparison": "not_authorized_by_monthly_change_profile",
        "causal_authority": False,
        "qualification_basis": "native descriptors and observed period keys",
    }


def generate_coverage_candidates(projection_id, run_id, frontier_pages, *, path=STORE,
                                 catalogue=None, profile=MONTHLY_CHANGE_PROFILE,
                                 max_pair_attempts=24):
    """Enumerate a deterministic, capped set of native series pairs.

    Pair rank uses only frontier rank, descriptor facets and common calendar keys.
    It never reads numeric observations or semantic claim contents.
    """
    if type(max_pair_attempts) is not int or not 1 <= max_pair_attempts <= 24:
        raise ValueError("Coverage exploration permits 1 to 24 native-pair attempts.")
    terms = []
    offsets = []
    for page in frontier_pages:
        offsets.append(page["offset"])
        terms.extend(page["terms"])
    if len({term["term_handle"] for term in terms}) != len(terms):
        raise ValueError("Frontier pages must contain distinct source terms.")
    captures = _projection_captures(projection_id, path)
    catalogue = catalogue or EconomicCatalogue()
    term_bindings = {}
    binding_series = {}
    binding_periods = {}
    truncations = []
    for term in terms:
        capture = captures.get(term["dataset"])
        if not capture:
            term_bindings[term["term_handle"]] = ()
            continue
        bindings, next_offset = _binding_from_frontier(term, capture, catalogue)
        term_bindings[term["term_handle"]] = bindings
        if next_offset is not None:
            truncations.append({
                "term_id": term["term_handle"],
                "returned": len(bindings),
                "next_offset": next_offset,
            })
        for binding in bindings:
            key = _binding_key(binding)
            if key not in binding_series:
                series = resolve_binding(binding, catalogue)
                binding_series[key] = series
                if series.frequency == "monthly" and series.calendar == "calendar":
                    try:
                        binding_periods[key] = catalogue.coverage(
                            series, capture=binding.capture_id,
                        ).observed
                    except (ValueError, KeyError):
                        binding_periods[key] = ()

    term_pairs = []
    for left_term, right_term in combinations(terms, 2):
        left_rows = term_bindings[left_term["term_handle"]]
        right_rows = term_bindings[right_term["term_handle"]]
        compatible = []
        blocked = []
        for left_binding in left_rows:
            left_key = _binding_key(left_binding)
            left_series = binding_series[left_key]
            for right_binding in right_rows:
                right_key = _binding_key(right_binding)
                right_series = binding_series[right_key]
                if left_key == right_key:
                    continue
                overlap_periods = tuple(sorted(
                    set(binding_periods.get(left_key, ())) & set(binding_periods.get(right_key, ()))
                ))
                qualification = _prequalify(
                    left_binding, right_binding, left_series, right_series,
                    overlap_periods, profile,
                )
                if qualification["eligible"]:
                    compatible.append((left_binding, right_binding, len(overlap_periods)))
                elif not blocked:
                    blocked.append((left_binding, right_binding, qualification))
        if compatible:
            compatible.sort(key=lambda row: (-row[2], row[0].selector["area"]["path"],
                                             row[0].series_id, row[1].series_id))
            term_pairs.append({
                "left_term": left_term,
                "right_term": right_term,
                "compatible": compatible,
                "blocked": blocked,
                "group_key": tuple(sorted((left_term["term_handle"], right_term["term_handle"]))),
            })
        elif blocked:
            term_pairs.append({
                "left_term": left_term,
                "right_term": right_term,
                "compatible": [],
                "blocked": blocked,
                "group_key": tuple(sorted((left_term["term_handle"], right_term["term_handle"]))),
            })

    term_pairs.sort(key=lambda item: (
        0 if item["compatible"] else 1,
        -len(item["compatible"]),
        -max((row[2] for row in item["compatible"]), default=0),
        -item["left_term"].get("retrieval_rank", 0),
        -item["right_term"].get("retrieval_rank", 0),
        item["group_key"],
    ))
    attempts = []
    attempted_groups = set()
    eligible_limit = max_pair_attempts - min(4, max_pair_attempts // 4)
    for group in term_pairs:
        for left_binding, right_binding, common_count in group["compatible"]:
            attempts.append((group, left_binding, right_binding, common_count, None))
            attempted_groups.add(group["group_key"])
            if len(attempts) >= eligible_limit:
                break
        if len(attempts) >= eligible_limit:
            break
    if len(attempts) < max_pair_attempts:
        for group in term_pairs:
            if not group["blocked"] or group["group_key"] in attempted_groups:
                continue
            left_binding, right_binding, old_qualification = group["blocked"][0]
            attempts.append((group, left_binding, right_binding, 0, old_qualification))
            attempted_groups.add(group["group_key"])
            if len(attempts) >= max_pair_attempts:
                break

    output = []
    for ordinal, (group, left_binding, right_binding, common_count, blocked_qualification) in enumerate(attempts):
        qualification = blocked_qualification or _prequalify(
            left_binding, right_binding,
            binding_series[_binding_key(left_binding)], binding_series[_binding_key(right_binding)],
            tuple(sorted(set(binding_periods.get(_binding_key(left_binding), ()))
                         & set(binding_periods.get(_binding_key(right_binding), ())))),
            profile,
        )
        left_term, right_term = group["left_term"], group["right_term"]
        lineage = {
            "method": "coverage_screen",
            "frontier_query": frontier_pages[0]["query"] if frontier_pages else "",
            "frontier_offsets": tuple(offsets),
            "frontier_policy": frontier_pages[0]["selection_policy"] if frontier_pages else {},
            "source_term_ids": tuple(sorted((left_term["term_handle"], right_term["term_handle"]))),
            "term_pair_order": ordinal + 1,
            "compatible_bindings_in_term_pair": len(group["compatible"]),
            "common_calendar_levels": common_count,
            "numeric_values_read_for_selection": False,
            "pair_attempt_limit": max_pair_attempts,
            "binding_enumeration_truncations": tuple(truncations),
            "unvisited_term_pairs": max(0, len(term_pairs) - len(attempted_groups)),
        }
        candidate = _candidate_from_pair(
            projection_id, run_id, "coverage_screen", left_binding, right_binding,
            qualification, lineage,
        )
        output.append(candidate)
        save_investigation_candidate(candidate, path)
    append_event(run_id, "coverage_screen", {
        "frontier_query": frontier_pages[0]["query"] if frontier_pages else "",
        "frontier_offsets": offsets,
        "candidate_ids": [candidate.id for candidate in output],
        "attempted_pairs": len(output),
        "max_pair_attempts": max_pair_attempts,
        "unvisited_term_pairs": max(0, len(term_pairs) - len(attempted_groups)),
        "numeric_values_read": False,
    }, path)
    return tuple(output)


def create_hypothesis_candidate(projection_id, run_id, left_binding, right_binding, hypothesis,
                               lineage, *, claim_id=None, path=STORE, catalogue=None,
                               profile=MONTHLY_CHANGE_PROFILE):
    """Create an exact-binding investigation linked to an explicit model hypothesis."""
    if not isinstance(hypothesis, dict) or hypothesis.get("status") not in {"proposed", "blocked"}:
        raise ValueError("A model-authored proposed or blocked mechanism hypothesis is required.")
    if claim_id:
        claims = {row["id"]: row for row in list_claims(run_id=run_id, path=path)}
        claim = claims.get(claim_id)
        if not claim or claim["current_status"] in {"rejected", "stale", "withdrawn"}:
            raise QueryError("A rejected or stale claim cannot confer candidate authority.")
    _, _, _, qualification = qualify_pair(
        left_binding, right_binding, profile=profile, catalogue=catalogue,
    )
    lineage = {
        **lineage,
        "method": "agent_hypothesis",
        "hypothesis_id": hypothesis["id"],
        "numeric_values_read_for_selection": False,
    }
    candidate = _candidate_from_pair(
        projection_id, run_id, "agent_hypothesis", left_binding, right_binding,
        qualification, lineage, hypothesis_id=hypothesis["id"], claim_id=claim_id,
    )
    save_investigation_candidate(candidate, path)
    return candidate


def _fraction(value):
    if isinstance(value, Fraction):
        return value
    return Fraction(str(value))


def _pearson(left, right):
    if len(left) != len(right) or len(left) < 2:
        return None, "insufficient_pairs"
    x, y = tuple(float(value) for value in left), tuple(float(value) for value in right)
    mean_x, mean_y = math.fsum(x) / len(x), math.fsum(y) / len(y)
    xx = math.fsum((value - mean_x) ** 2 for value in x)
    yy = math.fsum((value - mean_y) ** 2 for value in y)
    if xx == 0 or yy == 0:
        return None, "constant_series"
    covariance = math.fsum((a - mean_x) * (b - mean_y) for a, b in zip(x, y))
    return covariance / math.sqrt(xx * yy), "computed"


def _influential_month_sensitivity(pairs, *, minimum_remaining):
    rows = tuple(pairs)
    if len(rows) < minimum_remaining + 1:
        return {"method": "leave_one_influential_month_out", "status": "insufficient_pairs",
                "observations_before": len(rows), "minimum_after_removal": minimum_remaining}
    left = tuple(float(_fraction(row[2])) for row in rows)
    right = tuple(float(_fraction(row[3])) for row in rows)
    mean_left = math.fsum(left) / len(left)
    mean_right = math.fsum(right) / len(right)
    sd_left = math.sqrt(math.fsum((value - mean_left) ** 2 for value in left) / len(left))
    sd_right = math.sqrt(math.fsum((value - mean_right) ** 2 for value in right) / len(right))
    if sd_left == 0 or sd_right == 0:
        return {"method": "leave_one_influential_month_out", "status": "constant_series",
                "observations_before": len(rows), "minimum_after_removal": minimum_remaining}
    influential = max(
        range(len(rows)),
        key=lambda index: (abs((left[index] - mean_left) / sd_left
                               * ((right[index] - mean_right) / sd_right)),
                           -index),
    )
    retained = tuple(row for index, row in enumerate(rows) if index != influential)
    correlation, status = _pearson(
        tuple(_fraction(row[2]) for row in retained),
        tuple(_fraction(row[3]) for row in retained),
    )
    if len(retained) < minimum_remaining:
        status = "insufficient_pairs"
        correlation = None
    return {
        "method": "leave_one_influential_month_out",
        "status": status,
        "selection_rule": "largest_absolute_product_of_standardized_changes; earliest tie",
        "excluded_month": rows[influential][0],
        "excluded_right_month": rows[influential][1],
        "observations_before": len(rows),
        "observations_after": len(retained),
        "minimum_after_removal": minimum_remaining,
        "pearson": correlation,
    }


def _shift_period(period, months):
    from src.axiom.economic_model import calendar_periods
    start = calendar_periods(period, period, "monthly", "calendar")[0]
    year, month = map(int, start.split("-"))
    ordinal = year * 12 + month - 1 + months
    return f"{ordinal // 12:04}-{ordinal % 12 + 1:02}"


def _observation_records(catalogue, binding, series, start, end):
    if series.frequency != "monthly":
        return ()
    return catalogue.history(
        series, start=start, end=end, capture=binding.capture_id, limit=400,
    )


def freeze_analysis_plan(candidate, *, start=None, end=None, vintage_policy=None,
                         catalogue=None):
    """Resolve exact captures and freeze the analysis window before reading values."""
    if candidate.status != "eligible":
        return {
            "id": "analysis-plan:" + digest((candidate.id, "blocked")),
            "candidate_id": candidate.id,
            "status": "blocked",
            "blockers": candidate.blockers,
            "profile_id": candidate.profile_id,
        }
    profile = PROFILES[candidate.profile_id]
    catalogue = catalogue or EconomicCatalogue()
    left = resolve_binding(candidate.left, catalogue)
    right = resolve_binding(candidate.right, catalogue)
    overlap = catalogue.intersection(
        left, right, left_capture=candidate.left.capture_id, right_capture=candidate.right.capture_id,
    )
    if not overlap.periods:
        return {
            "id": "analysis-plan:" + digest((candidate.id, "no_overlap")),
            "candidate_id": candidate.id,
            "status": "blocked",
            "blockers": ("no_common_observed_periods",),
            "profile_id": profile.id,
        }
    requested_start = start or overlap.periods[0]
    requested_end = end or overlap.periods[-1]
    if requested_start > requested_end:
        raise ValueError("Analysis window is reversed.")
    periods = tuple(period for period in overlap.periods
                    if requested_start <= period <= requested_end)
    if len(periods) < profile.minimum_usable_changes + 1:
        blockers = (f"fewer_than_{profile.minimum_usable_changes + 1}_common_levels_in_window",)
        return {
            "id": "analysis-plan:" + digest((candidate.id, requested_start, requested_end, blockers)),
            "candidate_id": candidate.id,
            "status": "blocked",
            "blockers": blockers,
            "profile_id": profile.id,
            "start": requested_start,
            "end": requested_end,
        }
    policy = vintage_policy or VintagePolicy()
    payload = {
        "candidate_id": candidate.id,
        "run_id": candidate.run_id,
        "projection_id": candidate.projection_id,
        "profile_id": profile.id,
        "profile_version": profile.version,
        "left_binding": asdict(candidate.left),
        "right_binding": asdict(candidate.right),
        "left_descriptor_digest": candidate.left.descriptor_digest,
        "right_descriptor_digest": candidate.right.descriptor_digest,
        "start": requested_start,
        "end": requested_end,
        "expected_calendar_periods": calendar_periods(
            requested_start, requested_end, "monthly", "calendar",
        ),
        "minimum_usable_changes": profile.minimum_usable_changes,
        "lags": profile.lags,
        "minimum_half_window_changes": profile.minimum_half_window_changes,
        "sensitivity": profile.sensitivity,
        "profile_scope": profile.scope,
        "complete_positive_levels_required": profile.sensitivity != "half_windows",
        "lag_convention": (
            "lag k pairs left change at month t with right change at month t+k. "
            "Positive k means the left series leads the right series."
        ),
        "vintage_policy": asdict(policy),
        "selection_lineage": candidate.selection_lineage,
        "semantic_authority": candidate.semantic_authority,
        "causal_authority": False,
    }
    plan_id = "analysis-plan:" + digest(payload)
    return {"id": plan_id, "status": "frozen", **payload}


def execute_analysis_plan(plan, *, catalogue=None, path=STORE, verify_sources=True):
    """Compute all three bounded lag tests and retain a replayable operand receipt."""
    if plan.get("status") != "frozen":
        return {"plan_id": plan.get("id"), "status": "blocked",
                "blockers": tuple(plan.get("blockers", ("plan_not_frozen",)))}
    catalogue = catalogue or EconomicCatalogue()
    left_binding = NativeBinding(**plan["left_binding"])
    right_binding = NativeBinding(**plan["right_binding"])
    left_series = resolve_binding(left_binding, catalogue)
    right_series = resolve_binding(right_binding, catalogue)
    left_rows = _observation_records(
        catalogue, left_binding, left_series, plan["start"], plan["end"],
    )
    right_rows = _observation_records(
        catalogue, right_binding, right_series, plan["start"], plan["end"],
    )
    left_map = {row.period: row for row in left_rows if row.value is not None}
    right_map = {row.period: row for row in right_rows if row.value is not None}
    expected = tuple(plan["expected_calendar_periods"])
    left_missing = tuple(period for period in expected if period not in left_map)
    right_missing = tuple(period for period in expected if period not in right_map)
    aligned_periods = tuple(period for period in expected if period in left_map and period in right_map)
    nonpositive = tuple(
        period for period in aligned_periods
        if _fraction(left_map[period].value) <= 0 or _fraction(right_map[period].value) <= 0
    )
    positive_periods = tuple(period for period in aligned_periods if period not in set(nonpositive))
    strict_profile = plan.get("complete_positive_levels_required", False)
    actual_level_blockers = tuple(
        reason for reason, failed in (
            ("left_level_missing_from_frozen_window", bool(left_missing)),
            ("right_level_missing_from_frozen_window", bool(right_missing)),
            ("nonpositive_level_in_frozen_window", bool(nonpositive)),
        ) if strict_profile and failed
    )
    changes = {}
    for series_map in (left_map, right_map):
        changes[id(series_map)] = {}
        for previous, current in zip(positive_periods, positive_periods[1:]):
            if _shift_period(previous, 1) != current:
                continue
            changes[id(series_map)][current] = (
                _fraction(series_map[current].value) / _fraction(series_map[previous].value)
            ) - 1
    left_changes = changes[id(left_map)]
    right_changes = changes[id(right_map)]

    policy = VintagePolicy(**plan["vintage_policy"])
    left_vintage, left_vintage_finding = publication_qualification(
        tuple(left_map[period] for period in aligned_periods), policy=policy,
    )
    right_vintage, right_vintage_finding = publication_qualification(
        tuple(right_map[period] for period in aligned_periods), policy=policy,
    )
    allowed_vintages = {VintageStatus.COMPATIBLE, VintageStatus.ALLOWED_UNKNOWN}
    vintage_qualified = left_vintage in allowed_vintages and right_vintage in allowed_vintages
    if not vintage_qualified or actual_level_blockers:
        left_changes, right_changes = {}, {}
    source_checks = []
    verified_digests = set()
    if verify_sources:
        for row in (*left_rows, *right_rows):
            key = (row.source.path, row.source.digest)
            if key in verified_digests:
                continue
            verified_digests.add(key)
            try:
                valid = catalogue.validate_artifact(row)
                source_checks.append({"path": key[0], "sha256": key[1], "verified": bool(valid)})
            except Exception as error:
                source_checks.append({
                    "path": key[0], "sha256": key[1], "verified": False,
                    "error": f"{type(error).__name__}: {str(error)[:180]}",
                })
    else:
        source_checks.append({"verified": False, "reason": "source_verification_not_requested"})
    source_verified = bool(source_checks) and all(item.get("verified") for item in source_checks)

    def observation_receipt(rows, row_map):
        by_period = {row.period: row for row in rows}
        return tuple({
            "period": period,
            "observation_id": row.id if row else None,
            "value": str(row.value) if row and row.value is not None else None,
            "capture_id": row.capture_id if row else None,
            "source_url": row.source.url if row else None,
            "source_path": row.source.path if row else None,
            "source_sha256": row.source.digest if row else None,
            "locators": row.locators if row else (),
            "publication_status": str(row.publication_status) if row else None,
            "edition": str(row.edition) if row else None,
            "vintage": str(row.vintage) if row else None,
        } for period in expected for row in (by_period.get(period),))

    lag_results = []
    for lag in plan["lags"]:
        pairs = []
        for left_period, left_change in sorted(left_changes.items()):
            right_period = _shift_period(left_period, lag)
            if right_period in right_changes:
                pairs.append((left_period, right_period, left_change, right_changes[right_period]))
        paired_changes = tuple(
            (left_period, right_period, str(left_value), str(right_value))
            for left_period, right_period, left_value, right_value in pairs
        )
        usable = len(pairs)
        if not vintage_qualified:
            correlation, status = None, "publication_vintage_not_qualified"
        elif actual_level_blockers:
            correlation, status = None, "strict_window_qualification_failed"
        elif usable < plan["minimum_usable_changes"]:
            correlation, status = None, "insufficient_usable_paired_changes"
        else:
            correlation, status = _pearson(
                tuple(item[2] for item in pairs), tuple(item[3] for item in pairs),
            )
        lag_results.append({
            "lag_months": lag,
            "status": status,
            "usable_paired_changes": usable,
            "pearson": correlation,
            "paired_changes": paired_changes,
            "limitations": (
                "Exploratory selected lag association; it does not establish semantic equivalence or causation.",
            ),
        })

    contemporaneous = next((item for item in lag_results if item["lag_months"] == 0), None)
    half_windows = []
    if (plan.get("sensitivity", "half_windows") == "half_windows" and contemporaneous
            and contemporaneous["usable_paired_changes"] >= 2 * plan["minimum_half_window_changes"]):
        rows = contemporaneous["paired_changes"]
        midpoint = len(rows) // 2
        for name, subset in (("first_half", rows[:midpoint]), ("second_half", rows[midpoint:])):
            if len(subset) >= plan["minimum_half_window_changes"]:
                correlation, status = _pearson(
                    tuple(_fraction(item[2]) for item in subset),
                    tuple(_fraction(item[3]) for item in subset),
                )
                half_windows.append({
                    "name": name, "usable_paired_changes": len(subset),
                    "pearson": correlation, "status": status,
                })
    sensitivity = {"method": plan.get("sensitivity", "half_windows"), "status": "not_applicable"}
    if plan.get("sensitivity") == "leave_one_influential_month_out":
        sensitivity = _influential_month_sensitivity(
            contemporaneous["paired_changes"] if contemporaneous else (),
            minimum_remaining=plan["minimum_usable_changes"] - 1,
        )
    if not contemporaneous or contemporaneous["status"] != "computed":
        result_status = contemporaneous["status"] if contemporaneous else "profile_has_no_lag_zero"
    else:
        result_status = "computed"
    outcome = {
        "candidate_id": plan["candidate_id"],
        "plan_id": plan["id"],
        "status": result_status,
        "profile_id": plan["profile_id"],
        "source_series": {
            "left": {"dataset": left_series.dataset, "series_id": left_series.id,
                     "capture_id": left_binding.capture_id,
                     "descriptor_digest": left_binding.descriptor_digest},
            "right": {"dataset": right_series.dataset, "series_id": right_series.id,
                      "capture_id": right_binding.capture_id,
                      "descriptor_digest": right_binding.descriptor_digest},
        },
        "window": {"start": plan["start"], "end": plan["end"],
                   "expected_periods": len(expected)},
        "coverage": {
            "left_observed_periods": len(left_map), "right_observed_periods": len(right_map),
            "aligned_periods": len(aligned_periods),
            "left_missing_periods": left_missing, "right_missing_periods": right_missing,
            "excluded_nonpositive_periods": nonpositive,
            "strict_window_blockers": actual_level_blockers,
        },
        "operand_receipt": {
            "left": observation_receipt(left_rows, left_map),
            "right": observation_receipt(right_rows, right_map),
        },
        "publication_vintage": {
            "left": {"status": left_vintage.value, "finding": left_vintage_finding.status.value},
            "right": {"status": right_vintage.value, "finding": right_vintage_finding.status.value},
            "policy": asdict(policy),
            "eligible_for_analysis": vintage_qualified,
        },
        "lag_convention": plan["lag_convention"],
        "lag_results": tuple(lag_results),
        "half_windows": tuple(half_windows),
        "sensitivity": sensitivity,
        "source_verification": {
            "status": "source_verified" if source_verified else "source_unverified",
            "checks": tuple(source_checks),
            "unique_artifacts": len(verified_digests),
        },
        "interpretation_limits": (
            "Deterministic association screen only.",
            "Selection was adaptive and is part of the result lineage.",
            "No causal effect or established economic mechanism is inferred.",
            "Semantic authority remains " + str(plan["semantic_authority"].get("status", "unassessed")) + ".",
        ),
    }
    append_event(plan["run_id"], "analysis_outcome", {
        "candidate_id": plan["candidate_id"], "plan_id": plan["id"],
        "status": result_status, "source_verification": outcome["source_verification"]["status"],
        "lag_statuses": [(item["lag_months"], item["status"]) for item in lag_results],
    }, path)
    return outcome


def run_investigation(candidate, *, catalogue=None, replay_catalogue=None, path=STORE,
                      verify_sources=True, start=None, end=None):
    plan = freeze_analysis_plan(candidate, start=start, end=end, catalogue=catalogue)
    if plan.get("status") != "frozen":
        result = execute_analysis_plan(plan, catalogue=catalogue, path=path, verify_sources=verify_sources)
        save_investigation_plan(plan["id"], candidate.id, plan, result, {
            "status": "not_run", "reason": "analysis plan blocked",
        }, path)
        return plan, result, {"status": "not_run"}
    result = execute_analysis_plan(
        plan, catalogue=catalogue, path=path, verify_sources=verify_sources,
    )
    from src.axiom.discovery_verification import replay_analysis
    replay = replay_analysis(plan, result, catalogue=replay_catalogue or catalogue)
    save_investigation_plan(plan["id"], candidate.id, plan, result, replay, path)
    append_event(candidate.run_id, "investigation_replay", {
        "candidate_id": candidate.id,
        "plan_id": plan["id"],
        "status": replay["status"],
        "replay_verified": replay.get("replay_verified", False),
        "source_verified": replay.get("source_verified", False),
        "fully_verified": replay.get("fully_verified", False),
    }, path)
    return plan, result, replay
