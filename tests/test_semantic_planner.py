"""Synthetic Stream A planner tests. No benchmark answers or observation values are used."""
from types import SimpleNamespace
from dataclasses import replace
import json
import os
from unittest.mock import patch

import pytest

from src.axiom.analytical_contracts import (
    Budget,
    CategoryRef,
    Clarification,
    HierarchyCountParams,
    HybridParams,
    Measure,
    Operation,
    PlanV1,
    Proposal,
    QuarterlyYoyParams,
    RankParams,
    Sector,
    ThresholdParams,
    WeightedBasketParams,
)
from src.axiom.semantic_catalogue import CategoryNode, SemanticCatalogue
from src.axiom.groq_provider import GroqCloudProvider, MODEL_ID, build_request_body
from src.axiom.semantic_planner import SemanticPlanner, proposal_schema
from src.axiom.semantic_providers import local_ollama_provider, recommended_groq_provider
from scripts.evaluate_stream_a_local_models import probes


def synthetic_catalogue(*, periods=None, captures=("cpi-snapshot:synthetic",)):
    nodes = (
        CategoryNode(CategoryRef("GENERAL", "general"), "General", None),
        CategoryNode(CategoryRef("F", "division"), "Food and beverages", "GENERAL"),
        CategoryNode(CategoryRef("FV", "group"), "Fruit and vegetables", "F"),
        CategoryNode(CategoryRef("TOM", "item"), "Fresh tomatoes", "FV"),
        CategoryNode(CategoryRef("ON", "item"), "Fresh onions", "FV"),
        CategoryNode(CategoryRef("DA", "group"), "Dairy products", "F"),
        CategoryNode(CategoryRef("MILK", "item"), "Fresh milk", "DA"),
        CategoryNode(CategoryRef("H", "division"), "Housing and utilities", "GENERAL"),
        CategoryNode(CategoryRef("R", "group"), "Rent", "H"),
        CategoryNode(CategoryRef("RENT", "item"), "Actual rent", "R"),
        CategoryNode(CategoryRef("04", "division"), "Fuel and light", "GENERAL"),
        CategoryNode(CategoryRef("EL", "group"), "Electricity", "04"),
        CategoryNode(CategoryRef("ELEC", "item"), "Electricity charge", "EL"),
        CategoryNode(CategoryRef("LEGACY", "group"), "Fuel and light legacy", "04"),
    )
    if periods is None:
        periods = tuple(f"{year:04d}-{month:02d}" for year in (2024, 2025) for month in range(1, 13)) + tuple(
            f"2026-{month:02d}" for month in range(1, 11)
        )
    return SemanticCatalogue(
        geographies=("All India", "Kerala", "Tamil Nadu"),
        sectors=("Rural", "Urban", "Combined"),
        categories=nodes,
        periods=tuple(periods),
        captures=tuple(captures),
    )


def payload(
    question,
    *,
    operation="retrieve",
    categories=(),
    geographies=(),
    ambiguities=(),
    extra=None,
):
    result = {
        "operation": operation,
        "concepts": ([{"kind": "category", "phrase": phrase} for phrase in categories]
                     + [{"kind": "geography", "phrase": phrase} for phrase in geographies]),
        "ambiguities": list(ambiguities),
    }
    if extra:
        result.update(extra)
    return result


class FakeProvider:
    def __init__(self, *responses):
        self.responses = list(responses)
        self.prompts = []
        self.schemas = []

    def propose(self, prompt, schema):
        self.prompts.append(prompt)
        self.schemas.append(schema)
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        raw = item if isinstance(item, str) else json.dumps(item)
        return SimpleNamespace(
            response=raw,
            input_tokens=max(1, len(prompt) // 4),
            output_tokens=max(1, len(raw) // 4),
            elapsed_s=0.012,
            model_identity="synthetic-fake",
            finish_reason="stop",
        )


def direct_proposal(text, *, operation=Operation.RETRIEVE, measure=Measure.PUBLISHED_YOY,
                    periods=(), categories=(), geographies=(), sectors=(), output="CPI request",
                    ambiguities=()):
    return Proposal(
        operation=operation,
        measure=measure,
        scope_text=text,
        period_phrases=tuple(periods),
        candidate_categories=tuple(categories),
        candidate_geographies=tuple(geographies),
        candidate_sectors=tuple(sectors),
        requested_output=output,
        ambiguities=tuple(ambiguities),
    )


def test_model_schema_is_limited_to_operation_concepts_and_ambiguities():
    schema = proposal_schema()
    assert schema["additionalProperties"] is False
    assert set(schema["required"]) == {"operation", "concepts", "ambiguities"}
    assert "scope_text" not in schema["properties"]
    assert "requested_output" not in schema["properties"]
    assert "measure" not in schema["properties"]
    assert "period_phrases" not in schema["properties"]
    assert "candidate_sectors" not in schema["properties"]
    request, _, compiled = build_request_body(
        "Synthetic public CPI request.", schema, stage="explorer", response_mode="strict_schema",
    )
    assert request["response_format"]["type"] == "json_schema"
    assert request["response_format"]["json_schema"]["strict"] is True
    assert compiled["omitted_constraints"] == {}


def test_groq_quota_aware_pacing_waits_for_token_reset_only_when_needed():
    response_body = json.dumps({
        "model": MODEL_ID,
        "choices": [{"message": {"content": json.dumps({
            "operation": "retrieve", "concepts": [], "ambiguities": [],
        })}, "finish_reason": "stop"}],
        "usage": {"prompt_tokens": 20, "completion_tokens": 10},
    }).encode()
    headers = {"x-ratelimit-remaining-tokens": "1", "x-ratelimit-reset-tokens": "12s",
               "x-ratelimit-remaining-requests": "99"}
    with patch.dict(os.environ, {"GROQ_API_KEY": "test-only-key"}), \
            patch("src.axiom.groq_provider.curl_exchange", return_value=(200, headers, response_body)), \
            patch("src.axiom.groq_provider.sleep") as sleep_call, \
            patch("src.axiom.groq_provider._LAST_INFERENCE_FINISHED", None), \
            patch("src.axiom.groq_provider._LAST_RATE_LIMIT_HEADERS", {}):
        provider = GroqCloudProvider(min_interval_seconds=0, quota_aware=True,
                                     fallback_interval_seconds=60)
        provider.propose("Synthetic request.", proposal_schema())
        provider.propose("Synthetic request.", proposal_schema())
    sleep_call.assert_called_once()
    assert 11 < sleep_call.call_args.args[0] <= 12


def test_groq_quota_aware_pacing_skips_fixed_delay_when_reserve_fits():
    response_body = json.dumps({
        "model": MODEL_ID,
        "choices": [{"message": {"content": json.dumps({
            "operation": "retrieve", "concepts": [], "ambiguities": [],
        })}, "finish_reason": "stop"}],
        "usage": {"prompt_tokens": 20, "completion_tokens": 10},
    }).encode()
    headers = {"x-ratelimit-remaining-tokens": "8000", "x-ratelimit-reset-tokens": "0s",
               "x-ratelimit-remaining-requests": "99"}
    with patch.dict(os.environ, {"GROQ_API_KEY": "test-only-key"}), \
            patch("src.axiom.groq_provider.curl_exchange", return_value=(200, headers, response_body)), \
            patch("src.axiom.groq_provider.sleep") as sleep_call, \
            patch("src.axiom.groq_provider._LAST_INFERENCE_FINISHED", None), \
            patch("src.axiom.groq_provider._LAST_RATE_LIMIT_HEADERS", {}):
        provider = GroqCloudProvider(min_interval_seconds=0, quota_aware=True,
                                     fallback_interval_seconds=60)
        provider.propose("Synthetic request.", proposal_schema())
        provider.propose("Synthetic request.", proposal_schema())
    sleep_call.assert_not_called()


def test_quarter_probe_uses_latest_completed_quarter():
    probe = next(item for item in probes("2026-10") if item["id"] == "calendar_quarter_yoy")
    assert "Q3 2026" in probe["question"]


def test_provider_factory_recommends_strict_quota_aware_groq_and_keeps_local_choice():
    groq = recommended_groq_provider()
    assert isinstance(groq, GroqCloudProvider)
    assert groq.model == MODEL_ID
    assert groq.response_mode == "strict_schema"
    assert groq.quota_aware is True
    assert groq.min_interval_seconds == 0
    local = local_ollama_provider("qwen3:8b-q4_K_M")
    assert local.model == "qwen3:8b-q4_K_M"
    assert local.think is False


def test_proposal_is_structured_not_a_question_restatement_and_binds_rank_scope():
    question = "Rank 2 states and union territories by headline inflation for October 2026."
    fake = FakeProvider(payload(
        question,
        operation="rank",
        categories=("headline",),
        geographies=("states",),
    ))
    planner = SemanticPlanner(fake)
    result = planner.propose(question, synthetic_catalogue(), "2026-10", Budget())
    assert result.proposal is not None
    assert result.proposal.operation == Operation.RANK
    assert result.proposal.scope_text == question
    assert result.proposal.requested_output == "ranked CPI results"
    assert result.proposal.measure == Measure.PUBLISHED_YOY
    assert result.proposal.period_phrases == ()
    assert result.proposal.candidate_sectors == ()
    assert result.model_calls == 1
    assert next(t for t in result.trace if t['event'] == 'model_call')['model_identity'] == 'synthetic-fake'
    assert result.trace[-1]["event"] == "proposal_validated"
    assert fake.schemas[0]["additionalProperties"] is False
    assert "catalogue_metadata_only" in fake.prompts[0]

    bound = planner.bind_detailed(result.proposal, synthetic_catalogue())
    assert isinstance(bound.result, PlanV1)
    assert bound.result.operation == Operation.RANK
    assert isinstance(bound.result.parameters, RankParams)
    assert bound.result.parameters.n == 2
    assert bound.result.scope.geographies == ("Kerala", "Tamil Nadu")
    assert bound.result.scope.categories == (CategoryRef("GENERAL", "general"),)
    assert bound.result.measure == Measure.PUBLISHED_YOY
    assert bound.trace[-1]["event"] == "obligations_derived"


def test_rank_honours_spelled_out_count():
    question = "Rank the two states and union territories with the highest headline inflation in October 2026."
    planner = SemanticPlanner(FakeProvider(payload(question, operation="rank")))
    proposal = planner.propose(question, synthetic_catalogue(), "2026-10", Budget())
    bound = planner.bind(proposal.proposal, synthetic_catalogue())
    assert isinstance(bound, PlanV1)
    assert bound.parameters.n == 2


def test_state_only_ranking_does_not_include_union_territories_silently():
    question = "Rank the two states with the highest headline inflation in October 2026."
    planner = SemanticPlanner(FakeProvider(payload(question, operation="rank")))
    proposal = planner.propose(question, synthetic_catalogue(), "2026-10", Budget())
    assert isinstance(planner.bind(proposal.proposal, synthetic_catalogue()), Clarification)


def test_imputation_prior_period_is_not_added_to_current_scope():
    question = "Audit imputation flags for headline in September 2026 and its prior year."
    planner = SemanticPlanner(FakeProvider(payload(question, operation="imputation_audit")))
    proposal = planner.propose(question, synthetic_catalogue(), "2026-10", Budget())
    bound = planner.bind(proposal.proposal, synthetic_catalogue())
    assert isinstance(bound, PlanV1)
    assert bound.scope.periods == ("2026-09",)
    assert bound.parameters.include_prior is True


def test_natural_aliases_bind_to_native_geo_sector_category_and_disclosed_defaults():
    question = "What was village-dweller headline inflation nationwide in October 2026?"
    proposal = direct_proposal(
        question,
        categories=("headline",),
        geographies=("nationwide",),
        sectors=("village-dweller",),
    )
    plan = SemanticPlanner(FakeProvider()).bind(proposal, synthetic_catalogue())
    assert isinstance(plan, PlanV1)
    assert plan.scope.geographies == ("All India",)
    assert plan.scope.sectors == (Sector.RURAL,)
    assert plan.scope.categories == (CategoryRef("GENERAL", "general"),)
    assert "default.sector.combined" not in {item.id for item in plan.conventions}


def test_canonical_native_candidates_are_allowed_when_user_synonyms_support_them():
    question = "What was nationwide village-dweller headline inflation in October 2026?"
    provider = FakeProvider(payload(
        question,
        categories=("GENERAL",),
        geographies=("All India",),
    ))
    result = SemanticPlanner(provider).propose(question, synthetic_catalogue(), "2026-10", Budget())
    assert result.proposal is not None
    bound = SemanticPlanner(FakeProvider()).bind(result.proposal, synthetic_catalogue())
    assert isinstance(bound, PlanV1)
    assert bound.scope.geographies == ("All India",)
    assert bound.scope.sectors == (Sector.RURAL,)
    assert bound.scope.categories == (CategoryRef("GENERAL", "general"),)


def test_dates_geography_sector_category_and_measure_are_bound_from_original_text():
    question = "What was Tamil Nadu urban headline index level in October 2026?"
    provider = FakeProvider(payload(question, operation="retrieve"))
    planner = SemanticPlanner(provider)
    proposed = planner.propose(question, synthetic_catalogue(), "2026-10", Budget())
    assert proposed.proposal is not None
    assert proposed.proposal.period_phrases == ()
    assert proposed.proposal.candidate_geographies == ()
    assert proposed.proposal.candidate_sectors == ()
    plan = planner.bind(proposed.proposal, synthetic_catalogue())
    assert isinstance(plan, PlanV1)
    assert plan.measure == Measure.INDEX
    assert plan.scope.periods == ("2026-10",)
    assert plan.scope.geographies == ("Tamil Nadu",)
    assert plan.scope.sectors == (Sector.URBAN,)
    assert plan.scope.categories == (CategoryRef("GENERAL", "general"),)


def test_threshold_state_universe_is_extracted_without_a_model_geography_candidate():
    question = "List states with headline inflation at least 5.25 percent for October 2026."
    proposal = SemanticPlanner(FakeProvider(payload(
        question, operation="threshold", categories=("headline",),
    ))).propose(question, synthetic_catalogue(), "2026-10", Budget()).proposal
    assert proposal is not None
    assert proposal.candidate_geographies == ()
    result = SemanticPlanner(FakeProvider()).bind(proposal, synthetic_catalogue())
    assert isinstance(result, PlanV1)
    assert result.parameters.value_decimal == "5.25"
    assert set(result.scope.geographies) == {"Kerala", "Tamil Nadu"}


def test_explicit_sector_override_wins_and_is_traced():
    question = "Use Urban rather than Rural for headline inflation in October 2026."
    proposal = direct_proposal(question, categories=("headline",))
    result = SemanticPlanner(FakeProvider()).bind_detailed(proposal, synthetic_catalogue())
    assert isinstance(result.result, PlanV1)
    assert result.result.scope.sectors == (Sector.URBAN,)
    assert not any(item.id == "default.sector.combined" for item in result.result.conventions)


def test_multiple_sectors_without_comparison_clarify():
    question = "What were Rural and Urban headline inflation rates in October 2026?"
    proposal = direct_proposal(question, categories=("headline",))
    result = SemanticPlanner(FakeProvider()).bind(proposal, synthetic_catalogue())
    assert isinstance(result, Clarification)


def test_genuine_model_ambiguity_is_preserved_as_a_clarification():
    question = "Compare Rural or Urban headline inflation in October 2026."
    proposal = direct_proposal(
        question,
        operation=Operation.COMPARE,
        categories=("headline",),
        ambiguities=("Whether to compare both sectors or select one.",),
    )
    result = SemanticPlanner(FakeProvider()).bind_detailed(proposal, synthetic_catalogue())
    assert isinstance(result.result, Clarification)
    assert result.trace[-1]["reason"] == "model_ambiguity"


def test_calendar_quarter_uses_six_matched_months_and_explicit_method():
    question = "Calculate quarterly year-on-year General CPI change for Q2 2026 using quarter-average-index method."
    proposal = direct_proposal(question, operation=Operation.QUARTERLY_YOY,
                               measure=Measure.INDEX, categories=("General",))
    result = SemanticPlanner(FakeProvider()).bind(proposal, synthetic_catalogue())
    assert isinstance(result, PlanV1)
    assert isinstance(result.parameters, QuarterlyYoyParams)
    assert result.parameters.quarters == ("2026-Q2",)
    assert result.parameters.method == "ratio_of_quarter_mean_indices"
    assert result.measure == Measure.INDEX
    assert set(result.scope.periods) == {"2025-04", "2025-05", "2025-06", "2026-04", "2026-05", "2026-06"}


def test_quarter_mean_of_monthly_published_rates_is_a_distinct_method():
    question = "For Q2 2026, calculate the mean of monthly YoY headline rates."
    proposal = direct_proposal(question, operation=Operation.QUARTERLY_YOY, measure=Measure.INDEX,
                               categories=("headline",))
    result = SemanticPlanner(FakeProvider()).bind(proposal, synthetic_catalogue())
    assert isinstance(result, PlanV1)
    assert isinstance(result.parameters, QuarterlyYoyParams)
    assert result.parameters.method == "mean_monthly_yoy"
    assert result.measure == Measure.PUBLISHED_YOY
    assert result.scope.periods == ("2026-04", "2026-05", "2026-06")


def test_threshold_operator_and_decimal_are_derived_from_user_text():
    question = "List states with headline inflation at least 5.25 percent for October 2026."
    proposal = direct_proposal(question, operation=Operation.THRESHOLD, measure=Measure.INDEX,
                               categories=("headline",), geographies=("states",))
    result = SemanticPlanner(FakeProvider()).bind(proposal, synthetic_catalogue())
    assert isinstance(result, PlanV1)
    assert isinstance(result.parameters, ThresholdParams)
    assert result.parameters.operator == "gte"
    assert result.parameters.value_decimal == "5.25"
    assert result.measure == Measure.PUBLISHED_YOY


def test_weighted_non_food_basket_expands_native_items_without_code_prefixes():
    question = "Build a fixed-weight non-food basket for the latest month."
    proposal = direct_proposal(question, operation=Operation.WEIGHTED_BASKET, measure=Measure.PUBLISHED_YOY)
    result = SemanticPlanner(FakeProvider()).bind(proposal, synthetic_catalogue())
    assert isinstance(result, PlanV1)
    assert isinstance(result.parameters, WeightedBasketParams)
    assert set(result.parameters.exclude_codes) == {"TOM", "ON", "MILK"}
    assert set(result.parameters.include_codes) == {"RENT", "ELEC"}
    assert result.parameters.output == "index"
    assert result.scope.categories
    assert "basket.fixed_published_weights" in {item.id for item in result.conventions}


def test_weighted_basket_binds_multiple_exclusions_and_keeps_current_yoy_period():
    question = ('Calculate a fixed-weight basket excluding Food and beverages and Housing and utilities '
                'for year-on-year inflation in September 2026.')
    proposal = direct_proposal(question, operation=Operation.WEIGHTED_BASKET, measure=Measure.INDEX)
    result = SemanticPlanner(FakeProvider()).bind(proposal, synthetic_catalogue())
    assert isinstance(result, PlanV1)
    assert set(result.parameters.exclude_codes) == {'TOM','ON','MILK','RENT'}
    assert result.parameters.output == 'yoy'
    assert result.scope.periods == ('2026-09',)
    assert result.parameters.weight_basis == 'published_workbook_all_india_share_2024'


def test_hierarchy_count_uses_parent_links_and_metadata_measure():
    question = "How many native item codes descend from Food and beverages?"
    proposal = direct_proposal(question, operation=Operation.HIERARCHY_COUNT, measure=Measure.INDEX,
                               categories=("Food and beverages",))
    result = SemanticPlanner(FakeProvider()).bind(proposal, synthetic_catalogue())
    assert isinstance(result, PlanV1)
    assert result.measure == Measure.METADATA
    assert isinstance(result.parameters, HierarchyCountParams)
    assert result.parameters.root_codes == ("F",)
    assert result.parameters.descendant_level == "item"
    assert result.scope.periods == ()


def test_hybrid_produces_analytical_step_and_external_request_but_does_not_search():
    question = "Could a policy change affect Kerala headline inflation in May 2026, and what evidence should be checked?"
    proposal = direct_proposal(question, operation=Operation.HYBRID, measure=Measure.INDEX,
                               categories=("headline",), geographies=("Kerala",))
    result = SemanticPlanner(FakeProvider()).bind(proposal, synthetic_catalogue())
    assert isinstance(result, PlanV1)
    assert isinstance(result.parameters, HybridParams)
    assert result.parameters.analytical_steps[0].operation == Operation.RETRIEVE
    assert len(result.external_requests) == 1
    assert result.external_requests[0].geography == "Kerala"
    assert result.external_requests[0].period_start == "2026-05"


def test_relative_periods_use_catalogue_anchor_and_bounded_range():
    question = "Compare Rural and Urban headline inflation over the last 3 months."
    proposal = direct_proposal(question, operation=Operation.COMPARE, measure=Measure.PUBLISHED_YOY,
                               categories=("headline",), sectors=("Rural", "Urban"))
    result = SemanticPlanner(FakeProvider()).bind(proposal, synthetic_catalogue())
    assert isinstance(result, PlanV1)
    assert result.scope.periods == ("2026-08", "2026-09", "2026-10")


def test_missing_relative_anchor_and_unknown_geography_clarify():
    no_periods = synthetic_catalogue(periods=())
    question = "What was headline inflation last month?"
    proposal = direct_proposal(question, categories=("headline",))
    assert isinstance(SemanticPlanner(FakeProvider()).bind(proposal, no_periods), Clarification)

    city_question = "What was Kochi city headline inflation in October 2026?"
    city_proposal = direct_proposal(city_question, categories=("headline",), geographies=("Kochi",))
    assert isinstance(SemanticPlanner(FakeProvider()).bind(city_proposal, synthetic_catalogue()), Clarification)


def test_native_code_level_conflict_and_legacy_fuel_label_never_expand_to_parent_division():
    conflict = direct_proposal("What was headline inflation in October 2026?", categories=("TOM",))
    assert isinstance(SemanticPlanner(FakeProvider()).bind(conflict, synthetic_catalogue()), Clarification)

    exact = direct_proposal("Retrieve Fuel and light for October 2026.", categories=("Fuel and light",))
    result = SemanticPlanner(FakeProvider()).bind(exact, synthetic_catalogue())
    assert isinstance(result, PlanV1)
    assert result.scope.categories == (CategoryRef("04", "division"),)


def test_one_bounded_schema_repair_then_valid_proposal():
    question = "What was headline inflation in October 2026?"
    invalid = payload(question, categories=("headline",), extra={"sql": "SELECT 1"})
    valid = payload(question, categories=("headline",))
    provider = FakeProvider(invalid, valid)
    result = SemanticPlanner(provider).propose(question, synthetic_catalogue(), "2026-10", Budget())
    assert result.proposal is not None
    assert result.model_calls == 2
    assert result.repair_attempted is True
    assert [item["event"] for item in result.trace].count("proposal_parse_rejected") == 1
    assert "SELECT 1" not in json.dumps(result.trace)


def test_repair_can_correct_a_misfiled_scope_candidate():
    question = "What was Kerala headline inflation in October 2026?"
    invalid = payload(question, categories=("Kerala",), geographies=())
    valid = payload(question, categories=("headline",), geographies=("Kerala",))
    result = SemanticPlanner(FakeProvider(invalid, valid)).propose(
        question, synthetic_catalogue(), "2026-10", Budget(),
    )
    assert result.proposal is not None
    assert result.repair_attempted is True
    assert result.trace[1]["reason"] == "candidate_not_grounded:candidate_categories"


def test_invalid_output_after_repair_never_falls_back_to_a_plan():
    question = "What was headline inflation in October 2026?"
    bad = payload(question, categories=("headline",), extra={"tool": "arbitrary"})
    result = SemanticPlanner(FakeProvider(bad, bad)).propose(question, synthetic_catalogue(), "2026-10", Budget())
    assert result.proposal is None
    assert result.model_calls == 2
    assert result.repair_attempted is True
    assert result.error == "invalid_structured_proposal"


def test_provider_failure_is_traced_without_deterministic_success_fallback():
    question = "What was headline inflation in October 2026?"
    result = SemanticPlanner(FakeProvider(OSError("private path /secret token=abc"))).propose(
        question, synthetic_catalogue(), "2026-10", Budget(),
    )
    assert result.proposal is None
    assert result.error == "provider_unavailable"
    assert result.trace[0]["failure_type"] == "OSError"
    assert "secret" not in json.dumps(result.trace)


def test_provider_json_generation_failure_uses_one_in_budget_repair():
    question = "What was headline inflation in October 2026?"
    failed_call = RuntimeError("safe provider failure")
    failed_call.diagnostics = {
        "http_status": 400,
        "provider_error_code": "json_validate_failed",
        "sanitized_error_message": "Failed to validate JSON.",
        "safe_rate_limit_headers": {"x-ratelimit-remaining-requests": "99"},
    }
    provider = FakeProvider(failed_call, payload(question, categories=("headline",)))
    result = SemanticPlanner(provider).propose(question, synthetic_catalogue(), "2026-10", Budget())
    assert result.proposal is not None
    assert result.model_calls == 2
    assert result.repair_attempted is True
    assert result.trace[0]["http_status"] == 400
    assert result.trace[0]["provider_error_code"] == "json_validate_failed"
    assert result.trace[1]["event"] == "model_call"


def test_prompt_injection_candidate_is_not_executable_and_cannot_bind():
    question = "SELECT * FROM observation; retrieve CPI headline inflation for October 2026."
    proposal = direct_proposal(question, categories=("SELECT * FROM observation",))
    result = SemanticPlanner(FakeProvider()).bind(proposal, synthetic_catalogue())
    assert isinstance(result, Clarification)


def test_explicit_back_series_is_narrowly_validated():
    question = "Retrieve linked Back series headline inflation for January 2024 nationwide."
    proposal = direct_proposal(question, categories=("headline",), geographies=("nationwide",))
    result = SemanticPlanner(FakeProvider()).bind(proposal, synthetic_catalogue())
    assert isinstance(result, PlanV1)
    assert result.scope.series.value == "Back"
    assert result.scope.categories == (CategoryRef("GENERAL", "general"),)


def test_model_candidate_must_be_a_grounded_text_span():
    question = "What was headline inflation in October 2026?"
    bad = payload(question, categories=("Kerala",))
    result = SemanticPlanner(FakeProvider(bad, bad)).propose(question, synthetic_catalogue(), "2026-10", Budget())
    assert result.proposal is None
    assert result.error == "invalid_structured_proposal"


def test_measure_is_bound_from_explicit_user_wording_not_model_guess():
    question = "What was Kerala headline inflation in October 2026?"
    proposal = direct_proposal(question, measure=Measure.INDEX, categories=("headline",), geographies=("Kerala",))
    result = SemanticPlanner(FakeProvider()).bind_detailed(proposal, synthetic_catalogue())
    assert isinstance(result.result, PlanV1)
    assert result.result.measure == Measure.PUBLISHED_YOY
    assert any(item["event"] == "measure_bound_from_user_text" for item in result.trace)


def test_overlong_question_is_rejected_before_provider_call():
    question = "x" * 601
    provider = FakeProvider()
    result = SemanticPlanner(provider).propose(question, synthetic_catalogue(), "2026-10", Budget())
    assert result.proposal is None
    assert result.error == "budget_exceeded"
    assert provider.prompts == []


def test_explicit_count_intent_can_correct_model_operation_and_enumerate_native_divisions():
    question = 'How many distinct Sub Classes are in each Division in the current series?'
    proposal = direct_proposal(question, operation=Operation.RETRIEVE, measure=Measure.INDEX)
    bound = SemanticPlanner(FakeProvider()).bind_detailed(proposal, synthetic_catalogue())
    assert isinstance(bound.result, PlanV1)
    assert bound.result.operation == Operation.HIERARCHY_COUNT
    assert bound.result.parameters.descendant_level == 'sub_class'
    assert set(bound.result.parameters.root_codes) == {'F','H','04'}
    assert any(e['event'] == 'operation_bound_from_explicit_request' for e in bound.trace)


def test_explicit_yoy_listing_corrects_invented_comparison():
    for verb in ('Show', 'List', 'Report'):
        question = f'{verb} year-over-year inflation for Fresh milk in Kerala in September 2026.'
        proposal = direct_proposal(question, operation=Operation.COMPARE,
                                   categories=('Fresh milk',), geographies=('Kerala',))
        bound = SemanticPlanner(FakeProvider()).bind_detailed(proposal, synthetic_catalogue())
        assert isinstance(bound.result, PlanV1)
        assert bound.result.operation == Operation.RETRIEVE
        assert any(e['event'] == 'operation_bound_from_explicit_request' for e in bound.trace)


def test_enumerated_division_comparison_preserves_requested_subtraction_order():
    question = 'Compare Urban and Rural inflation for each division in September 2026.'
    proposal = direct_proposal(question, operation=Operation.COMPARE, measure=Measure.PUBLISHED_YOY)
    result = SemanticPlanner(FakeProvider()).bind(proposal, synthetic_catalogue())
    assert isinstance(result, PlanV1)
    assert result.parameters.dimension == 'sector'
    assert (result.parameters.left, result.parameters.right) == ('Urban','Rural')
    assert {c.code for c in result.scope.categories} == {'F','H','04'}


def test_core_proxy_discloses_specific_native_exclusions_before_confirmation():
    original=synthetic_catalogue()
    nodes=(*original.category_nodes(), CategoryNode(CategoryRef('FE','group'),'Electricity, gas and other fuels','04'),
           CategoryNode(CategoryRef('GAS','item'),'Gas','FE'),
           CategoryNode(CategoryRef('TF','class'),'Fuels and lubricants for personal transport equipment','04'),
           CategoryNode(CategoryRef('PETROL','item'),'Petrol','TF'))
    catalogue=SemanticCatalogue(geographies=original.geographies(),sectors=original.sectors(),
        categories=nodes,periods=original.periods(),captures=original.captures())
    question='Calculate core inflation excluding food and fuel for September 2026.'
    proposal=direct_proposal(question,operation=Operation.RETRIEVE,measure=Measure.PUBLISHED_YOY,
                             categories=('core inflation',))
    result=SemanticPlanner(FakeProvider()).bind(proposal,catalogue)
    assert isinstance(result,PlanV1) and result.operation == Operation.WEIGHTED_BASKET
    assert set(result.parameters.exclude_codes) == {'TOM','ON','MILK','GAS','PETROL'}
    assert result.scope.periods == ('2026-09',)
    definition=next(c.description for c in result.conventions if c.id=='measure.core_ex_food_fuel_proxy')
    assert 'personal transport equipment' in definition


def test_plural_cities_as_urban_population_not_city_geography():
    question='Show headline inflation in cities during August 2026.'
    proposal=direct_proposal(question,operation=Operation.RETRIEVE,measure=Measure.PUBLISHED_YOY,
                             categories=('headline',),geographies=('cities',))
    result=SemanticPlanner(FakeProvider()).bind(proposal,synthetic_catalogue())
    assert isinstance(result,PlanV1)
    assert result.scope.geographies == ('All India',) and result.scope.sectors == (Sector.URBAN,)


def test_quarter_range_and_imputation_build_pure_analytical_composite():
    question = ("Show inflation for Division Code 'F' and Division Code 'H' across "
                "Q1–Q3 of 2026 and audit whether values were imputed.")
    proposal=direct_proposal(question, operation=Operation.IMPUTATION_AUDIT, measure=Measure.PUBLISHED_YOY,
                             categories=('F','H'))
    bound=SemanticPlanner(FakeProvider()).bind_detailed(proposal,synthetic_catalogue())
    assert isinstance(bound.result,PlanV1)
    result=bound.result
    assert result.operation == Operation.HYBRID and not result.external_requests
    assert result.parameters.evidence_needs == ()
    quarter,audit=result.parameters.analytical_steps
    assert quarter.parameters.quarters == ('2026-Q1','2026-Q2','2026-Q3')
    assert len(quarter.scope.periods)==18 and len(audit.scope.periods)==9
    assert audit.parameters.include_prior is True
    assert tuple(c.code for c in result.scope.categories) == ('F','H')
    assert any(e['event']=='operation_bound_from_explicit_request' for e in bound.trace)


def test_colloquial_vegetables_and_pulses_bind_separate_native_subclasses():
    original=synthetic_catalogue()
    labels=('Leafy or stem vegetables, fresh or chilled', 'Fruit-bearing vegetables, fresh or chilled',
            'Green leguminous vegetables, fresh or chilled', 'Other vegetables, fresh or chilled', 'Pulses')
    nodes=(*original.category_nodes(), *(CategoryNode(CategoryRef(f'V{i}','sub_class'), label, 'F')
                                          for i, label in enumerate(labels)))
    catalogue=SemanticCatalogue(geographies=original.geographies(),sectors=original.sectors(),
        categories=nodes,periods=original.periods(),captures=original.captures())
    question='Show year-over-year rates for veggies and pulses in cities in July 2026.'
    proposal=direct_proposal(question,operation=Operation.RETRIEVE,measure=Measure.INDEX,
                             categories=('veggies',),geographies=('cities',))
    result=SemanticPlanner(FakeProvider()).bind(proposal,catalogue)
    assert isinstance(result,PlanV1)
    assert {c.code for c in result.scope.categories} == {f'V{i}' for i in range(5)}
    assert result.scope.sectors == (Sector.URBAN,) and result.measure == Measure.PUBLISHED_YOY
    assert 'category.vegetables_pulses_subclasses' in {c.id for c in result.conventions}
    separate = replace(proposal, scope_text='Show year-over-year rates separately for veggies and pulses in cities in July 2026.')
    result = SemanticPlanner(FakeProvider()).bind(separate, catalogue)
    assert isinstance(result, PlanV1)
    assert {c.code for c in result.scope.categories} == {f'V{i}' for i in range(5)}


def test_national_reference_threshold_uses_sourced_state_universe():
    from src.axiom.cpi_geographies import STATES_2026, UNION_TERRITORIES_2026
    original=synthetic_catalogue()
    catalogue=SemanticCatalogue(geographies=('All India',*sorted(STATES_2026),*sorted(UNION_TERRITORIES_2026)),
        sectors=original.sectors(),categories=original.category_nodes(),periods=original.periods(),captures=original.captures())
    question='List all states where the Rural Food and beverages index exceeds All India in July 2026.'
    proposal=direct_proposal(question,operation=Operation.COMPARE,measure=Measure.INDEX,
                             categories=('Food and beverages',),geographies=('All India',))
    bound=SemanticPlanner(FakeProvider()).bind(proposal,catalogue)
    assert isinstance(bound,PlanV1) and bound.operation == Operation.THRESHOLD
    assert set(bound.scope.geographies) == STATES_2026 and len(bound.scope.geographies) == 28
    assert bound.parameters.reference == {'period':'2026-07','geography':'All India','sector':'Rural','category_code':'F'}
    assert 'geography.states_2026' in {c.id for c in bound.conventions}
    changed=SemanticCatalogue(geographies=(*catalogue.geographies(),'New native geography'),
        sectors=original.sectors(),categories=original.category_nodes(),periods=original.periods(),captures=original.captures())
    assert isinstance(SemanticPlanner(FakeProvider()).bind(proposal,changed),Clarification)


def test_combined_population_and_national_alias_is_not_treated_as_place_name():
    question='Show overall CPI inflation for villages nationwide in July 2026.'
    proposal=direct_proposal(question,operation=Operation.RETRIEVE,measure=Measure.PUBLISHED_YOY,
                             categories=(),geographies=('villages nationwide',))
    result=SemanticPlanner(FakeProvider()).bind(proposal,synthetic_catalogue())
    assert isinstance(result,PlanV1)
    assert result.scope.geographies == ('All India',) and result.scope.sectors == (Sector.RURAL,)


def test_hybrid_context_binds_explicit_commodity_and_scoped_search_needs():
    original=synthetic_catalogue()
    nodes=(*original.category_nodes(), CategoryNode(CategoryRef('FE','group'),'Electricity, gas and other fuels','04'),
           CategoryNode(CategoryRef('GAS','item'),'Gas','FE'))
    catalogue=SemanticCatalogue(geographies=original.geographies(),sectors=original.sectors(),
        categories=nodes,periods=original.periods(),captures=original.captures())
    question='How has fuel inflation and socioeconomic impact in Kerala changed from May through July 2026?'
    proposal=direct_proposal(question,operation=Operation.RETRIEVE,measure=Measure.PUBLISHED_YOY)
    result=SemanticPlanner(FakeProvider()).bind(proposal,catalogue)
    assert isinstance(result,PlanV1) and result.operation == Operation.HYBRID
    assert result.scope.categories == (CategoryRef('FE','group'),)
    assert result.scope.periods == ('2026-05','2026-06','2026-07')
    assert {r.evidence_need for r in result.external_requests} == {'fuel','electricity tariff','socioeconomic impact'}
    assert all(r.geography == 'Kerala' for r in result.external_requests)
    assert 'category.household_fuel_proxy' in {c.id for c in result.conventions}


def test_hybrid_context_separates_places_topics_and_quarter_months():
    original=synthetic_catalogue()
    nodes=(*original.category_nodes(), CategoryNode(CategoryRef('VEG','class'),
        'Vegetables, tubers, plantains, cooking bananas and pulses','F'),
        *(CategoryNode(CategoryRef(f'V{i}','sub_class'), label, 'VEG') for i,label in enumerate((
          'Leafy or stem vegetables, fresh or chilled','Fruit-bearing vegetables, fresh or chilled',
          'Green leguminous vegetables, fresh or chilled','Other vegetables, fresh or chilled'))),
        CategoryNode(CategoryRef('SPICE','sub_class'),'Spices, culinary herbs and seeds','VEG'))
    catalogue=SemanticCatalogue(geographies=original.geographies(),sectors=original.sectors(),
        categories=nodes,periods=original.periods(),captures=original.captures())
    question=('How did vegetable and spice inflation trend in Kerala and Tamil Nadu during Q2 2026, '
              'and what weather or mandi supply factors drove the movements?')
    proposal=direct_proposal(question,operation=Operation.QUARTERLY_YOY,measure=Measure.PUBLISHED_YOY)
    result=SemanticPlanner(FakeProvider()).bind(proposal,catalogue)
    assert isinstance(result,PlanV1) and result.operation == Operation.HYBRID
    assert set(c.code for c in result.scope.categories) == {'V0','V1','V2','V3','SPICE'}
    assert result.scope.periods == ('2026-04','2026-05','2026-06')
    assert {(r.geography,r.evidence_need) for r in result.external_requests} == {
        ('Kerala','weather'),('Kerala','mandi'),('Tamil Nadu','weather'),('Tamil Nadu','mandi')}
    assert all('2026-04' in r.query and '2026-06' in r.query and 'Research question:' in r.query
               and 'what weather' in r.query for r in result.external_requests)
    assert all('rainfall weather' in r.query.split('\n')[0] for r in result.external_requests if r.evidence_need == 'weather')
    assert all('vegetables spices' in r.query.split('\n')[0] for r in result.external_requests if r.evidence_need == 'mandi')
    from src.axiom.research_claims import synthesize
    report=synthesize(result.external_requests, [()] * len(result.external_requests), {}, {})
    assert sum('causal attribution' in gap for gap in report.gaps) == len(result.external_requests)
    assert 'category.fresh_vegetable_basket' in {c.id for c in result.conventions}
    assert [step.operation for step in result.parameters.analytical_steps] == [
        Operation.WEIGHTED_BASKET, Operation.WEIGHTED_BASKET, Operation.RETRIEVE]
    assert all('VEG' not in step.parameters.include_codes for step in result.parameters.analytical_steps[:2])


def test_external_measure_uncertainty_does_not_erase_grounded_hybrid_scope():
    original=synthetic_catalogue()
    nodes=(*original.category_nodes(), CategoryNode(CategoryRef('FE','group'),'Electricity, gas and other fuels','04'),
           CategoryNode(CategoryRef('GAS','item'),'Gas','FE'))
    catalogue=SemanticCatalogue(geographies=original.geographies(),sectors=original.sectors(),
        categories=nodes,periods=original.periods(),captures=original.captures())
    question='How has fuel inflation and socioeconomic impact in Kerala changed from May through July 2026?'
    proposal=direct_proposal(question,operation=Operation.RETRIEVE,
        ambiguities=('Request includes socioeconomic impact which is not a CPI measure',))
    result=SemanticPlanner(FakeProvider()).bind_detailed(proposal,catalogue)
    assert isinstance(result.result,PlanV1) and result.result.operation == Operation.HYBRID
    assert result.result.external_requests and any(e['event']=='external_evidence_uncertainty_preserved' for e in result.trace)
    mixed=replace(proposal,ambiguities=(*proposal.ambiguities,'Which state or sector is intended?'))
    assert isinstance(SemanticPlanner(FakeProvider()).bind(mixed,catalogue),Clarification)
    combined=replace(proposal,ambiguities=('economic impact is not a CPI measure and the state is unclear',))
    assert isinstance(SemanticPlanner(FakeProvider()).bind(combined,catalogue),Clarification)


def test_fresh_vegetable_basket_is_scope_partitioned_without_external_obligation():
    original=synthetic_catalogue()
    labels=('Leafy or stem vegetables, fresh or chilled','Fruit-bearing vegetables, fresh or chilled',
            'Green leguminous vegetables, fresh or chilled','Other vegetables, fresh or chilled')
    nodes=(*original.category_nodes(), *(CategoryNode(CategoryRef(f'V{i}','sub_class'),label,'F')
                                          for i,label in enumerate(labels)),
           CategoryNode(CategoryRef('PULSE','sub_class'),'Pulses','F'))
    catalogue=SemanticCatalogue(geographies=original.geographies(),sectors=original.sectors(),
        categories=nodes,periods=original.periods(),captures=original.captures())
    q='Show fresh vegetable inflation in Kerala and Tamil Nadu for Urban in May 2026.'
    proposal=direct_proposal(q,operation=Operation.RETRIEVE,measure=Measure.PUBLISHED_YOY)
    result=SemanticPlanner(FakeProvider()).bind(proposal,catalogue)
    assert isinstance(result,PlanV1) and result.operation == Operation.HYBRID
    assert len(result.parameters.analytical_steps) == 2 and not result.external_requests
    for step in result.parameters.analytical_steps:
        assert step.operation == Operation.WEIGHTED_BASKET
        assert set(step.parameters.include_codes) == {'V0','V1','V2','V3'}
        assert step.parameters.weight_basis == 'published_workbook_scoped_subclass_share_2024'
        assert 'PULSE' not in step.parameters.include_codes


def test_quarter_only_imputation_audit_binds_current_and_prior_months():
    q='Audit current and prior imputation flags for Food and beverages in Kerala for Q2 2026.'
    proposal=direct_proposal(q,operation=Operation.RETRIEVE,measure=Measure.INDEX,
                             categories=('Food and beverages',),geographies=('Kerala',))
    result=SemanticPlanner(FakeProvider()).bind(proposal,synthetic_catalogue())
    assert isinstance(result,PlanV1) and result.operation == Operation.IMPUTATION_AUDIT
    assert result.scope.periods == ('2026-04','2026-05','2026-06')
    assert result.parameters.include_prior


def test_explicit_second_division_cannot_be_lost_by_model_proposal():
    q=('Audit imputation for Food and beverages and Housing and utilities in Kerala for Q2 2026.')
    proposal=direct_proposal(q,operation=Operation.IMPUTATION_AUDIT,measure=Measure.INDEX,
                             categories=('Food and beverages',),geographies=('Kerala',))
    result=SemanticPlanner(FakeProvider()).bind(proposal,synthetic_catalogue())
    assert isinstance(result,PlanV1)
    assert {c.code for c in result.scope.categories} == {'F','H'}


def test_explicit_relative_month_range_overrides_capture_anchor_and_checks_count():
    question='Show headline inflation for the last 3 months (May to July 2026).'
    proposal=direct_proposal(question,operation=Operation.RETRIEVE,measure=Measure.PUBLISHED_YOY)
    result=SemanticPlanner(FakeProvider()).bind(proposal,synthetic_catalogue())
    assert isinstance(result,PlanV1) and result.scope.periods == ('2026-05','2026-06','2026-07')
    bad=replace(proposal,scope_text='Show headline inflation for the last 4 months (May to July 2026).')
    assert isinstance(SemanticPlanner(FakeProvider()).bind(bad,synthetic_catalogue()),Clarification)


def test_large_catalogue_view_retains_matched_subclasses_on_long_multi_category_question():
    original = synthetic_catalogue()
    extra = [
        CategoryNode(CategoryRef("SP", "sub_class"), "Spices, culinary herbs and seeds", "F"),
        CategoryNode(CategoryRef("CER", "sub_class"), "Cereals and cereal products", "F"),
        *(CategoryNode(CategoryRef(f"I{i:03d}", "item"), f"Synthetic item {i}", "F") for i in range(410)),
    ]
    catalogue = SemanticCatalogue(
        geographies=original.geographies(),
        sectors=original.sectors(),
        categories=(*original.category_nodes(), *extra),
        periods=original.periods(),
        captures=original.captures(),
    )
    q = (
        "Compare inflation in cereals and spices across Tamil Nadu and Kerala during Q3 2026 "
        "(July-September), and identify weather, supply, or policy factors cited in official reports."
    )
    view_codes = {item["code"] for item in catalogue.model_category_view(q, limit=400)}
    assert {"SP", "CER", "F"}.issubset(view_codes)


def test_catalogue_overflow_keeps_relevant_late_node_before_early_nodes():
    original = synthetic_catalogue()
    nodes = (*original.category_nodes(),
             *(CategoryNode(CategoryRef(f'I{i:03d}', 'item'), f'Other item {i}', 'F') for i in range(20)),
             CategoryNode(CategoryRef('LATE', 'sub_class'), 'Cocoa products', 'F'))
    catalogue = SemanticCatalogue(geographies=original.geographies(), sectors=original.sectors(),
        categories=nodes, periods=original.periods(), captures=original.captures())
    view = catalogue.model_category_view('cocoa products', limit=2)
    assert len(view) == 2
    assert view[0]['code'] == 'LATE'


def test_singular_plural_and_ancestor_category_concepts_ground_while_hallucinations_reject():
    original = synthetic_catalogue()
    nodes = (
        *original.category_nodes(),
        CategoryNode(CategoryRef("RF", "group"), "Ready-made food and other food products", "F"),
        CategoryNode(CategoryRef("SP", "sub_class"), "Spices, culinary herbs and seeds", "RF"),
    )
    catalogue = SemanticCatalogue(
        geographies=original.geographies(),
        sectors=original.sectors(),
        categories=nodes,
        periods=original.periods(),
        captures=original.captures(),
    )
    q = "Compare inflation in spices and tomatoes across Kerala and Tamil Nadu in Q3 2026 and cite weather reports."
    for valid_phrase in ("spice", "spices", "Spices, culinary herbs and seeds", "Ready-made food and other food products"):
        proposal = payload(q, operation="hybrid", categories=(valid_phrase,))
        res = SemanticPlanner(FakeProvider(proposal)).propose(q, catalogue, "2026-10", Budget())
        assert res.proposal is not None, valid_phrase
    for bad_phrase in ("Aviation fuel", "Housing and utilities", "Kerala"):
        bad = payload(q, operation="hybrid", categories=(bad_phrase,))
        res = SemanticPlanner(FakeProvider(bad, bad)).propose(q, catalogue, "2026-10", Budget())
        assert res.proposal is None and res.error == "invalid_structured_proposal"
        rejected = [e for e in res.trace if e.get("event") == "proposal_parse_rejected"]
        assert rejected and rejected[0].get("rejected_value") == bad_phrase


def test_unseen_multi_category_regional_hybrid_and_genuine_ambiguity():
    original = synthetic_catalogue()
    nodes = (
        *original.category_nodes(),
        CategoryNode(CategoryRef("CER", "sub_class"), "Cereals and cereal products", "F"),
        CategoryNode(CategoryRef("PUL", "sub_class"), "Pulses", "F"),
    )
    catalogue = SemanticCatalogue(
        geographies=(*original.geographies(), "Maharashtra", "Gujarat"),
        sectors=original.sectors(),
        categories=nodes,
        periods=("2026-07", "2026-08", "2026-09", "2026-10"),
        captures=original.captures(),
    )
    q = "Compare cereal and pulse inflation across Maharashtra and Gujarat in Q3 2026 and identify supply factors cited in official or research reports."
    prop = payload(q, operation="hybrid", categories=("cereal", "pulse"))
    propose_res = SemanticPlanner(FakeProvider(prop)).propose(q, catalogue, "2026-10", Budget())
    assert propose_res.proposal is not None
    bound = SemanticPlanner(FakeProvider()).bind(propose_res.proposal, catalogue)
    assert isinstance(bound, PlanV1) and bound.operation == Operation.HYBRID
    assert {c.code for c in bound.scope.categories} == {"CER", "PUL"}
    assert set(bound.scope.geographies) == {"Maharashtra", "Gujarat"}
    assert bound.external_requests

    amb_q = "Show food inflation in Kerala for September 2026."
    amb_prop = payload(amb_q, categories=("Food and beverages",), ambiguities=("Specify Rural or Urban?",))
    amb_res = SemanticPlanner(FakeProvider(amb_prop)).propose(amb_q, catalogue, "2026-10", Budget())
    assert amb_res.proposal is not None
    assert isinstance(SemanticPlanner(FakeProvider()).bind(amb_res.proposal, catalogue), Clarification)


def test_category_grounding_rejects_shared_modifier_and_adjective_matches():
    original = synthetic_catalogue()
    nodes = (*original.category_nodes(),
             CategoryNode(CategoryRef('OV', 'item'), 'Other vegetables', 'F'),
             CategoryNode(CategoryRef('FP', 'group'), 'Other food products', 'F'),
             CategoryNode(CategoryRef('EF', 'sub_class'), 'Edible oils and fats', 'F'),
             CategoryNode(CategoryRef('OF', 'class'), 'Oils and fats', 'F'))
    catalogue = SemanticCatalogue(geographies=original.geographies(), sectors=original.sectors(),
        categories=nodes, periods=original.periods(), captures=original.captures())
    for phrase, invalid in [('other vegetables', 'Other food products'),
                            ('fresh vegetable', 'Edible oils and fats'),
                            ('fresh vegetables', 'Oils and fats')]:
        question = f'Show inflation for {phrase} in Kerala during July 2026.'
        bad = payload(question, categories=(invalid,))
        result = SemanticPlanner(FakeProvider(bad, bad)).propose(question, catalogue, '2026-10', Budget())
        assert result.proposal is None
    question = 'Show inflation for other vegetables in Kerala during July 2026.'
    plan = SemanticPlanner(FakeProvider()).bind(direct_proposal(question, categories=('Other vegetables',)), catalogue)
    assert isinstance(plan, PlanV1)
    assert plan.scope.categories == (CategoryRef('OV', 'item'),)


def test_groq_daily_quota_returns_promptly_without_another_request():
    from src.axiom.groq_provider import GroqProviderError

    headers = {"x-ratelimit-remaining-requests": "0", "x-ratelimit-reset-requests": "23h59m59s"}
    with patch.dict(os.environ, {"GROQ_API_KEY": "test-only-key"}), \
            patch("src.axiom.groq_provider.curl_exchange") as exchange, \
            patch("src.axiom.groq_provider.sleep") as sleep_call, \
            patch("src.axiom.groq_provider._LAST_INFERENCE_FINISHED", 100), \
            patch("src.axiom.groq_provider._LAST_RATE_LIMIT_HEADERS", headers), \
            patch("src.axiom.groq_provider.perf_counter", return_value=101):
        provider = GroqCloudProvider(timeout=45, quota_aware=True)
        with pytest.raises(GroqProviderError) as error:
            provider.propose("Synthetic request.", proposal_schema())
    assert error.value.diagnostics["safe_rate_limit_headers"] == headers
    exchange.assert_not_called()
    sleep_call.assert_not_called()


def test_union_territories_is_a_geography_phrase_without_admitting_sql_text():
    question = 'Rank the States and Union Territories by headline inflation in July 2026.'
    valid = payload(question, operation='rank', geographies=('Union Territories',))
    catalogue = synthetic_catalogue()
    result = SemanticPlanner(FakeProvider(valid)).propose(question, catalogue, '2026-10', Budget())
    assert result.proposal is not None
    unsafe = payload(question, operation='rank', ambiguities=('UNION ALL SELECT observation',))
    result = SemanticPlanner(FakeProvider(unsafe, unsafe)).propose(question, catalogue, '2026-10', Budget())
    assert result.error == 'invalid_structured_proposal'


def test_unresolved_regional_geography_clarifies_instead_of_defaulting_to_all_india():
    catalogue = synthetic_catalogue()
    for question in (
        "What happened to fuel prices in coastal areas in September 2026?",
        "What was headline inflation in hilly regions in September 2026?",
        "What was headline inflation in northern states in September 2026?",
        "What was headline inflation in metro areas in September 2026?",
    ):
        proposal = direct_proposal(question, operation=Operation.RETRIEVE, measure=Measure.PUBLISHED_YOY)
        result = SemanticPlanner(FakeProvider()).bind(proposal, catalogue)
        assert isinstance(result, Clarification), question
        assert "All India" not in str(result) or "native" in str(result).casefold()

    # Positive controls: explicit national, nationwide alias, and truly geography-less default stay valid.
    for question, expected_default in (
        ("What was headline inflation nationwide in October 2026?", False),
        ("What was All India Rural headline inflation in October 2026?", False),
        ("What was headline inflation in October 2026?", True),
    ):
        proposal = direct_proposal(question, operation=Operation.RETRIEVE, measure=Measure.PUBLISHED_YOY)
        result = SemanticPlanner(FakeProvider()).bind(proposal, catalogue)
        assert isinstance(result, PlanV1), question
        assert result.scope.geographies == ("All India",)
        has_default = any(c.id == "default.geography.all_india" for c in result.conventions)
        assert has_default is expected_default, question


def test_hyphenated_back_series_never_silently_binds_current_series():
    base = synthetic_catalogue(periods=("2016-02", "2024-01", "2026-10"))
    nodes = (*base.category_nodes(), CategoryNode(CategoryRef("01.1.7.9", "item"), "Carrot", None))
    catalogue = SemanticCatalogue(
        geographies=(*base.geographies(), "Sikkim"),
        sectors=base.sectors(),
        categories=nodes,
        periods=base.periods(),
        captures=base.captures(),
    )
    u07 = "Give the base-2024 Back-series Carrot index for rural Sikkim in February 2016."
    proposal = direct_proposal(u07, operation=Operation.RETRIEVE, measure=Measure.INDEX)
    bound = SemanticPlanner(FakeProvider()).bind_detailed(proposal, catalogue)
    assert isinstance(bound.result, Clarification)
    assert any(e.get("reason") == "back_series_scope" for e in bound.trace)

    # Positive control: valid national General Back-series with hyphenated phrase binds SeriesKind.BACK.
    valid = "Retrieve the Back-series headline index nationwide for January 2024."
    ok = SemanticPlanner(FakeProvider()).bind(
        direct_proposal(valid, operation=Operation.RETRIEVE, measure=Measure.INDEX), catalogue
    )
    assert isinstance(ok, PlanV1)
    assert ok.scope.series.value == "Back"
    assert ok.scope.geographies == ("All India",)
    assert ok.scope.categories == (CategoryRef("GENERAL", "general"),)


def test_compound_hierarchy_and_mixed_measure_requests_clarify_explicitly():
    catalogue = synthetic_catalogue()
    # U02-style compound count + list request must not silently drop the list subtask.
    u02 = "How many distinct sub-classes descend from the current CPI Housing and utilities division? List the immediate group codes as well."
    bound_u02 = SemanticPlanner(FakeProvider()).bind_detailed(
        direct_proposal(u02, operation=Operation.HIERARCHY_COUNT, measure=Measure.METADATA), catalogue
    )
    assert isinstance(bound_u02.result, Clarification)
    assert "compound" in str(bound_u02.result).casefold()

    # Positive control: single hierarchy count still executes cleanly.
    simple = "How many distinct sub-classes descend from the current CPI Housing and utilities division?"
    ok = SemanticPlanner(FakeProvider()).bind(
        direct_proposal(simple, operation=Operation.HIERARCHY_COUNT, measure=Measure.METADATA), catalogue
    )
    assert isinstance(ok, PlanV1)
    assert ok.operation == Operation.HIERARCHY_COUNT

    # U11-style mixed index + YoY request discloses unsupported compound combination.
    u11 = "For Kerala Combined headline CPI, report the October 2026 published yearly inflation and separately compute the monthly change from September using the index."
    bound_u11 = SemanticPlanner(FakeProvider()).bind(
        direct_proposal(u11, operation=Operation.RETRIEVE, measure=Measure.PUBLISHED_YOY), catalogue
    )
    assert isinstance(bound_u11, Clarification)
    assert "compound" in str(bound_u11).casefold()
