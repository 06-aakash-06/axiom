"""Focused contracts for bounded catalogue-wide discovery."""
import json
import unittest
from unittest.mock import patch

from src.axiom.data import QueryError
from src.axiom.discovery_statistics import PROFILES
from src.axiom.discovery_workflow import (
    DiscoveryCoordinator, _scope_from_question, frontier_query,
)
from src.axiom.semantic_discovery import _round_robin_groups, discover_survey
from src.axiom.semantic_frontier import _catalogue_seed_pool, _diverse_order
from src.axiom.survey_selection import (
    DeterministicSurveyComparator, FollowupSelection,
    FollowupSelectionDecision, FollowupSelectionRequest,
    SurveySelectionCandidate,
)


QUESTION = "Explore Kerala's economy and identify interesting relationships worth investigating."


def _term(term_id, dataset, label, code):
    return {
        "id": term_id, "dataset": dataset, "label": label, "code": code,
        "attributes": {
            "taxonomy_level": json.dumps("item"),
            "measurements": json.dumps(["price"]),
            "units": json.dumps(["INR/kg"]),
            "geography_levels": json.dumps(["state_or_ut"]),
        },
    }


def _selection_candidate(candidate_id, *, source_pair, classification=None,
                         stability=None, support=30, profile_id=None):
    profile_id = profile_id or next(
        item.id for item in PROFILES.values() if len(item.lags) > 0
    )
    return SurveySelectionCandidate(
        candidate_id=candidate_id, source_pair=source_pair,
        geography_pair=("state_or_ut/India/Kerala",),
        product_family=(candidate_id, "other"), profile_id=profile_id,
        common_period_count=support, eligible=True,
        classification=classification, stability=stability,
        replay_verified=True,
    )


class CatalogueDiscoveryContractTests(unittest.TestCase):
    def test_commodity_free_question_resolves_scope_without_lexical_query(self):
        geographies = ("Kerala", "India")
        self.assertEqual(frontier_query(QUESTION, geography_names=geographies), "")
        self.assertEqual(_scope_from_question(QUESTION, geographies),
                         ("state_or_ut", "India", "Kerala"))

    def test_topic_survey_accepts_absent_catalogue_frame_summary(self):
        class Graph:
            def graph_version(self):
                return None

        page = {
            "offset": 0, "next_offset": None, "candidate_count": 0,
            "source_counts": {}, "terms": (), "unvisited_opportunities": 0,
            "selection_policy": "fixture", "catalogue_frame": None,
            "catalogue_frame_unvisited": None,
            "catalogue_candidate_frame_terms": (),
        }
        with (
            patch("src.axiom.semantic_discovery.latest_projection",
                  return_value={"id": "projection:test"}),
            patch("src.axiom.semantic_discovery.EconomicCatalogue", return_value=object()),
            patch("src.axiom.semantic_discovery.NativeSemanticGraph",
                  side_effect=lambda *_args, **_kwargs: Graph()),
            patch("src.axiom.semantic_discovery.search_frontier", return_value=page),
            patch("src.axiom.semantic_discovery.save_run"),
            patch("src.axiom.semantic_discovery.append_event"),
            patch("src.axiom.semantic_discovery.finish_run"),
        ):
            result = discover_survey(
                "tomato", projection_id="projection:test", pages=1, finish=False,
            )

        self.assertEqual(result["survey_kind"], "topic_scoped")
        self.assertEqual(result["catalogue_term_count"], 0)
        self.assertEqual(result["seed_frame_term_count"], 0)
        self.assertEqual(result["unvisited_catalogue_terms"], 0)

    def test_catalogue_frame_is_deterministic_bounded_and_preserves_native_terms(self):
        rows = (
            _term("cpi-cabbage", "cpi", "Cabbage", "C01"),
            _term("cpi-rice", "cpi", "Rice", "C02"),
            _term("cpi-onion", "cpi", "Onion", "C03"),
            _term("des-cabbage", "kerala_des", "Cabbage (Kg.)", "D01"),
            _term("des-mustard", "kerala_des", "Mustard (Kg.)", "D02"),
            _term("des-tomato", "kerala_des", "Tomato (Kg.)", "D03"),
        )
        with patch("src.axiom.semantic_frontier.projection_terms", return_value=rows):
            first, summary = _catalogue_seed_pool("projection:test", per_source_limit=2)
            second, repeated_summary = _catalogue_seed_pool("projection:test", per_source_limit=2)

        self.assertEqual([term["id"] for term in first], [term["id"] for term in second])
        self.assertEqual(summary, repeated_summary)
        self.assertEqual(summary["catalogue_term_count"], 6)
        self.assertEqual(summary["frame_term_count"], 4)
        self.assertEqual(summary["unvisited_outside_frame"], 2)
        self.assertEqual(summary["catalogue_counts_by_source"], {"cpi": 3, "kerala_des": 3})
        self.assertEqual(summary["frame_counts_by_source"], {"cpi": 2, "kerala_des": 2})
        self.assertGreaterEqual({term["id"] for term in first}, {"cpi-cabbage", "des-cabbage"})
        self.assertEqual(len({term["dataset"] for term in first}), 2)

    def test_deterministic_selector_respects_lag_budget_and_selects_unique_candidates(self):
        candidates = tuple(
            _selection_candidate(f"candidate-{index}", source_pair=(f"source-{index}", "cpi"))
            for index in range(4)
        )
        cost = candidates[0].lag_cell_cost
        request = FollowupSelectionRequest(
            phase="initial", candidates=candidates, previously_selected=(),
            selection_limit=4, lag_cells_remaining=cost * 2,
        )
        decision = DeterministicSurveyComparator().select(request)
        self.assertEqual(decision.strategy, "deterministic_comparator")
        self.assertEqual(len(decision.selections), 2)
        self.assertEqual(len({item.candidate_id for item in decision.selections}), 2)
        self.assertIn("coefficient magnitude is not a selection input",
                      decision.selections[0].rationale)

    def test_followup_selector_prefers_underrepresented_sign_and_stability_outcomes(self):
        profile_id = next(item.id for item in PROFILES.values() if len(item.lags) > 0)
        previously_selected = SurveySelectionCandidate(
            candidate_id="prior", source_pair=("cpi", "cpi"),
            geography_pair=("state_or_ut/India/Kerala",),
            product_family=("prior-a", "prior-b"), profile_id=profile_id,
            common_period_count=30, eligible=True,
            classification="weak_positive", stability="unstable",
            replay_verified=True,
        )
        candidates = tuple(SurveySelectionCandidate(
            candidate_id=name, source_pair=("cpi", "cpi"),
            geography_pair=("state_or_ut/India/Kerala",),
            product_family=("same", "product"), profile_id=profile_id,
            common_period_count=30, eligible=True,
            classification=classification, stability=stability,
            replay_verified=True,
        ) for name, classification, stability in (
            ("new-outcomes", "weak_negative", "stable"),
            ("repeated-outcomes", "weak_positive", "unstable"),
        ))
        request = FollowupSelectionRequest(
            phase="after_initial_screen", candidates=candidates,
            previously_selected=(previously_selected,), selection_limit=1,
            lag_cells_remaining=candidates[0].lag_cell_cost,
        )
        decision = DeterministicSurveyComparator().select(request)
        self.assertEqual(decision.selections[0].candidate_id, "new-outcomes")

    def test_tie_break_is_stable_across_run_scoped_candidate_ids(self):
        comparator = DeterministicSurveyComparator()

        def select(run_prefix):
            candidates = tuple(SurveySelectionCandidate(
                candidate_id=f"{run_prefix}:{series}", source_pair=("cpi", "cpi"),
                geography_pair=("state_or_ut/India/Kerala",),
                product_family=("same", "pair"),
                profile_id="monthly_index_change_short_v1",
                common_period_count=21, eligible=True,
                stable_native_key=("cpi", series, "capture", "descriptor"),
            ) for series in ("series-a", "series-z"))
            request = FollowupSelectionRequest(
                phase="initial", candidates=tuple(reversed(candidates)),
                previously_selected=(), selection_limit=1, lag_cells_remaining=2,
            )
            decision = comparator.select(request)
            chosen = next(item for item in candidates
                          if item.candidate_id == decision.selections[0].candidate_id)
            return chosen.stable_native_key

        self.assertEqual(select("run-one"), select("run-two"))

    def test_selection_hook_contract_rejects_unexposed_candidate_ids(self):
        exposed = _selection_candidate("shown", source_pair=("cpi", "wpi"))
        request = FollowupSelectionRequest(
            phase="initial", candidates=(exposed,), previously_selected=(),
            selection_limit=1, lag_cells_remaining=exposed.lag_cell_cost,
        )
        forged = FollowupSelectionDecision(
            "deterministic_comparator", (FollowupSelection("not-shown", "test"),),
        )
        with self.assertRaisesRegex(QueryError, "exposed candidate"):
            DiscoveryCoordinator._validate_survey_selection(forged, request)

    def test_frontier_order_obeys_source_and_native_product_limits(self):
        terms = (
            {"id": "cpi-a", "dataset": "cpi", "label": "Rice", "rank": 0},
            {"id": "cpi-a2", "dataset": "cpi", "label": "Rice (Urban)", "rank": 0},
            {"id": "cpi-b", "dataset": "cpi", "label": "Wheat", "rank": 0},
            {"id": "wpi-a", "dataset": "wpi", "label": "Rice", "rank": 0},
            {"id": "wpi-b", "dataset": "wpi", "label": "Wheat", "rank": 0},
        )
        opportunities = {
            term["id"]: {
                "exact_native_label_cross_source_candidates": 1,
                "exact_native_label_cross_source_pairs": 1,
                "cross_source_term_pairs": 1,
                "compatible_term_pairs": 1,
                "geography_measurement_profile_strata": 1,
                "longest_common_months": 36,
            }
            for term in terms
        }
        pages = _diverse_order(
            terms, opportunities, page_size=4, source_limit=2, product_limit=1,
        )
        self.assertEqual(len(pages[0]), 4)
        self.assertEqual(len({term["dataset"] for term in pages[0]}), 2)
        self.assertEqual(len({
            (term["dataset"], term["label"].split(" (")[0].casefold())
            for term in pages[0]
        }), 4)

    def test_pair_attempt_round_robin_reserves_room_for_other_source_pairs(self):
        groups = {
            (("cpi", "cpi"), ("geo",), ("coconut oil", "glassware"), "monthly_percent_change_lags_v1"):
                [{"pair": "cpi-a"}],
            (("cpi", "cpi"), ("geo",), ("litchi", "mango"), "monthly_percent_change_lags_v1"):
                [{"pair": "cpi-b"}],
            (("cpi", "kerala_des"), ("geo",), ("tomato",), "cpi_des_price_change_short_v1"):
                [{"pair": "cross-source"}],
            (("kerala_des", "kerala_des"), ("geo",), ("mustard", "tomato"), "monthly_percent_change_lags_v1"):
                [{"pair": "des-a"}],
        }
        established_order = _round_robin_groups(groups, 3)
        self.assertEqual([item["pair"] for item in established_order],
                         ["cpi-a", "cpi-b", "cross-source"])
        catalogue_order = _round_robin_groups(groups, 3, catalogue_wide=True)
        self.assertEqual([item["pair"] for item in catalogue_order],
                         ["cross-source", "cpi-a", "des-a"])
