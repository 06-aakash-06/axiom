"""Independent source checks and arithmetic replay for discovery investigations."""
from fractions import Fraction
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


def replay_analysis(plan, outcome, *, catalogue=None, tolerance=1e-10):
    """Re-resolve captures, operands and lag results using separate arithmetic."""
    if plan.get("status") != "frozen" or outcome.get("plan_id") != plan.get("id"):
        return {"status": "rejected", "reason": "plan/result identity mismatch"}
    catalogue = catalogue or EconomicCatalogue()
    try:
        left_binding = NativeBinding(**plan["left_binding"])
        right_binding = NativeBinding(**plan["right_binding"])
        left_series = resolve_binding(left_binding, catalogue)
        right_series = resolve_binding(right_binding, catalogue)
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
    if not vintage_qualified:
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

    if tuple(outcome.get("operand_receipt", {}).get("left", ())) != expected_receipt(
            left_rows, left_binding):
        mismatches.append("left observation keys, locators or level operands")
    if tuple(outcome.get("operand_receipt", {}).get("right", ())) != expected_receipt(
            right_rows, right_binding):
        mismatches.append("right observation keys, locators or level operands")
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
