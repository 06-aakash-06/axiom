"""Independent source checks and arithmetic replay for discovery investigations."""
from fractions import Fraction
import json
import math

from src.axiom.data import QueryError
from src.axiom.dataset_qualification import VintagePolicy, VintageStatus
from src.axiom.economic_qualification import publication_qualification
from src.axiom.economic_catalogue import EconomicCatalogue
from src.axiom.economic_model import calendar_periods
from src.axiom.semantic_contracts import NativeBinding
from src.axiom.semantic_projection import resolve_binding


def _value(value):
    return value if isinstance(value, Fraction) else Fraction(str(value))


def _json_equal(left, right):
    """Compare persisted JSON receipts independently of tuple/list representation."""
    return json.dumps(left, ensure_ascii=False, sort_keys=True, separators=(",", ":")) == json.dumps(
        right, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
    )


def _month_number(period):
    year_text, month_text = period.split("-")
    return int(year_text) * 12 + int(month_text)


def _percentage_changes(observations, expected_periods):
    observed = {row.period: row for row in observations if row.value is not None}
    output = {}
    for prior, current in zip(expected_periods, expected_periods[1:]):
        left = observed.get(prior)
        right = observed.get(current)
        if left is None or right is None:
            continue
        prior_value, current_value = _value(left.value), _value(right.value)
        if prior_value <= 0 or current_value <= 0:
            continue
        output[current] = current_value / prior_value - 1
    return output, observed


def _pearson_independent(left, right):
    if len(left) != len(right) or len(left) < 2:
        return None
    n = len(left)
    sum_x, sum_y = sum(left, Fraction()), sum(right, Fraction())
    sum_xx = sum((value * value for value in left), Fraction())
    sum_yy = sum((value * value for value in right), Fraction())
    sum_xy = sum((x * y for x, y in zip(left, right)), Fraction())
    numerator = n * sum_xy - sum_x * sum_y
    variance_x = n * sum_xx - sum_x * sum_x
    variance_y = n * sum_yy - sum_y * sum_y
    if variance_x <= 0 or variance_y <= 0:
        return None
    return float(numerator) / math.sqrt(float(variance_x * variance_y))


def _lag_pairs(left_changes, right_changes, lag):
    output = []
    for left_period, left_value in sorted(left_changes.items()):
        target_number = _month_number(left_period) + lag
        target = f"{(target_number - 1) // 12:04}-{(target_number - 1) % 12 + 1:02}"
        right_value = right_changes.get(target)
        if right_value is not None:
            output.append((left_period, target, left_value, right_value))
    return tuple(output)


def _influential_sensitivity_replay(pairs, minimum_remaining):
    rows = tuple(pairs)
    if len(rows) < minimum_remaining + 1:
        return {"method": "leave_one_influential_month_out", "status": "insufficient_pairs",
                "observations_before": len(rows), "minimum_after_removal": minimum_remaining}
    left = tuple(_value(row[2]) for row in rows)
    right = tuple(_value(row[3]) for row in rows)
    mean_left = sum(left, Fraction()) / len(left)
    mean_right = sum(right, Fraction()) / len(right)
    influential = max(
        range(len(rows)),
        key=lambda index: (abs((left[index] - mean_left) * (right[index] - mean_right)), -index),
    )
    retained = tuple(row for index, row in enumerate(rows) if index != influential)
    pearson = _pearson_independent(
        tuple(_value(row[2]) for row in retained),
        tuple(_value(row[3]) for row in retained),
    )
    return {
        "method": "leave_one_influential_month_out",
        "status": "computed" if pearson is not None else "constant_series",
        "selection_rule": "largest_absolute_product_of_standardized_changes; earliest tie",
        "excluded_month": rows[influential][0],
        "excluded_right_month": rows[influential][1],
        "observations_before": len(rows),
        "observations_after": len(retained),
        "minimum_after_removal": minimum_remaining,
        "pearson": pearson,
    }


def replay_analysis(plan, outcome, *, catalogue=None, tolerance=1e-10):
    """Re-resolve captures, operands and lag results using separate arithmetic."""
    if plan.get("status") != "frozen" or outcome.get("plan_id") != plan.get("id"):
        return {"status": "rejected", "reason": "plan/result identity mismatch"}
    catalogue = catalogue or EconomicCatalogue()
    try:
        from src.axiom.discovery_statistics import PROFILES, qualify_pair
        left_binding = NativeBinding(**plan["left_binding"])
        right_binding = NativeBinding(**plan["right_binding"])
        profile = PROFILES.get(plan.get("profile_id"))
        if profile is None or (
            plan.get("profile_version") != profile.version
            or plan.get("minimum_usable_changes") != profile.minimum_usable_changes
            or tuple(plan.get("lags", ())) != profile.lags
            or plan.get("sensitivity", "half_windows") != profile.sensitivity
            or plan.get("profile_scope", "same_native") != profile.scope
            or bool(plan.get("complete_positive_levels_required", False))
            != (profile.sensitivity != "half_windows")
        ):
            return {"status": "rejected", "reason": "analysis profile contract mismatch"}
        left_series = resolve_binding(left_binding, catalogue)
        right_series = resolve_binding(right_binding, catalogue)
        if profile.scope != "same_native" or hasattr(left_series, "area"):
            _, _, _, qualification = qualify_pair(
                left_binding, right_binding, profile=profile, catalogue=catalogue,
            )
            if not qualification["eligible"]:
                return {"status": "rejected", "reason": "native profile qualification no longer passes",
                        "blockers": qualification["blockers"]}
        if (left_series.id != outcome["source_series"]["left"]["series_id"]
                or right_series.id != outcome["source_series"]["right"]["series_id"]
                or left_binding.descriptor_digest != outcome["source_series"]["left"]["descriptor_digest"]
                or right_binding.descriptor_digest != outcome["source_series"]["right"]["descriptor_digest"]):
            return {"status": "rejected", "reason": "native series or descriptor digest mismatch"}
        expected = tuple(plan["expected_calendar_periods"])
        if expected != calendar_periods(plan["start"], plan["end"], "monthly", "calendar"):
            return {"status": "rejected", "reason": "frozen calendar window mismatch"}
        left_rows = catalogue.history(
            left_series, start=plan["start"], end=plan["end"],
            capture=left_binding.capture_id, limit=400,
        )
        right_rows = catalogue.history(
            right_series, start=plan["start"], end=plan["end"],
            capture=right_binding.capture_id, limit=400,
        )
        left_changes, left_levels = _percentage_changes(left_rows, expected)
        right_changes, right_levels = _percentage_changes(right_rows, expected)
    except Exception as error:
        return {
            "status": "rejected",
            "reason": f"capture replay failed: {type(error).__name__}: {str(error)[:220]}",
        }

    aligned_levels = tuple(period for period in expected
                           if period in left_levels and period in right_levels)
    nonpositive_periods = tuple(
        period for period in aligned_levels
        if _value(left_levels[period].value) <= 0 or _value(right_levels[period].value) <= 0
    )
    strict_profile = plan.get("complete_positive_levels_required", False)
    strict_blockers = tuple(
        reason for reason, failed in (
            ("left_level_missing_from_frozen_window", any(period not in left_levels for period in expected)),
            ("right_level_missing_from_frozen_window", any(period not in right_levels for period in expected)),
            ("nonpositive_level_in_frozen_window", bool(nonpositive_periods)),
        ) if strict_profile and failed
    )
    policy = VintagePolicy(**plan["vintage_policy"])
    left_vintage, left_finding = publication_qualification(
        tuple(left_levels[period] for period in aligned_levels), policy=policy,
    )
    right_vintage, right_finding = publication_qualification(
        tuple(right_levels[period] for period in aligned_levels), policy=policy,
    )
    vintage_qualified = (
        left_vintage in {VintageStatus.COMPATIBLE, VintageStatus.ALLOWED_UNKNOWN}
        and right_vintage in {VintageStatus.COMPATIBLE, VintageStatus.ALLOWED_UNKNOWN}
    )
    if not vintage_qualified or strict_blockers:
        left_changes, right_changes = {}, {}
    mismatches = []
    expected_coverage = outcome["coverage"]
    if len(aligned_levels) != expected_coverage["aligned_periods"]:
        mismatches.append("aligned period count")
    if tuple(period for period in expected if period not in left_levels) != tuple(
            expected_coverage["left_missing_periods"]):
        mismatches.append("left missing-period list")
    if tuple(period for period in expected if period not in right_levels) != tuple(
            expected_coverage["right_missing_periods"]):
        mismatches.append("right missing-period list")

    def expected_receipt(rows, binding):
        by_period = {row.period: row for row in rows}
        return tuple({
            "period": period,
            "observation_id": by_period[period].id if period in by_period else None,
            "value": str(by_period[period].value)
            if period in by_period and by_period[period].value is not None else None,
            "capture_id": by_period[period].capture_id if period in by_period else None,
            "source_url": by_period[period].source.url if period in by_period else None,
            "source_path": by_period[period].source.path if period in by_period else None,
            "source_sha256": by_period[period].source.digest if period in by_period else None,
            "locators": by_period[period].locators if period in by_period else (),
            "publication_status": str(by_period[period].publication_status)
            if period in by_period else None,
            "edition": str(by_period[period].edition) if period in by_period else None,
            "vintage": str(by_period[period].vintage) if period in by_period else None,
        } for period in expected)

    if not _json_equal(outcome.get("operand_receipt", {}).get("left", ()), expected_receipt(
            left_rows, left_binding)):
        mismatches.append("left observation keys, locators or level operands")
    if not _json_equal(outcome.get("operand_receipt", {}).get("right", ()), expected_receipt(
            right_rows, right_binding)):
        mismatches.append("right observation keys, locators or level operands")
    if tuple(outcome["coverage"].get("strict_window_blockers", ())) != strict_blockers:
        mismatches.append("strict complete-positive window disposition")
    recorded_vintage = outcome.get("publication_vintage", {})
    expected_vintage = {
        "left": {"status": left_vintage.value, "finding": left_finding.status.value},
        "right": {"status": right_vintage.value, "finding": right_finding.status.value},
        "policy": policy.__dict__, "eligible_for_analysis": vintage_qualified,
    }
    if recorded_vintage != expected_vintage:
        mismatches.append("publication-vintage qualification")

    lag_checks = []
    for recorded in outcome["lag_results"]:
        pairs = _lag_pairs(left_changes, right_changes, recorded["lag_months"])
        exact_pairs = tuple((a, b, str(x), str(y)) for a, b, x, y in pairs)
        if exact_pairs != tuple(tuple(row) for row in recorded["paired_changes"]):
            mismatches.append(f"exact operands at lag {recorded['lag_months']}")
        if len(pairs) != recorded.get("usable_paired_changes"):
            mismatches.append(f"paired-change count at lag {recorded['lag_months']}")
        correlation = _pearson_independent(
            tuple(row[2] for row in pairs), tuple(row[3] for row in pairs),
        ) if recorded["status"] in {"computed", "constant_series"} else None
        if recorded["status"] == "computed":
            if correlation is None or recorded["pearson"] is None:
                mismatches.append(f"constant or absent correlation at lag {recorded['lag_months']}")
            elif abs(correlation - recorded["pearson"]) > tolerance:
                mismatches.append(f"Pearson tolerance at lag {recorded['lag_months']}")
        elif recorded["status"] == "constant_series" and correlation is not None:
            mismatches.append(f"constant-series status at lag {recorded['lag_months']}")
        lag_checks.append({
            "lag_months": recorded["lag_months"],
            "recomputed_pairs": len(pairs),
            "recomputed_pearson": correlation,
            "tolerance": tolerance,
        })

    if plan.get("sensitivity") == "leave_one_influential_month_out":
        contemporaneous = next((item for item in outcome["lag_results"]
                                if item["lag_months"] == 0), None)
        expected_sensitivity = _influential_sensitivity_replay(
            contemporaneous["paired_changes"] if contemporaneous else (),
            minimum_remaining=plan["minimum_usable_changes"] - 1,
        )
        recorded_sensitivity = outcome.get("sensitivity", {})
        for field in ("method", "status", "excluded_month", "excluded_right_month",
                      "observations_before", "observations_after", "minimum_after_removal",
                      "selection_rule"):
            if expected_sensitivity.get(field) != recorded_sensitivity.get(field):
                mismatches.append("influential observation sensitivity " + field)
        expected_r = expected_sensitivity.get("pearson")
        recorded_r = recorded_sensitivity.get("pearson")
        if expected_r is None:
            if recorded_r is not None:
                mismatches.append("influential observation sensitivity absent result")
        elif recorded_r is None or abs(expected_r - recorded_r) > tolerance:
            mismatches.append("influential observation sensitivity Pearson tolerance")

    artifacts = {}
    for row in (*left_rows, *right_rows):
        key = (row.source.path, row.source.digest)
        artifacts.setdefault(key, row)
    source_checks = []
    for (path, sha256), row in sorted(artifacts.items()):
        try:
            valid = bool(catalogue.validate_artifact(row))
        except Exception as error:
            valid = False
            detail = f"{type(error).__name__}: {str(error)[:180]}"
        else:
            detail = None
        source_checks.append({
            "path": path,
            "sha256": sha256,
            "verified": valid,
            "error": detail,
        })
    source_verified = bool(source_checks) and all(item["verified"] for item in source_checks)
    replay_verified = not mismatches
    return {
        "status": "verified" if replay_verified and source_verified else
                  "replayed_source_unverified" if replay_verified else "rejected",
        "replay_verified": replay_verified,
        "source_verified": source_verified,
        "fully_verified": replay_verified and source_verified,
        "pearson_tolerance": tolerance,
        "lag_checks": tuple(lag_checks),
        "source_checks": tuple(source_checks),
        "mismatches": tuple(mismatches),
        "limitations": (
            "Replay establishes numerical reproducibility, not independent confirmation.",
            "Source verification establishes captured-byte integrity, not semantic truth.",
            "No statistical association establishes causation.",
        ),
    }
