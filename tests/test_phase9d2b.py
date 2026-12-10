from dataclasses import asdict
from fractions import Fraction
from hashlib import sha256
from types import SimpleNamespace
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from src.axiom.dataset_qualification import VintagePolicy
from src.axiom.discovery_diagnostics import (
    MAD_THRESHOLD, execute_mad_plan, freeze_mad_plan, replay_mad_plan,
)
from src.axiom.discovery_runtime import reserve_runtime_call
from src.axiom.discovery_statistics import (
    CPI_DES_CROSS_SOURCE_PROFILE, CPI_WPI_CROSS_SOURCE_PROFILE,
    SHORT_INDEX_PROFILE, WPI_INDEX_SHORT_PROFILE,
    execute_analysis_plan, freeze_analysis_plan,
)
from src.axiom.discovery_verification import replay_analysis
from src.axiom.discovery_workflow import (
    WorkflowLimits, DiscoveryCoordinator, _scope_mentioned, _classify_outcome,
    _rank_metadata, frontier_query,
)
from src.axiom.economic_catalogue import Intersection
from src.axiom.economic_model import Geography, calendar_periods
from src.axiom.local_ui import page as local_ui_page
from src.axiom.semantic_contracts import NativeBinding
from src.axiom.semantic_decisions import (
    decision_schema, enforce_mechanism_scope, evidence_applicability, parse_decision,
)
from src.discovery.model import ModelCall, local_discovery_provider
from src.axiom.semantic_graph import InvestigationCandidate
from src.axiom.semantic_tools import SemanticTools
from src.axiom.semantic_store import (
    finish_run, now, reader, reserve_discovery_execution,
    save_investigation_hypothesis, save_run, writer,
)


def _periods(start, count):
    current = start
    output = []
    for _ in range(count):
        output.append(current)
        year, month = map(int, current.split("-"))
        month += 1
        if month == 13:
            year, month = year + 1, 1
        current = f"{year:04}-{month:02}"
    return tuple(output)


class SyntheticCatalogue:
    def __init__(self, series_rows):
        self.series_rows = series_rows
        self.loads = 0

    def history(self, series, *, start, end, capture, limit=400):
        self.loads += 1
        return tuple(row for row in self.series_rows[series.id]
                     if start <= row.period <= end and row.capture_id == capture)[:limit]

    def intersection(self, left, right, *, left_capture=None, right_capture=None):
        a = {row.period for row in self.series_rows[left.id] if row.value is not None}
        b = {row.period for row in self.series_rows[right.id] if row.value is not None}
        return Intersection(left.area == right.area, tuple(sorted(a & b)))

    def validate_artifact(self, _row):
        return True


def _series(dataset, series_id, *, area, label, measure, base_year, code, unit="index_point"):
    return SimpleNamespace(
        dataset=dataset, id=series_id, label=label, code=code, area=area,
        measure=measure, base_year=base_year, population="Combined" if dataset == "cpi" else "all",
        native_edition="Current" if dataset == "cpi" else "2022-23",
        frequency="monthly", calendar="calendar", unit=unit,
        native_unit=unit, family="food", category_path=((code, label),),
        category_level="item", derived=False,
        transaction_stage="retail" if dataset == "cpi" else "wholesale",
    )


def _rows(series, binding, periods, changes=None):
    value = Fraction(100)
    rows = []
    changes = changes or {}
    for index, period in enumerate(periods):
        if index:
            change = changes.get(period, Fraction((index % 7) - 3, 1000))
            value *= 1 + change
        source = SimpleNamespace(
            url=f"https://fixture.invalid/{series.dataset}.csv",
            path=f"fixture/{series.dataset}.csv",
            digest=sha256(series.dataset.encode()).hexdigest(),
        )
        rows.append(SimpleNamespace(
            id=f"observation:{series.dataset}:{period}", period=period, value=value,
            capture_id=binding.capture_id, source=source, locators=(f"row:{index+1}",),
            publication_status="final", edition="Current", vintage="2024",
        ))
    return tuple(rows)


def _analysis_fixture(profile=SHORT_INDEX_PROFILE, months=22):
    area = (Geography("state_or_ut", ("India", "Kerala"))
            if profile == CPI_DES_CROSS_SOURCE_PROFILE
            else Geography("national", ("India",)))
    left_dataset = "wpi" if profile == WPI_INDEX_SHORT_PROFILE else "cpi"
    left_base = "2022-23" if left_dataset == "wpi" else "2024"
    left_code = "1101020102" if left_dataset == "wpi" else "01.1.1.1.1"
    left = _series(left_dataset, f"{left_dataset}-tomato", area=area, label="Tomato", measure="index",
                   base_year=left_base, code=left_code)
    if profile == CPI_WPI_CROSS_SOURCE_PROFILE:
        right_dataset, right_base, right_label = "wpi", "2022-23", "Tomato"
    elif profile == CPI_DES_CROSS_SOURCE_PROFILE:
        right_dataset, right_base, right_label = "kerala_des", "not_applicable", "Tomato (Kg.)"
    elif profile == WPI_INDEX_SHORT_PROFILE:
        right_dataset, right_base, right_label = "wpi", "2022-23", "Onion"
    else:
        right_dataset, right_base, right_label = "cpi", "2024", "Onion"
    if profile == SHORT_INDEX_PROFILE:
        right = _series(right_dataset, "cpi-onion", area=area, label=right_label,
                        measure="index", base_year=right_base, code="01.1.1.1.2")
    elif profile == CPI_DES_CROSS_SOURCE_PROFILE:
        right = _series(right_dataset, "des-tomato", area=area, label=right_label,
                        measure="price", base_year=right_base, code=right_label, unit="INR/kg")
    else:
        right_id = "wpi-onion" if profile == WPI_INDEX_SHORT_PROFILE else "wpi-tomato"
        right = _series(right_dataset, right_id, area=area, label=right_label,
                        measure="index", base_year=right_base, code="01.1.1.1.1")
    bindings = {
        left.id: NativeBinding(left.dataset, left.id, "capture:left", {"dataset": left.dataset}, "digest-left"),
        right.id: NativeBinding(right.dataset, right.id, "capture:right", {"dataset": right.dataset}, "digest-right"),
    }
    periods = _periods("2024-01", months)
    rows = {left.id: _rows(left, bindings[left.id], periods),
            right.id: _rows(right, bindings[right.id], periods)}
    catalogue = SyntheticCatalogue(rows)
    candidate = InvestigationCandidate(
        id="investigation:synthetic", run_id="run:synthetic", projection_id="projection:synthetic",
        origin="coverage_screen", left=bindings[left.id], right=bindings[right.id],
        profile_id=profile.id, qualification={"eligible": True}, selection_lineage={},
        semantic_authority={"status": "unassessed"}, hypothesis_id=None, claim_id=None,
        status="eligible", blockers=(),
    )
    return candidate, {left.id: left, right.id: right}, catalogue


def _diagnostic_fixture(*, constant=False, drop_period=None):
    series = _series("kerala_des", "des-tomato", area=Geography("state_or_ut", ("India", "Kerala")),
                     label="Tomato", measure="price", base_year="not_applicable",
                     code="tomato", unit="INR/kg")
    binding = NativeBinding(series.dataset, series.id, "capture:des", {"dataset": series.dataset}, "digest-des")
    periods = _periods("2020-01", 43)
    changes = {}
    for index, period in enumerate(periods[1:]):
        if period <= "2023-01":
            changes[period] = Fraction(1, 1000) if constant else Fraction((index % 7) - 3, 1000)
        else:
            changes[period] = Fraction(1, 10) if index % 2 == 0 else Fraction(-1, 10)
    rows = _rows(series, binding, periods, changes)
    if drop_period:
        rows = tuple(row for row in rows if row.period != drop_period)
    return series, binding, periods, SyntheticCatalogue({series.id: rows})


class ProfileContractTests(unittest.TestCase):
    def test_short_and_cross_source_profiles_replay_and_detect_tampering(self):
        for profile in (SHORT_INDEX_PROFILE, WPI_INDEX_SHORT_PROFILE,
                        CPI_DES_CROSS_SOURCE_PROFILE, CPI_WPI_CROSS_SOURCE_PROFILE):
            candidate, series, catalogue = _analysis_fixture(profile=profile)
            with patch("src.axiom.discovery_statistics.resolve_binding",
                       side_effect=lambda binding, _catalogue: series[binding.series_id]), \
                    patch("src.axiom.discovery_verification.resolve_binding",
                          side_effect=lambda binding, _catalogue: series[binding.series_id]), \
                    patch("src.axiom.discovery_statistics.append_event"):
                plan = freeze_analysis_plan(candidate, catalogue=catalogue)
                outcome = execute_analysis_plan(plan, catalogue=catalogue, verify_sources=True)
                replay = replay_analysis(plan, outcome, catalogue=catalogue)
                persisted_replay = replay_analysis(
                    json.loads(json.dumps(plan)), json.loads(json.dumps(outcome)),
                    catalogue=catalogue,
                )
            self.assertEqual(plan["status"], "frozen")
            self.assertEqual(outcome["status"], "computed")
            self.assertEqual(outcome["lag_results"][0]["usable_paired_changes"], 21)
            self.assertEqual(outcome["sensitivity"]["status"], "computed")
            self.assertTrue(replay["fully_verified"])
            self.assertTrue(persisted_replay["fully_verified"])
            tampered = dict(outcome)
            sensitivity = dict(outcome["sensitivity"])
            sensitivity["pearson"] += 0.02
            tampered["sensitivity"] = sensitivity
            rejected = replay_analysis(plan, tampered, catalogue=catalogue)
            self.assertEqual(rejected["status"], "rejected")

    def test_short_wpi_profile_requires_matching_all_india_item_indices(self):
        candidate, series, catalogue = _analysis_fixture(profile=WPI_INDEX_SHORT_PROFILE)
        from src.axiom.discovery_statistics import qualify_pair
        from src.axiom.semantic_discovery import _supported_pair_profile
        with patch("src.axiom.discovery_statistics.resolve_binding",
                   side_effect=lambda binding, _catalogue: series[binding.series_id]):
            _, _, _, qualified = qualify_pair(
                candidate.left, candidate.right, profile=WPI_INDEX_SHORT_PROFILE,
                catalogue=catalogue,
            )
            wrong_scope = dict(series)
            wrong_scope[candidate.right.series_id] = _series(
                "wpi", candidate.right.series_id,
                area=Geography("state_or_ut", ("India", "Kerala")), label="Onion",
                measure="index", base_year="2022-23", code="1101010000",
            )
        with patch("src.axiom.discovery_statistics.resolve_binding",
                   side_effect=lambda binding, _catalogue: wrong_scope[binding.series_id]):
            _, _, _, blocked = qualify_pair(
                candidate.left, candidate.right, profile=WPI_INDEX_SHORT_PROFILE,
                catalogue=catalogue,
            )
        self.assertTrue(qualified["eligible"])
        self.assertEqual(_supported_pair_profile(
            series[candidate.left.series_id], series[candidate.right.series_id],
        ), WPI_INDEX_SHORT_PROFILE)
        self.assertIn("exact_all_india_scope_required", blocked["blockers"])

    def test_cross_source_profile_scope_requires_exact_typed_contract(self):
        candidate, series, catalogue = _analysis_fixture(profile=CPI_WPI_CROSS_SOURCE_PROFILE)
        self.assertEqual(candidate.profile_id, CPI_WPI_CROSS_SOURCE_PROFILE.id)
        wrong_scope = dict(series)
        wrong_scope[candidate.right.series_id] = _series(
            "wpi", candidate.right.series_id, area=Geography("state_or_ut", ("India", "Kerala")),
            label="Tomato", measure="index", base_year="2022-23", code="01.1.1.1.1",
        )
        from src.axiom.discovery_statistics import qualify_pair
        with patch("src.axiom.discovery_statistics.resolve_binding",
                   side_effect=lambda binding, _catalogue: wrong_scope[binding.series_id]):
            _, _, _, qualification = qualify_pair(
                candidate.left, candidate.right, profile=CPI_WPI_CROSS_SOURCE_PROFILE,
                catalogue=catalogue,
            )
        self.assertFalse(qualification["eligible"])
        self.assertIn("exact_all_india_scope_required", qualification["blockers"])

    def test_cross_source_profile_rejects_cpi_subclass_as_non_item_operand(self):
        candidate, series, catalogue = _analysis_fixture(profile=CPI_WPI_CROSS_SOURCE_PROFILE)
        wrong_grain = dict(series)
        parent = _series(
            "cpi", candidate.left.series_id, area=Geography("national", ("India",)),
            label="Tomato", measure="index", base_year="2024", code="01.1.1.1.1",
        )
        parent.category_level = "sub_class"
        wrong_grain[candidate.left.series_id] = parent
        from src.axiom.discovery_statistics import qualify_pair
        from src.axiom.semantic_discovery import _supported_pair_profile
        with patch("src.axiom.discovery_statistics.resolve_binding",
                   side_effect=lambda binding, _catalogue: wrong_grain[binding.series_id]):
            _, _, _, qualification = qualify_pair(
                candidate.left, candidate.right, profile=CPI_WPI_CROSS_SOURCE_PROFILE,
                catalogue=catalogue,
            )
        self.assertFalse(qualification["eligible"])
        self.assertIn("cpi_current_combined_base_2024_item_index_required", qualification["blockers"])
        self.assertIsNone(_supported_pair_profile(
            parent, series[candidate.right.series_id],
        ))

    def test_short_profile_exact_19_level_entry_boundary(self):
        short, series, catalogue = _analysis_fixture(months=18)
        adequate, adequate_series, adequate_catalogue = _analysis_fixture(months=19)
        with patch("src.axiom.discovery_statistics.resolve_binding",
                   side_effect=lambda binding, _catalogue: series[binding.series_id]):
            blocked = freeze_analysis_plan(short, catalogue=catalogue)
        with patch("src.axiom.discovery_statistics.resolve_binding",
                   side_effect=lambda binding, _catalogue: adequate_series[binding.series_id]):
            plan = freeze_analysis_plan(adequate, catalogue=adequate_catalogue)
        self.assertEqual(blocked["status"], "blocked")
        self.assertIn("fewer_than_19_common_levels_in_window", blocked["blockers"])
        self.assertEqual(plan["status"], "frozen")


class DiagnosticReplayTests(unittest.TestCase):
    def _run(self, *, constant=False, drop_period=None):
        series, binding, periods, catalogue = _diagnostic_fixture(
            constant=constant, drop_period=drop_period,
        )
        with patch("src.axiom.discovery_diagnostics.resolve_binding", return_value=series):
            plan = freeze_mad_plan(
                binding, baseline_start="2020-01", baseline_end="2023-01",
                scan_start="2023-02", scan_end="2023-07", catalogue=catalogue,
            )
            outcome = execute_mad_plan(plan, catalogue=catalogue)
            replay = replay_mad_plan(plan, outcome, catalogue=catalogue)
        return plan, outcome, replay, catalogue

    def test_frozen_mad_flags_both_signs_and_replays_all_displayed_fields(self):
        plan, outcome, replay, catalogue = self._run()
        self.assertEqual(outcome["status"], "computed")
        self.assertEqual(outcome["score_parameters"]["threshold"], MAD_THRESHOLD)
        self.assertGreater(outcome["total_flags"], 0)
        self.assertEqual({item["direction"] for item in outcome["flags"]}, {"positive", "negative"})
        self.assertTrue(replay["fully_verified"])
        series, _binding, _periods_value, _catalogue = _diagnostic_fixture()
        with patch("src.axiom.discovery_diagnostics.resolve_binding", return_value=series):
            persisted = replay_mad_plan(
                json.loads(json.dumps(plan)), json.loads(json.dumps(outcome)), catalogue=catalogue,
            )
        self.assertTrue(persisted["fully_verified"])
        changed = dict(outcome)
        scores = [dict(item) for item in outcome["scores"]]
        scores[0]["signed_score"] += 0.1
        changed["scores"] = tuple(scores)
        self.assertEqual(replay_mad_plan(plan, changed, catalogue=catalogue)["status"], "rejected")

    def test_zero_mad_and_missing_month_are_explicitly_disposed(self):
        _plan, outcome, replay, _catalogue = self._run(constant=True)
        self.assertEqual(outcome["status"], "degenerate_zero_mad")
        self.assertEqual(outcome["flags"], ())
        self.assertTrue(replay["fully_verified"])
        series, _binding, _periods_value, _catalogue2 = _diagnostic_fixture(constant=True)
        with patch("src.axiom.discovery_diagnostics.resolve_binding", return_value=series):
            persisted = replay_mad_plan(
                json.loads(json.dumps(_plan)), json.loads(json.dumps(outcome)), catalogue=_catalogue,
            )
        self.assertTrue(persisted["fully_verified"])
        _plan, outcome, replay, _catalogue = self._run(drop_period="2021-06")
        self.assertEqual(outcome["status"], "computed")
        self.assertIn("2021-06", outcome["baseline"]["missing_change_months"])
        self.assertIn("2021-07", outcome["baseline"]["missing_change_months"])
        self.assertTrue(replay["fully_verified"])

    def test_workflow_persists_the_frozen_diagnostic_and_full_replay_receipt(self):
        with TemporaryDirectory() as temporary:
            path = Path(temporary) / "semantic.sqlite"
            with writer(path) as db:
                db.execute("INSERT INTO projection VALUES (?,?,?,?,?,?,?,?)",
                           ("projection:test", 1, now(), "digest", "[]", 0, 0, "[]"))
            save_run("run:diagnostic", "projection:test", "focused", {}, {}, path)
            area = Geography("state_or_ut", ("India", "Kerala"))
            series = SimpleNamespace(
                id="cpi-tomato", dataset="cpi", label="Tomato", area=area,
                measure="index", unit="index_point", base_year="2024", population="Combined",
            )
            binding = NativeBinding(
                "cpi", series.id, "capture:cpi", {
                    "dataset": "cpi", "area": {"level": "state_or_ut", "path": ["India", "Kerala"]},
                }, "descriptor:cpi",
            )
            candidate = SimpleNamespace(id="investigation:cpi", left=binding, right=binding)
            catalogue = SimpleNamespace(coverage=lambda _series: SimpleNamespace(
                start="2020-01", end="2026-10",
            ))
            plan = {"id": "mad-plan:test", "status": "frozen", "profile_id": "robust_monthly_mad_v1"}
            outcome = {"plan_id": plan["id"], "status": "blocked", "observation_receipt": [{"period": "2020-01"}]}
            replay = {"status": "verified", "fully_verified": True}
            coordinator = DiscoveryCoordinator(path=path, catalogue=catalogue)
            with patch("src.axiom.semantic_projection.resolve_binding", return_value=series), \
                    patch("src.axiom.discovery_workflow.freeze_mad_plan", return_value=plan), \
                    patch("src.axiom.discovery_workflow.execute_mad_plan", return_value=outcome), \
                    patch("src.axiom.discovery_workflow.replay_mad_plan", return_value=replay):
                result = coordinator._run_anomaly_diagnostic(
                    "run:diagnostic", candidate, [candidate], {},
                )
            self.assertTrue(result["fully_verified"])
            with reader(path) as db:
                events = db.execute(
                    "SELECT kind,payload FROM run_event WHERE run_id='run:diagnostic' ORDER BY sequence",
                ).fetchall()
            self.assertEqual([row["kind"] for row in events], [
                "diagnostic_execution_receipt", "abnormal_movement_diagnostic",
            ])
            receipt = json.loads(events[0]["payload"])
            self.assertEqual(receipt["plan"], plan)
            self.assertEqual(receipt["outcome"], outcome)
            self.assertTrue(receipt["replay"]["fully_verified"])


class SemanticDecisionTests(unittest.TestCase):
    def test_natural_language_geography_resolves_state_suffix_but_keeps_nested_ambiguity(self):
        kerala = ("state_or_ut", "India", "Kerala")
        market = ("market_centre", "India", "Kerala", "Kochi", "Kochi")
        national = ("national", "India")
        self.assertEqual(_scope_mentioned("Compare tomato movement in Kerala", (kerala, national)),
                         (kerala,))
        self.assertEqual(set(_scope_mentioned("Compare tomato movement in Kerala", (kerala, market))),
                         {kerala, market})

    def test_request_topic_relevance_precedes_history_coverage_and_generic_market_terms(self):
        def binding(dataset, series_id):
            return SimpleNamespace(dataset=dataset, series_id=series_id,
                                   capture_id="capture", descriptor_digest=series_id,
                                   selector={"area": {"level": "state_or_ut",
                                                      "path": ["India", "Kerala"]}})
        relevant = SimpleNamespace(
            status="eligible", profile_id="cpi_des_price_change_short_v1",
            qualification={"common_period_count": 22},
            selection_lineage={"frontier_rank": 10},
            left=binding("cpi", "tomato-cpi"), right=binding("kerala_des", "tomato-des"),
        )
        broader = SimpleNamespace(
            status="eligible", profile_id="monthly_percent_change_lags_v1",
            qualification={"common_period_count": 31},
            selection_lineage={"frontier_rank": 0},
            left=binding("kerala_des", "rice-a"), right=binding("kerala_des", "rice-b"),
        )
        self.assertLess(_rank_metadata(relevant, None), _rank_metadata(broader, None))
        self.assertEqual(frontier_query(
            "Compare tomato CPI and market prices in Kerala", geography_names=("Kerala",)),
            "tomato")
        self.assertEqual(frontier_query(
            "How did onion CPI move in Tamil Nadu?", geography_names=("Tamil Nadu",)),
            "onion")

    def test_short_profile_magnitude_collapse_is_ranked_as_unstable(self):
        left = SimpleNamespace(dataset="cpi", capture_id="cpi-capture", selector={"measure": "index", "base_year": "2024"})
        right = SimpleNamespace(dataset="kerala_des", capture_id="des-capture", selector={"measure": "price", "base_year": "not_applicable"})
        candidate = SimpleNamespace(
            id="investigation:test", profile_id="cpi_des_price_change_short_v1",
            left=left, right=right, qualification={"common_period_count": 22},
        )
        outcome = {"lag_results": [{"lag_months": 0, "status": "computed",
                                    "pearson": .26, "usable_paired_changes": 21}],
                   "sensitivity": {"pearson": .03}, "coverage": {"aligned_periods": 22},
                   "interpretation_limits": ()}
        replay = {"fully_verified": True, "status": "verified"}
        row = _classify_outcome(candidate, outcome, replay, None)
        self.assertEqual(row["stability"], "sensitivity_magnitude_instability")
        self.assertGreater(row["ranking_key"][3], 0)

    def test_discovery_ui_labels_live_recorded_and_fixture_origins(self):
        registry = SimpleNamespace(namespace="test")
        base = {"run_id": "run:test", "status": "partial",
                "final_disposition": "no_validated_model_hypothesis",
                "scope": ("state_or_ut", "India", "Kerala"), "coverage": {},
                "results": (), "model_calls": 0, "initial_hypothesis": None}
        for kind, reused, expected in (
            ("live_local_pinned_sources", False,
             "LIVE · local execution over pinned source captures"),
            ("live_local_pinned_sources", True,
             "RECORDED · saved result reused; origin: LIVE · local execution over pinned source captures"),
            ("fixture_catalogue", False, "FIXTURE · execution over an injected catalogue"),
        ):
            state = {"preview": None, "result": {**base, "execution_kind": kind,
                                                     "execution_reused": reused}}
            rendered = local_ui_page("/discovery", {}, registry, state)
            self.assertIn(expected, rendered)

    def test_execution_reservation_is_atomic_and_single_use(self):
        with TemporaryDirectory() as temporary:
            path = Path(temporary) / "semantic.sqlite"
            with writer(path) as db:
                db.execute("INSERT INTO projection VALUES (?,?,?,?,?,?,?,?)",
                           ("projection:test", 1, now(), "digest", "[]", 0, 0, "[]"))
            save_run("run:test", "projection:test", "focused", {}, {}, path)
            finish_run("run:test", "preview_ready", "metadata preview", path)
            limits = {"full_pair_limit": 12, "lag_cell_limit": 36}
            self.assertTrue(reserve_discovery_execution("run:test", ("state_or_ut", "India", "Kerala"),
                                                        limits, path))
            self.assertFalse(reserve_discovery_execution("run:test", ("state_or_ut", "India", "Kerala"),
                                                         limits, path))
            with reader(path) as db:
                status = db.execute("SELECT status FROM semantic_run WHERE id='run:test'").fetchone()[0]
                events = db.execute("SELECT kind FROM run_event WHERE run_id='run:test' ORDER BY sequence").fetchall()
            self.assertEqual(status, "executing")
            self.assertEqual([row[0] for row in events], ["scope_confirmed", "execution_started"])

    def test_inference_ledger_enforces_global_call_and_generated_token_ceilings(self):
        with TemporaryDirectory() as temporary:
            path = Path(temporary) / "runtime.jsonl"
            for ordinal in range(1, 11):
                actual, status = reserve_runtime_call(
                    path, run_id=f"run:{ordinal}", action="hypothesis",
                    model="local-model", output_tokens=768,
                    prompt_sha256=sha256(str(ordinal).encode()).hexdigest(),
                )
                self.assertEqual((actual, status), (ordinal, "reserved"))
            self.assertEqual(reserve_runtime_call(
                path, run_id="run:11", action="hypothesis", model="local-model",
                output_tokens=1, prompt_sha256=sha256(b"11").hexdigest(),
            ), (None, "ten_call_ceiling_reached"))

    def test_action_contracts_are_compact_and_handles_are_exact(self):
        handles = {"candidates": ("C0",), "terms": ("T0", "T1"),
                   "evidence": ("E0", "E1"), "bindings": ("B0", "B1")}
        schema = decision_schema("selection", handles)
        self.assertEqual(schema["required"], ["choice", "reason", "test_question"])
        decision = {"choice": "C0", "reason": "Coverage is adequate.", "test_question": "Compare changes."}
        self.assertEqual(parse_decision(json.dumps(decision), "selection", handles), decision)
        decision["choice"] = "C9"
        with self.assertRaises(ValueError):
            parse_decision(json.dumps(decision), "selection", handles)

    def test_hypothesis_abstention_uses_its_compact_decision_branch(self):
        handles = {"candidates": ("C0",), "terms": (), "evidence": (),
                   "bindings": ("B0", "B1")}
        decision = {"status": "abstain", "reason": "The available packet cannot distinguish a mechanism.",
                    "evidence_handles": []}
        schema = decision_schema("hypothesis", handles)
        self.assertEqual(len(schema["oneOf"]), 3)
        self.assertEqual(parse_decision(json.dumps(decision), "hypothesis", handles), decision)
        blocked = {"status": "blocked", "left_binding": "B0", "right_binding": "B1",
                   "statement": "Transport exposure is unbound.", "evidence_handles": []}
        self.assertEqual(parse_decision(json.dumps(blocked), "hypothesis", handles), blocked)

    def test_mechanism_guard_rejects_scope_replacement_but_preserves_unbound_followup(self):
        hypothesis = {
            "left_binding": "B0", "right_binding": "B1",
            "variables": [{"name": "PDS policy exposure", "role": "mechanism_construct",
                           "binding_state": "unbound", "binding_handle": None,
                           "qualified_candidate": None}],
        }
        accepted = enforce_mechanism_scope(hypothesis, selected_bindings=("B0", "B1"))
        self.assertEqual(accepted["status"], "accepted")
        self.assertEqual(accepted["unbound_followups"], ("PDS policy exposure",))
        hypothesis["right_binding"] = "CPI-policy"
        self.assertEqual(enforce_mechanism_scope(
            hypothesis, selected_bindings=("B0", "B1"))["status"], "rejected")

    def test_mechanism_variable_binding_states_cannot_contradict_their_handles(self):
        handles = {"candidates": ("C0",), "terms": (), "evidence": (),
                   "bindings": ("B0", "B1")}
        def decision(variable):
            return {"status": "proposed", "left_binding": "B0", "right_binding": "B1",
                    "statement": "The exact selected series may co-move.", "direction": "either",
                    "mechanism_hypothesis": "A shared market exposure may affect both series.",
                    "rival_explanation": "A seasonal shock may affect both series.",
                    "discriminating_observable": "A qualified same-scope control series.",
                    "variables": [variable], "evidence_handles": [], "domain_prior": ""}
        selected = {"name": "CPI Tomato", "role": "selected_operand",
                    "binding_state": "bound_selected", "binding_handle": "B0",
                    "qualified_candidate": None}
        self.assertEqual(parse_decision(json.dumps(decision(selected)), "hypothesis", handles),
                         decision(selected))
        unbound = {"name": "market supply", "role": "mechanism_construct",
                   "binding_state": "unbound", "binding_handle": None,
                   "qualified_candidate": None}
        self.assertEqual(parse_decision(json.dumps(decision(unbound)), "hypothesis", handles),
                         decision(unbound))
        contradictory = {**unbound, "binding_handle": "B0"}
        with self.assertRaisesRegex(ValueError, "unbound mechanism variable"):
            parse_decision(json.dumps(decision(contradictory)), "hypothesis", handles)
        qualified = {"name": "Kerala rainfall", "role": "followup_variable",
                     "binding_state": "separately_qualified", "binding_handle": None,
                     "qualified_candidate": "C0"}
        self.assertEqual(parse_decision(json.dumps(decision(qualified)), "hypothesis", handles),
                         decision(qualified))

    def test_malformed_nested_decisions_fail_as_contract_errors(self):
        handles = {"candidates": ("C0",), "terms": (), "evidence": (),
                   "bindings": ("B0", "B1")}
        decision = {"status": "proposed", "left_binding": "B0", "right_binding": "B1",
                    "statement": "Both series vary together.", "direction": "positive",
                    "mechanism_hypothesis": "A shared seasonal exposure may affect both.",
                    "rival_explanation": "A common macro shock may explain it.",
                    "discriminating_observable": "A same-scope noncomponent control.",
                    "variables": [{"name": "driver", "role": ["bad"], "binding_state": "unbound",
                                   "binding_handle": None, "qualified_candidate": None}],
                    "evidence_handles": [], "domain_prior": ""}
        with self.assertRaises(ValueError):
            parse_decision(json.dumps(decision), "hypothesis", handles)

    def test_critic_and_refinement_cite_statistical_receipt_handles(self):
        handles = {"candidates": ("C0",), "terms": (), "evidence": (),
                   "bindings": (), "receipts": ("R0",)}
        critic = {"verdict": "overstated", "finding": "The initial result is retrospective.",
                  "requested_action": "test_rival", "evidence_query": "",
                  "rival_candidate": "C0", "evidence_handles": [], "receipt_handles": ["R0"]}
        self.assertEqual(parse_decision(json.dumps(critic), "critic", handles), critic)
        critic["receipt_handles"] = ["R9"]
        with self.assertRaises(ValueError):
            parse_decision(json.dumps(critic), "critic", handles)

    def test_refinement_waits_for_new_applicable_evidence(self):
        with TemporaryDirectory() as temporary:
            path = Path(temporary) / "semantic.sqlite"
            with writer(path) as db:
                db.execute("INSERT INTO projection VALUES (?,?,?,?,?,?,?,?)",
                           ("projection:test", 1, now(), "digest", "[]", 0, 0, "[]"))
            save_run("run:refine", "projection:test", "focused", {}, {}, path)
            coordinator = DiscoveryCoordinator(path=path, catalogue=object())
            parent_id = "hypothesis:parent"
            parent = {"id": parent_id, "statement": "The selected movements may be associated."}
            save_investigation_hypothesis(
                parent, run_id="run:refine", projection_id="projection:test", path=path,
            )
            coordinator._hypothesis_ids["run:refine"] = parent_id
            selected = SimpleNamespace(id="investigation:selected", projection_id="projection:test")
            stale_or_irrelevant = [{"handle": "D0", "applicability": {"status": "context_only"}}]
            with patch.object(coordinator, "_call_action") as call:
                result = coordinator._refine(
                    "run:refine", selected, parent, {"finding": "Need evidence."},
                    stale_or_irrelevant, {}, object(),
                )
            self.assertEqual(result["status"], "not_assessed")
            self.assertEqual(result["disposition"], "unresolved")
            call.assert_not_called()
            self.assertEqual(coordinator._hypothesis_ids["run:refine"], parent_id)

    def test_verified_rival_receipt_can_create_a_versioned_refinement(self):
        with TemporaryDirectory() as temporary:
            path = Path(temporary) / "semantic.sqlite"
            with writer(path) as db:
                db.execute("INSERT INTO projection VALUES (?,?,?,?,?,?,?,?)",
                           ("projection:test", 1, now(), "digest", "[]", 0, 0, "[]"))
            save_run("run:rival", "projection:test", "focused", {}, {}, path)
            coordinator = DiscoveryCoordinator(path=path, catalogue=object())
            parent_id = "hypothesis:parent"
            parent = {"id": parent_id, "statement": "The selected movements may be associated."}
            save_investigation_hypothesis(
                parent, run_id="run:rival", projection_id="projection:test", path=path,
            )
            coordinator._hypothesis_ids["run:rival"] = parent_id
            selected = SimpleNamespace(id="investigation:selected", projection_id="projection:test")
            rival = SimpleNamespace(id="investigation:rival")
            rival_result = {"candidate": rival, "summary": {"verified": True, "pearson": -0.42},
                            "replay": {"status": "verified"}}
            decision = {"disposition": "test_rival", "statement": "Keep both explanations open.",
                        "mechanism_hypothesis": "The rival pattern remains plausible.",
                        "evidence_handles": [], "receipt_handles": ["R0"],
                        "new_evidence_effect": "The independent replay disagrees in direction.",
                        "reason": "The new result is not decisive."}
            with patch.object(coordinator, "_selected_context",
                              return_value={"term_handles": (), "evidence_handles": ()}), \
                    patch.object(coordinator, "_preview_scope", return_value=("state_or_ut", "India", "Kerala")), \
                    patch.object(coordinator, "_call_action", return_value=decision) as call:
                result = coordinator._refine(
                    "run:rival", selected, parent, {"finding": "Test the rival."},
                    [rival_result], {"investigation:selected": "C0",
                                     "investigation:rival": "C1"}, object(),
                )
            self.assertEqual(result["disposition"], "test_rival")
            self.assertEqual(result["receipt_handles"], ["R0"])
            packet = call.call_args.args[3]
            self.assertEqual(packet["new_evidence"][0]["kind"], "independently_replayed_rival_result")
            with reader(path) as db:
                versions = db.execute(
                    "SELECT version,predecessor,status,payload FROM investigation_hypothesis "
                    "WHERE run_id='run:rival' ORDER BY version",
                ).fetchall()
            self.assertEqual([row["version"] for row in versions], [1, 2])
            self.assertEqual(versions[1]["predecessor"], parent_id)
            self.assertEqual(json.loads(versions[1]["payload"])["receipt_handles"], ["R0"])

    def test_ollama_discovery_configuration_and_live_action_telemetry_gate(self):
        self.assertFalse(local_discovery_provider("qwen3:8b-q4_K_M").think)
        self.assertIsNone(local_discovery_provider("qwen2.5:7b-instruct-q4_K_M").think)

        class FakeProvider:
            model = "qwen3:8b-q4_K_M"
            def __init__(self, output_tokens):
                self.output_tokens = output_tokens
                self.budget = None
            def with_output_budget(self, budget):
                self.budget = budget
                return self
            def propose(self, _prompt, _schema):
                response = json.dumps({"choice": "C0", "reason": "Exact scope is qualified.",
                                       "test_question": "Compare the two movements."})
                return ModelCall(response, 1200, self.output_tokens, .1, 0,
                                 finish_reason="stop", done=True, model_identity=self.model,
                                 requested_output_tokens=self.budget, requested_context_tokens=8192,
                                 requested_thinking=False)

        with TemporaryDirectory() as temporary, \
                patch("src.axiom.discovery_workflow.append_event"), \
                patch.object(DiscoveryCoordinator, "_append_runtime"):
            ledger = Path(temporary) / "runtime.jsonl"
            accepted = DiscoveryCoordinator(runtime_ledger=ledger)
            self.assertEqual(accepted._call_action("run:test", FakeProvider(300), "selection", {},
                                                   {"candidates": ("C0",)})["choice"], "C0")
            rejected = DiscoveryCoordinator(runtime_ledger=ledger)
            self.assertIsNone(rejected._call_action("run:test", FakeProvider(327), "selection", {},
                                                    {"candidates": ("C0",)}))
            self.assertTrue(rejected._model_failed)

    def test_evidence_applicability_checks_exact_item_scope_and_numeric_role(self):
        card = {"evidence_id": "doc:1", "source": "captured/kerala.pdf",
                "locator": "page:4", "authority": "captured_official_source",
                "capture_integrity": {"verified": True},
                "excerpt": "Kerala tomato market quotations are reported in kilograms."}
        applicable = evidence_applicability(
            card, required_terms=("Tomato",), required_scopes=("Kerala",),
            role="mechanism_context",
        )
        self.assertEqual(applicable["status"], "applicable")
        numeric = evidence_applicability(
            card, required_terms=("Tomato",), required_scopes=("Kerala",),
            role="numeric_outcome",
        )
        self.assertEqual(numeric["status"], "context_only")
        wrong_scope = evidence_applicability(
            card, required_terms=("Tomato",), required_scopes=("Tamil Nadu",),
            role="mechanism_context",
        )
        self.assertEqual(wrong_scope["status"], "inapplicable")

    def test_annual_agriculture_is_context_only_for_monthly_mechanism(self):
        card = {"evidence_id": "doc:agriculture", "source":
                "research/phase9a/samples/kerala_agricultural_statistics_2024-25.pdf",
                "extraction_path": "research/phase9a/derived/kerala_agri_2024-25.txt",
                "locator": "page:174", "authority": "captured_official_source",
                "capture_integrity": {"verified": True},
                "excerpt": "Tomato production Kerala crop year 2024-25."}
        mechanism = evidence_applicability(
            card, required_terms=("Tomato",), required_scopes=("Kerala",),
            role="mechanism_context",
        )
        self.assertEqual(mechanism["status"], "context_only")
        annual = evidence_applicability(
            card, required_terms=("Tomato",), required_scopes=("Kerala",),
            role="annual_agriculture_context",
        )
        self.assertEqual(annual["status"], "context_only")

    def test_existing_published_concept_is_a_valid_draft_claim_endpoint(self):
        class Reader:
            def __enter__(self):
                return self
            def __exit__(self, *_args):
                return False
            def execute(self, query, parameters):
                self.query, self.parameters = query, parameters
                return self
            def fetchone(self):
                return (1,)
        tools = object.__new__(SemanticTools)
        tools.projection_id, tools.run_id, tools.path = "projection:test", "run:test", "store:test"
        with patch("src.axiom.semantic_tools.lookup_term", return_value=None), \
                patch("src.axiom.semantic_store.concepts_for_run", return_value=()), \
                patch("src.axiom.semantic_tools.reader", return_value=Reader()):
            tools._validate_endpoint("concept:published")

    def test_derived_document_match_hashes_original_source_and_extraction_separately(self):
        from src.axiom.semantic_documents import _corpus_pages
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "source.html"
            extraction = root / "extracted.txt"
            source.write_text("<main>Original publisher capture</main>", encoding="utf-8")
            extraction.write_text("Captured text with a page-local tomato passage.", encoding="utf-8")
            source_stat, extraction_stat = source.stat(), extraction.stat()
            state = ((str(extraction), str(source), extraction_stat.st_size,
                      extraction_stat.st_mtime_ns, source_stat.st_size, source_stat.st_mtime_ns),)
            _corpus_pages.cache_clear()
            rows = _corpus_pages(state)
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0][2], sha256(source.read_bytes()).hexdigest())
            self.assertEqual(rows[0][3], sha256(extraction.read_text(encoding="utf-8").encode()).hexdigest())
            _corpus_pages.cache_clear()

    def test_execution_caps_and_history_cache_are_explicit(self):
        with self.assertRaises(Exception):
            WorkflowLimits(descriptor_pairs=25)
        from src.axiom.economic_catalogue import CachedMonthlyHistory
        class Counter:
            def __init__(self):
                self.calls = 0
            def history(self, series, **kwargs):
                self.calls += 1
                return tuple(SimpleNamespace(period=period) for period in _periods("2024-01", 22))
        base = Counter()
        cache = CachedMonthlyHistory(base)
        series = SimpleNamespace(frequency="monthly", dataset="cpi", id="one")
        cache.history(series, start="2024-01", end="2024-12", capture="capture", limit=20)
        cache.history(series, start="2024-06", end="2025-02", capture="capture", limit=20)
        self.assertEqual(base.calls, 1)
        self.assertEqual(cache.loads, 1)


if __name__ == "__main__":
    unittest.main()
