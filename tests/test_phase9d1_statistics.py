from dataclasses import asdict
from fractions import Fraction
from hashlib import sha256
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from src.axiom.dataset_qualification import VintagePolicy
from src.axiom.datasets import U
from src.axiom.discovery_statistics import execute_analysis_plan
from src.axiom.discovery_verification import replay_analysis
from src.axiom.economic_model import calendar_periods
from src.axiom.semantic_contracts import NativeBinding


class SyntheticCatalogue:
    def __init__(self, rows):
        self.rows = rows

    def history(self, series, *, start, end, capture, limit):
        return tuple(row for row in self.rows[series.id] if start <= row.period <= end)[:limit]

    def validate_artifact(self, row):
        return True


def synthetic_fixture(months=31):
    periods = calendar_periods("2020-01", "2020-01", "monthly", "calendar")
    while len(periods) < months:
        last = periods[-1]
        year, month = map(int, last.split("-"))
        month += 1
        if month == 13:
            year, month = year + 1, 1
        periods = (*periods, f"{year:04}-{month:02}")
    series = {
        "left": SimpleNamespace(id="series:left", dataset="fixture_left", frequency="monthly"),
        "right": SimpleNamespace(id="series:right", dataset="fixture_right", frequency="monthly"),
    }
    rows = {}
    bindings = {}
    for side, item in series.items():
        binding = NativeBinding(
            dataset=item.dataset, series_id=item.id, capture_id=f"capture:{side}",
            selector={"code": side}, descriptor_digest=sha256(side.encode()).hexdigest(),
        )
        bindings[side] = binding
        level = Fraction(100)
        observations = []
        for index, period in enumerate(periods):
            if index:
                level *= Fraction(100 + index % 5 + 1, 100)
            artifact = SimpleNamespace(
                url=f"https://fixture.invalid/{side}.csv",
                path=f"fixture/{side}.csv", digest=sha256(side.encode()).hexdigest(),
            )
            observations.append(SimpleNamespace(
                id=f"observation:{side}:{period}", period=period, value=level,
                capture_id=binding.capture_id, source=artifact,
                locators=(f"row:{index + 1}",), publication_status=U,
                edition=U, vintage=U,
            ))
        rows[item.id] = tuple(observations)
    start, end = periods[0], periods[-1]
    plan = {
        "id": "analysis-plan:synthetic", "status": "frozen",
        "candidate_id": "investigation:synthetic", "run_id": "run:synthetic",
        "projection_id": "projection:synthetic", "profile_id": "monthly_percent_change_lags_v1",
        "profile_version": 1,
        "left_binding": asdict(bindings["left"]),
        "right_binding": asdict(bindings["right"]),
        "left_descriptor_digest": bindings["left"].descriptor_digest,
        "right_descriptor_digest": bindings["right"].descriptor_digest,
        "start": start, "end": end,
        "expected_calendar_periods": periods,
        "minimum_usable_changes": 24, "lags": (-1, 0, 1),
        "minimum_half_window_changes": 12,
        "lag_convention": "lag k pairs left change at t with right change at t+k; positive k means left leads right",
        "vintage_policy": asdict(VintagePolicy()),
        "selection_lineage": {"fixture": True},
        "semantic_authority": {"status": "unassessed", "authority": "coverage_only"},
        "causal_authority": False,
    }
    return plan, series, SyntheticCatalogue(rows)


class Phase9D1NumericalReplayTests(unittest.TestCase):
    def test_bounded_execution_is_exactly_replayable_without_causal_authority(self):
        plan, series, catalogue = synthetic_fixture()
        with patch("src.axiom.discovery_statistics.resolve_binding",
                   side_effect=lambda binding, _: series[
                       "left" if binding.dataset == "fixture_left" else "right"]), \
                patch("src.axiom.discovery_verification.resolve_binding",
                      side_effect=lambda binding, _: series[
                          "left" if binding.dataset == "fixture_left" else "right"]), \
                patch("src.axiom.discovery_statistics.append_event"):
            outcome = execute_analysis_plan(plan, catalogue=catalogue, verify_sources=True)
            replay = replay_analysis(plan, outcome, catalogue=catalogue)

        self.assertEqual(outcome["status"], "computed")
        self.assertEqual([item["lag_months"] for item in outcome["lag_results"]], [-1, 0, 1])
        self.assertEqual([item["usable_paired_changes"] for item in outcome["lag_results"]], [29, 30, 29])
        self.assertEqual(outcome["lag_results"][1]["pearson"], 1.0)
        self.assertEqual([item["usable_paired_changes"] for item in outcome["half_windows"]], [15, 15])
        self.assertTrue(outcome["publication_vintage"]["eligible_for_analysis"])
        self.assertIn("No causal effect", outcome["interpretation_limits"][2])
        self.assertEqual(replay["status"], "verified")
        self.assertTrue(replay["replay_verified"])
        self.assertTrue(replay["source_verified"])
        self.assertTrue(replay["fully_verified"])
        self.assertFalse(plan["causal_authority"])

    def test_replay_rejects_a_changed_exact_operand(self):
        plan, series, catalogue = synthetic_fixture()
        with patch("src.axiom.discovery_statistics.resolve_binding",
                   side_effect=lambda binding, _: series[
                       "left" if binding.dataset == "fixture_left" else "right"]), \
                patch("src.axiom.discovery_verification.resolve_binding",
                      side_effect=lambda binding, _: series[
                          "left" if binding.dataset == "fixture_left" else "right"]), \
                patch("src.axiom.discovery_statistics.append_event"):
            outcome = execute_analysis_plan(plan, catalogue=catalogue, verify_sources=True)
            changed = dict(outcome)
            lags = [dict(item) for item in outcome["lag_results"]]
            pairs = [tuple(item) for item in lags[1]["paired_changes"]]
            pairs[0] = (*pairs[0][:2], "999/1000", pairs[0][3])
            lags[1]["paired_changes"] = tuple(pairs)
            changed["lag_results"] = tuple(lags)
            replay = replay_analysis(plan, changed, catalogue=catalogue)

        self.assertEqual(replay["status"], "rejected")
        self.assertFalse(replay["replay_verified"])
        self.assertTrue(any("exact operands at lag 0" in item for item in replay["mismatches"]))


if __name__ == "__main__":
    unittest.main()
