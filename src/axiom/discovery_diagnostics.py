"""Replayable robust diagnostics for bounded monthly economic movements."""
from fractions import Fraction
import json

from src.axiom.data import QueryError
from src.axiom.dataset_qualification import VintagePolicy, VintageStatus
from src.axiom.economic_catalogue import EconomicCatalogue
from src.axiom.economic_model import calendar_periods
from src.axiom.economic_qualification import publication_qualification
from src.axiom.semantic_contracts import NativeBinding, digest
from src.axiom.semantic_projection import resolve_binding


PROFILE_ID = "robust_monthly_mad_v1"
PROFILE_VERSION = 1
MIN_BASELINE_CHANGES = 24
MIN_COVERAGE = 0.80
MAD_SCALE = 0.67448975
MAD_THRESHOLD = 3.5


def _fraction(value):
    return value if isinstance(value, Fraction) else Fraction(str(value))


def _json_equal(left, right):
    """Compare persisted JSON receipts independently of tuple/list representation."""
    return json.dumps(left, ensure_ascii=False, sort_keys=True, separators=(",", ":")) == json.dumps(
        right, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
    )


def _median(values):
    ordered = sorted(values)
    if not ordered:
        raise ValueError("Median requires at least one observation.")
    middle = len(ordered) // 2
    return ordered[middle] if len(ordered) % 2 else (ordered[middle - 1] + ordered[middle]) / 2


def _month_number(period):
    year, month = map(int, period.split("-"))
    return year * 12 + month


def _shift(period, count):
    ordinal = _month_number(period) + count - 1
    return f"{ordinal // 12:04}-{ordinal % 12 + 1:02}"


def freeze_mad_plan(binding, *, baseline_start, baseline_end, scan_start, scan_end,
                    vintage_policy=None, catalogue=None):
    """Freeze a fixed historical baseline and immediately following scan interval."""
    if not isinstance(binding, NativeBinding):
        raise QueryError("Abnormal-movement diagnostics require one exact native binding.")
    if not all(isinstance(value, str) for value in (baseline_start, baseline_end, scan_start, scan_end)):
        raise QueryError("Specify four ISO monthly window boundaries.")
    if not (baseline_start < baseline_end < scan_start <= scan_end
            and _shift(baseline_end, 1) == scan_start):
        raise QueryError("The scan must immediately follow the frozen baseline.")
    catalogue = catalogue or EconomicCatalogue()
    series = resolve_binding(binding, catalogue)
    if series.frequency != "monthly" or series.calendar != "calendar" or series.measure not in {"price", "index"}:
        raise QueryError("The robust diagnostic requires one calendar-month price or index series.")
    baseline_levels = calendar_periods(baseline_start, baseline_end, "monthly", "calendar")
    scan_levels = calendar_periods(scan_start, scan_end, "monthly", "calendar")
    periods = (*baseline_levels, *scan_levels)
    policy = vintage_policy or VintagePolicy()
    payload = {
        "profile_id": PROFILE_ID, "profile_version": PROFILE_VERSION,
        "binding": binding.__dict__, "baseline_start": baseline_start,
        "baseline_end": baseline_end, "scan_start": scan_start, "scan_end": scan_end,
        "expected_periods": periods,
        "minimum_baseline_changes": MIN_BASELINE_CHANGES,
        "minimum_coverage": MIN_COVERAGE,
        "mad_scale": MAD_SCALE, "threshold": MAD_THRESHOLD,
        "vintage_policy": policy.__dict__,
        "seasonal_sensitivity_policy": {
            "enabled_when_baseline_changes_at_least": 36,
            "minimum_prior_changes_per_calendar_month": 3,
            "method": "month_median_removed_then_pooled_median_mad",
        },
        "no_interpolation_or_gap_bridging": True,
        "predictive_authority": False,
    }
    return {"id": "mad-plan:" + digest(payload), "status": "frozen", **payload}


def _usable_changes(rows, periods):
    observed = {row.period: row for row in rows if row.value is not None}
    changes, excluded_nonpositive, missing = {}, [], []
    for previous, current in zip(periods, periods[1:]):
        left, right = observed.get(previous), observed.get(current)
        if left is None or right is None:
            missing.append(current)
            continue
        x, y = _fraction(left.value), _fraction(right.value)
        if x <= 0 or y <= 0:
            excluded_nonpositive.append(current)
            continue
        changes[current] = y / x - 1
    return changes, observed, tuple(excluded_nonpositive), tuple(missing)


def _observation_receipt(rows, periods):
    by_period = {row.period: row for row in rows}
    return tuple({
        "period": period,
        "observation_id": by_period[period].id if period in by_period else None,
        "value": str(by_period[period].value)
        if period in by_period and by_period[period].value is not None else None,
        "capture_id": by_period[period].capture_id if period in by_period else None,
        "source_path": by_period[period].source.path if period in by_period else None,
        "source_sha256": by_period[period].source.digest if period in by_period else None,
        "locators": by_period[period].locators if period in by_period else (),
        "publication_status": str(by_period[period].publication_status)
        if period in by_period else None,
        "vintage": str(by_period[period].vintage) if period in by_period else None,
    } for period in periods)


def execute_mad_plan(plan, *, catalogue=None):
    if plan.get("status") != "frozen" or plan.get("profile_id") != PROFILE_ID:
        return {"status": "blocked", "blockers": ("mad_plan_not_frozen",)}
    catalogue = catalogue or EconomicCatalogue()
    binding = NativeBinding(**plan["binding"])
    series = resolve_binding(binding, catalogue)
    rows = catalogue.history(series, start=plan["baseline_start"], end=plan["scan_end"],
                             capture=binding.capture_id, limit=400)
    baseline_periods = calendar_periods(plan["baseline_start"], plan["baseline_end"],
                                        "monthly", "calendar")
    scan_periods = calendar_periods(plan["scan_start"], plan["scan_end"], "monthly", "calendar")
    expected = tuple(plan["expected_periods"])
    baseline_changes, observed, baseline_nonpositive, baseline_missing = _usable_changes(rows, baseline_periods)
    scan_changes, _observed, scan_nonpositive, scan_missing = _usable_changes(
        rows, (plan["baseline_end"], *scan_periods),
    )
    expected_baseline = max(0, len(baseline_periods) - 1)
    expected_scan = len(scan_periods)
    baseline_coverage = len(baseline_changes) / max(1, expected_baseline)
    scan_coverage = len(scan_changes) / max(1, expected_scan)
    artifacts = {}
    for row in rows:
        artifacts.setdefault((row.source.path, row.source.digest), row)
    source_checks = []
    for (source_path, expected_digest), row in sorted(artifacts.items()):
        try:
            valid = bool(catalogue.validate_artifact(row))
        except Exception as error:
            valid = False
            detail = f"{type(error).__name__}: {str(error)[:160]}"
        else:
            detail = None
        source_checks.append({"path": source_path, "sha256": expected_digest,
                              "verified": valid, "error": detail})
    source_verification = {"status": "source_verified" if source_checks and all(
        item["verified"] for item in source_checks) else "source_unverified",
        "checks": tuple(source_checks)}
    blockers = []
    if len(baseline_changes) < plan["minimum_baseline_changes"]:
        blockers.append("fewer_than_24_usable_baseline_changes")
    if baseline_coverage < plan["minimum_coverage"]:
        blockers.append("baseline_coverage_below_80_percent")
    if scan_coverage < plan["minimum_coverage"]:
        blockers.append("scan_coverage_below_80_percent")
    used_periods = tuple(sorted(set(expected) & set(observed)))
    policy = VintagePolicy(**plan["vintage_policy"])
    vintage, vintage_finding = publication_qualification(
        tuple(observed[period] for period in used_periods), policy=policy,
    )
    vintage_ok = vintage in {VintageStatus.COMPATIBLE, VintageStatus.ALLOWED_UNKNOWN}
    if not vintage_ok:
        blockers.append("publication_vintage_not_qualified")
    if blockers:
        return {
            "plan_id": plan["id"], "status": "blocked", "blockers": tuple(blockers),
            "source_series": {"series_id": series.id, "capture_id": binding.capture_id,
                              "descriptor_digest": binding.descriptor_digest},
            "observation_receipt": _observation_receipt(rows, expected),
            "source_verification": source_verification,
            "baseline": {"expected_changes": expected_baseline,
                         "usable_changes": len(baseline_changes),
                         "coverage_fraction": baseline_coverage,
                         "missing_change_months": baseline_missing,
                         "excluded_nonpositive_months": baseline_nonpositive},
            "scan": {"expected_changes": expected_scan, "usable_changes": len(scan_changes),
                     "coverage_fraction": scan_coverage,
                     "missing_change_months": scan_missing,
                     "excluded_nonpositive_months": scan_nonpositive},
            "publication_vintage": {"status": vintage.value,
                                    "finding": vintage_finding.status.value,
                                    "policy": policy.__dict__},
            "flags": (), "seasonal_sensitivity": {"status": "not_run"},
        }
    baseline_values = tuple(baseline_changes.values())
    center = _median(baseline_values)
    mad = _median(tuple(abs(value - center) for value in baseline_values))
    if mad == 0:
        return {
            "plan_id": plan["id"], "status": "degenerate_zero_mad",
            "blockers": ("frozen_baseline_mad_is_zero",),
            "source_series": {"series_id": series.id, "capture_id": binding.capture_id,
                              "descriptor_digest": binding.descriptor_digest},
            "observation_receipt": _observation_receipt(rows, expected),
            "source_verification": source_verification,
            "baseline": {"expected_changes": expected_baseline,
                         "usable_changes": len(baseline_changes),
                         "coverage_fraction": baseline_coverage,
                         "median": str(center), "mad": str(mad),
                         "missing_change_months": baseline_missing,
                         "excluded_nonpositive_months": baseline_nonpositive},
            "scan": {"expected_changes": expected_scan, "usable_changes": len(scan_changes),
                     "coverage_fraction": scan_coverage,
                     "missing_change_months": scan_missing,
                     "excluded_nonpositive_months": scan_nonpositive},
            "publication_vintage": {"status": vintage.value,
                                    "finding": vintage_finding.status.value,
                                    "policy": policy.__dict__},
            "flags": (), "seasonal_sensitivity": {"status": "not_run"},
        }
    scores = tuple({
        "period": period, "change": str(value),
        "signed_score": MAD_SCALE * float((value - center) / mad),
        "direction": "positive" if value > center else "negative" if value < center else "none",
        "flagged": abs(MAD_SCALE * float((value - center) / mad)) >= MAD_THRESHOLD,
    } for period, value in sorted(scan_changes.items()))
    flags = tuple(row for row in scores if row["flagged"])
    displayed = []
    for direction in ("positive", "negative"):
        displayed.extend(sorted((row for row in flags if row["direction"] == direction),
                                key=lambda row: (-abs(row["signed_score"]), row["period"]))[:2])
    seasonal = _seasonal_sensitivity(baseline_changes, scan_changes)
    return {
        "plan_id": plan["id"], "status": "computed",
        "source_series": {"series_id": series.id, "capture_id": binding.capture_id,
                          "descriptor_digest": binding.descriptor_digest},
        "observation_receipt": _observation_receipt(rows, expected),
        "baseline": {"expected_changes": expected_baseline,
                     "usable_changes": len(baseline_changes),
                     "coverage_fraction": baseline_coverage,
                     "median": str(center), "mad": str(mad),
                     "missing_change_months": baseline_missing,
                     "excluded_nonpositive_months": baseline_nonpositive},
        "scan": {"expected_changes": expected_scan, "usable_changes": len(scan_changes),
                 "coverage_fraction": scan_coverage,
                 "missing_change_months": scan_missing,
                 "excluded_nonpositive_months": scan_nonpositive},
        "publication_vintage": {"status": vintage.value,
                                "finding": vintage_finding.status.value,
                                "policy": policy.__dict__},
        "score_parameters": {"scale": MAD_SCALE, "threshold": MAD_THRESHOLD,
                             "threshold_calibrated_on_scan": False},
        "scores": scores, "flags": flags, "total_flags": len(flags),
        "displayed_flags": tuple(sorted(displayed, key=lambda row: row["period"])),
        "source_verification": source_verification,
        "seasonal_sensitivity": seasonal,
        "seasonality_limit": "Primary scores are unadjusted; calendar-month seasonality may explain a flag.",
        "interpretation_limit": "Retrospective anomaly screen, not a validated predictive trigger.",
    }


def _seasonal_sensitivity(baseline, scan):
    if len(baseline) < 36:
        return {"status": "not_enough_predeclared_baseline_for_seasonal_sensitivity"}
    grouped = {month: [] for month in range(1, 13)}
    for period, value in baseline.items():
        grouped[int(period.split("-")[1])].append(value)
    if any(len(values) < 3 for values in grouped.values()):
        return {"status": "calendar_month_group_has_fewer_than_three_prior_changes"}
    medians = {month: _median(values) for month, values in grouped.items()}
    residuals = tuple(value - medians[int(period.split("-")[1])]
                      for period, value in baseline.items())
    center = _median(residuals)
    mad = _median(tuple(abs(value - center) for value in residuals))
    if mad == 0:
        return {"status": "degenerate_seasonal_residual_mad"}
    rows = []
    for period, value in sorted(scan.items()):
        residual = value - medians[int(period.split("-")[1])]
        score = MAD_SCALE * float((residual - center) / mad)
        rows.append({"period": period, "signed_score": score,
                     "direction": "positive" if score > 0 else "negative" if score < 0 else "none",
                     "flagged": abs(score) >= MAD_THRESHOLD})
    return {"status": "computed", "baseline_changes": len(baseline),
            "minimum_per_calendar_month": 3, "median_absolute_deviation": str(mad),
            "flags": tuple(row for row in rows if row["flagged"]),
            "evaluated_months": tuple(rows),
            "interpretation_limit": "Predeclared month-median sensitivity; no predictive authority."}


def replay_mad_plan(plan, outcome, *, catalogue=None, tolerance=1e-10):
    """Re-read exact pinned observations and independently recompute MAD flags."""
    catalogue = catalogue or EconomicCatalogue()
    if (outcome.get("plan_id") != plan.get("id") or plan.get("status") != "frozen"
            or plan.get("profile_id") != PROFILE_ID or plan.get("profile_version") != PROFILE_VERSION
            or plan.get("minimum_baseline_changes") != MIN_BASELINE_CHANGES
            or plan.get("minimum_coverage") != MIN_COVERAGE
            or plan.get("mad_scale") != MAD_SCALE or plan.get("threshold") != MAD_THRESHOLD
            or plan.get("no_interpolation_or_gap_bridging") is not True):
        return {"status": "rejected", "reason": "plan/result identity mismatch"}
    try:
        binding = NativeBinding(**plan["binding"])
        series = resolve_binding(binding, catalogue)
        rows = catalogue.history(series, start=plan["baseline_start"], end=plan["scan_end"],
                                 capture=binding.capture_id, limit=400)
    except Exception as error:
        return {"status": "rejected", "reason": f"capture replay failed: {type(error).__name__}"}
    expected = tuple(plan["expected_periods"])
    if expected != (*calendar_periods(plan["baseline_start"], plan["baseline_end"], "monthly", "calendar"),
                    *calendar_periods(plan["scan_start"], plan["scan_end"], "monthly", "calendar")):
        return {"status": "rejected", "reason": "frozen diagnostic calendar mismatch"}
    observed = {row.period: row for row in rows if row.value is not None}

    def replay_changes(periods):
        result = {}
        for prior, current in zip(periods, periods[1:]):
            left, right = observed.get(prior), observed.get(current)
            if left is None or right is None:
                continue
            x, y = _fraction(left.value), _fraction(right.value)
            if x > 0 and y > 0:
                result[current] = y / x - 1
        return result
    baseline_periods = calendar_periods(plan["baseline_start"], plan["baseline_end"], "monthly", "calendar")
    scan_periods = calendar_periods(plan["scan_start"], plan["scan_end"], "monthly", "calendar")
    baseline = replay_changes(baseline_periods)
    scan = replay_changes((plan["baseline_end"], *scan_periods))
    expected_baseline_changes = max(0, len(baseline_periods) - 1)
    expected_scan_changes = len(scan_periods)
    baseline_coverage = len(baseline) / max(1, expected_baseline_changes)
    scan_coverage = len(scan) / max(1, expected_scan_changes)
    baseline_missing = tuple(current for previous, current in zip(baseline_periods, baseline_periods[1:])
                             if current not in baseline)
    scan_missing = tuple(current for current in scan_periods if current not in scan)
    baseline_nonpositive = tuple(current for previous, current in zip(baseline_periods, baseline_periods[1:])
                                 if current in observed and previous in observed
                                 and (_fraction(observed[previous].value) <= 0
                                      or _fraction(observed[current].value) <= 0))
    scan_nonpositive = tuple(current for previous, current in zip((plan["baseline_end"], *scan_periods),
                                                                  scan_periods)
                             if current in observed and previous in observed
                             and (_fraction(observed[previous].value) <= 0
                                  or _fraction(observed[current].value) <= 0))
    policy = VintagePolicy(**plan["vintage_policy"])
    used = tuple(observed[period] for period in sorted(set(plan["expected_periods"]) & set(observed)))
    vintage, vintage_finding = publication_qualification(used, policy=policy)
    vintage_ok = vintage in {VintageStatus.COMPATIBLE, VintageStatus.ALLOWED_UNKNOWN}
    blockers = []
    if len(baseline) < MIN_BASELINE_CHANGES:
        blockers.append("fewer_than_24_usable_baseline_changes")
    if baseline_coverage < MIN_COVERAGE:
        blockers.append("baseline_coverage_below_80_percent")
    if scan_coverage < MIN_COVERAGE:
        blockers.append("scan_coverage_below_80_percent")
    if not vintage_ok:
        blockers.append("publication_vintage_not_qualified")
    expected_blockers = tuple(blockers)
    if outcome.get("status") == "degenerate_zero_mad":
        expected_blockers = ("frozen_baseline_mad_is_zero",)
    if expected_blockers != tuple(outcome.get("blockers", ())):
        return {"status": "rejected", "reason": "diagnostic qualification mismatch"}
    expected_status = "blocked" if blockers else "computed"
    center = None
    mad = None
    expected_scores = []
    seasonal = {"status": "not_enough_predeclared_baseline_for_seasonal_sensitivity"}
    if not blockers:
        baseline_values = sorted(baseline.values())
        middle = len(baseline_values) // 2
        center = baseline_values[middle] if len(baseline_values) % 2 else (
            baseline_values[middle - 1] + baseline_values[middle]
        ) / 2
        deviations = sorted(abs(value - center) for value in baseline_values)
        middle = len(deviations) // 2
        mad = deviations[middle] if len(deviations) % 2 else (
            deviations[middle - 1] + deviations[middle]
        ) / 2
        if mad == 0:
            expected_status = "degenerate_zero_mad"
        else:
            for period, value in sorted(scan.items()):
                score = MAD_SCALE * float((value - center) / mad)
                expected_scores.append({
                    "period": period, "change": str(value), "signed_score": score,
                    "direction": "positive" if value > center else "negative" if value < center else "none",
                    "flagged": abs(score) >= MAD_THRESHOLD,
                })
            seasonal = _seasonal_sensitivity_replay(baseline, scan)
    if outcome.get("status") != expected_status:
        return {"status": "rejected", "reason": "diagnostic terminal disposition mismatch"}
    expected_receipt = _observation_receipt(rows, tuple(plan["expected_periods"]))
    if not _json_equal(outcome.get("observation_receipt", ()), expected_receipt):
        return {"status": "rejected", "reason": "exact observation receipt mismatch"}
    series = resolve_binding(NativeBinding(**plan["binding"]), catalogue)
    if outcome.get("source_series") != {
        "series_id": series.id, "capture_id": plan["binding"]["capture_id"],
        "descriptor_digest": plan["binding"]["descriptor_digest"],
    }:
        return {"status": "rejected", "reason": "native series identity mismatch"}
    baseline_outcome = outcome.get("baseline", {})
    scan_outcome = outcome.get("scan", {})
    for recorded, count, coverage, expected_count, missing, nonpositive in (
        (baseline_outcome, len(baseline), baseline_coverage, expected_baseline_changes,
         baseline_missing, baseline_nonpositive),
        (scan_outcome, len(scan), scan_coverage, expected_scan_changes,
         scan_missing, scan_nonpositive),
    ):
        if (recorded.get("usable_changes") != count or recorded.get("expected_changes") != expected_count
                or abs(recorded.get("coverage_fraction", -1) - coverage) > tolerance
                or tuple(recorded.get("missing_change_months", ())) != missing
                or tuple(recorded.get("excluded_nonpositive_months", ())) != nonpositive):
            return {"status": "rejected", "reason": "coverage or excluded-date receipt mismatch"}
    recorded_vintage = outcome.get("publication_vintage", {})
    if recorded_vintage != {"status": vintage.value, "finding": vintage_finding.status.value,
                            "policy": policy.__dict__}:
        return {"status": "rejected", "reason": "publication vintage mismatch"}
    if expected_status == "degenerate_zero_mad":
        if mad != 0 or baseline_outcome.get("median") != str(center) or baseline_outcome.get("mad") != str(mad):
            return {"status": "rejected", "reason": "degenerate baseline receipt mismatch"}
    if expected_status == "computed":
        if outcome.get("score_parameters") != {
            "scale": MAD_SCALE, "threshold": MAD_THRESHOLD,
            "threshold_calibrated_on_scan": False,
        }:
            return {"status": "rejected", "reason": "score parameters were altered"}
        if str(center) != baseline_outcome.get("median") or str(mad) != baseline_outcome.get("mad"):
            return {"status": "rejected", "reason": "baseline median or MAD mismatch"}
        recorded = tuple(outcome.get("scores", ()))
        if len(recorded) != len(expected_scores):
            return {"status": "rejected", "reason": "scan score denominator mismatch"}
        for actual, expected_score in zip(recorded, expected_scores, strict=True):
            if (actual.get("period") != expected_score["period"]
                    or actual.get("change") != expected_score["change"]
                    or actual.get("direction") != expected_score["direction"]
                    or actual.get("flagged") != expected_score["flagged"]
                    or abs(actual.get("signed_score", float("inf"))
                           - expected_score["signed_score"]) > tolerance):
                return {"status": "rejected", "reason": "MAD score or flag mismatch"}
        flags = tuple(item for item in expected_scores if item["flagged"])
        if outcome.get("total_flags") != len(flags):
            return {"status": "rejected", "reason": "flag count mismatch"}
        expected_displayed = []
        for direction in ("positive", "negative"):
            expected_displayed.extend(sorted(
                (item for item in flags if item["direction"] == direction),
                key=lambda item: (-abs(item["signed_score"]), item["period"]),
            )[:2])
        if tuple(outcome.get("displayed_flags", ())) != tuple(
                sorted(expected_displayed, key=lambda item: item["period"])):
            return {"status": "rejected", "reason": "displayed lead selection mismatch"}
        recorded_seasonal = outcome.get("seasonal_sensitivity", {})
        if recorded_seasonal.get("status") != seasonal.get("status"):
            return {"status": "rejected", "reason": "seasonal sensitivity disposition mismatch"}
        if seasonal.get("status") == "computed":
            expected_rows = seasonal["evaluated_months"]
            actual_rows = recorded_seasonal.get("evaluated_months", ())
            if len(expected_rows) != len(actual_rows):
                return {"status": "rejected", "reason": "seasonal scan denominator mismatch"}
            for actual, expected_row in zip(actual_rows, expected_rows, strict=True):
                if (actual.get("period") != expected_row["period"]
                        or actual.get("flagged") != expected_row["flagged"]
                        or abs(actual.get("signed_score", float("inf"))
                               - expected_row["signed_score"]) > tolerance):
                    return {"status": "rejected", "reason": "seasonal sensitivity score mismatch"}
            if (recorded_seasonal.get("median_absolute_deviation")
                    != seasonal.get("median_absolute_deviation")
                    or tuple((item["period"], item["flagged"])
                             for item in recorded_seasonal.get("flags", ()))
                    != tuple((item["period"], item["flagged"])
                             for item in seasonal.get("flags", ()))):
                return {"status": "rejected", "reason": "seasonal summary mismatch"}
    artifact_rows = {}
    for row in rows:
        artifact_rows.setdefault((row.source.path, row.source.digest), row)
    checks = []
    for (path, expected_digest), row in sorted(artifact_rows.items()):
        try:
            valid = bool(catalogue.validate_artifact(row))
        except Exception:
            valid = False
        checks.append({"artifact": path, "digest_matches": valid,
                       "expected_digest": expected_digest})
    source_ok = bool(checks) and all(item["digest_matches"] for item in checks)
    recorded_source = outcome.get("source_verification", {})
    if recorded_source.get("status") != "source_verified":
        return {"status": "rejected", "reason": "execution source artifact check failed"}
    expected_paths = tuple((item["path"], item["sha256"]) for item in recorded_source.get("checks", ()))
    replay_paths = tuple((item["artifact"], item["expected_digest"]) for item in checks)
    if expected_paths != replay_paths:
        return {"status": "rejected", "reason": "source artifact denominator mismatch"}
    return {"status": "verified" if source_ok else "rejected",
            "replay_verified": True, "source_verified": source_ok,
            "fully_verified": source_ok, "scores_checked": len(outcome.get("scores", ())),
            "flags_checked": outcome.get("total_flags", 0),
            "tolerance": tolerance, "artifacts": len(checks),
            "captured_artifact_integrity_only": True}


def _seasonal_sensitivity_replay(baseline, scan):
    if len(baseline) < 36:
        return {"status": "not_enough_predeclared_baseline_for_seasonal_sensitivity"}
    groups = {month: [] for month in range(1, 13)}
    for period, value in baseline.items():
        groups[int(period.split("-")[1])].append(value)
    if any(len(rows) < 3 for rows in groups.values()):
        return {"status": "calendar_month_group_has_fewer_than_three_prior_changes"}
    month_medians = {}
    for month, rows in groups.items():
        ordered = sorted(rows)
        middle = len(ordered) // 2
        month_medians[month] = ordered[middle] if len(ordered) % 2 else (
            ordered[middle - 1] + ordered[middle]
        ) / 2
    residuals = [value - month_medians[int(period.split("-")[1])]
                 for period, value in baseline.items()]
    residuals.sort()
    middle = len(residuals) // 2
    center = residuals[middle] if len(residuals) % 2 else (
        residuals[middle - 1] + residuals[middle]
    ) / 2
    deviations = sorted(abs(value - center) for value in residuals)
    middle = len(deviations) // 2
    mad = deviations[middle] if len(deviations) % 2 else (
        deviations[middle - 1] + deviations[middle]
    ) / 2
    if mad == 0:
        return {"status": "degenerate_seasonal_residual_mad"}
    rows = []
    for period, value in sorted(scan.items()):
        residual = value - month_medians[int(period.split("-")[1])]
        score = MAD_SCALE * float((residual - center) / mad)
        rows.append({"period": period, "signed_score": score,
                     "flagged": abs(score) >= MAD_THRESHOLD})
    flags = tuple(row for row in rows if row["flagged"])
    return {"status": "computed", "evaluated_months": tuple(rows),
            "median_absolute_deviation": str(mad),
            "flags": tuple({"period": item["period"], "flagged": True} for item in flags)}
