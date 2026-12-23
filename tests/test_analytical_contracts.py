"""Synthetic contract tests for src/axiom/analytical_contracts.py."""
from decimal import Decimal
import json
import math
import pytest

from src.axiom.analytical_contracts import (
    Budget,
    BudgetExceeded,
    BudgetTracker,
    CategoryRef,
    ClaimClass,
    Clarification,
    CompareParams,
    ContractError,
    Convention,
    Coverage,
    EvidenceType,
    ExternalEvidence,
    ExternalRequest,
    GateDecision,
    HierarchyCountParams,
    HybridParams,
    ImputationAuditParams,
    Measure,
    Operation,
    PlanV1,
    Proposal,
    QuarterlyYoyParams,
    RankParams,
    Receipt,
    ReceiptKind,
    ResearchResult,
    ResolutionStatus,
    RetrieveParams,
    SCHEMA_VERSION,
    Scope,
    Sector,
    SeriesKind,
    ThresholdParams,
    ToolResult,
    ToolStatus,
    Unsupported,
    WeightedBasketParams,
    derive_obligations,
    serialize_json_value,
)


def _sample_scope(**overrides):
    base = {
        "dataset": "cpi",
        "base_year": 2024,
        "series": "Current",
        "geographies": ["All India", "Kerala"],
        "sectors": ["Rural", "Urban"],
        "categories": [{"code": "01", "level": "division"}, {"code": "02", "level": "division"}],
        "periods": ["2026-08", "2026-09"],
        "capture": "cpi-snapshot:abc123",
    }
    base.update(overrides)
    return Scope.from_dict(base)


def _sample_plan_dict(**overrides):
    scope = _sample_scope().to_dict()
    base = {
        "schema_version": "1",
        "intent": "Retrieve food and tobacco inflation",
        "scope": scope,
        "operation": "retrieve",
        "measure": "published_yoy",
        "parameters": {},
        "conventions": [{"id": "conv:test", "version": "1.0", "description": "Test convention", "source_uri": None}],
        "obligations": ["native_scope_bound", "publisher_source_replay"],
        "external_requests": [],
    }
    base.update(overrides)
    return base


def test_plan_v1_round_trip_all_non_hybrid_operations():
    cases = [
        ("retrieve", "published_yoy", {}),
        ("rank", "published_yoy", {"n": 5, "direction": "desc", "tie_policy": "competition_include_cutoff"}),
        ("threshold", "index", {"operator": "gt", "value_decimal": "10.00", "reference": {"geography": "All India"}}),
        ("compare", "published_yoy", {"dimension": "sector", "left": "Urban", "right": "Rural", "sign": "left_minus_right"}),
        ("hierarchy_count", "metadata", {"root_codes": ["01", "02"], "descendant_level": "sub_class", "distinct_by": "code"}),
        ("weighted_basket", "index", {"include_codes": [], "exclude_codes": ["01", "04"], "weight_basis": "all_india_2024", "output": "yoy"}),
        ("quarterly_yoy", "index", {"quarters": ["2026-Q1", "2026-Q2"], "method": "ratio_of_quarter_mean_indices"}),
        ("imputation_audit", "published_yoy", {"include_prior": True}),
    ]
    for op, measure, params in cases:
        scope = _sample_scope(
            geographies=["All India"] if op == "weighted_basket" else ["All India", "Kerala"],
            sectors=["Combined"] if op == "weighted_basket" else ["Rural", "Urban"],
        ).to_dict()
        payload = _sample_plan_dict(operation=op, measure=measure, parameters=params, scope=scope)
        plan = PlanV1.from_dict(payload)
        assert plan.to_dict() == payload


def test_hybrid_plan_and_nested_hybrid_rejection():
    sub_step = _sample_plan_dict(operation="retrieve", measure="published_yoy", parameters={})
    ext_req = {
        "query": "Kerala fuel inflation KSEB tariff 2026",
        "geography": "Kerala",
        "period_start": "2026-05",
        "period_end": "2026-10",
        "evidence_need": "state tariff updates",
        "permitted_source_types": ["official", "reporting"],
    }
    hybrid_payload = _sample_plan_dict(
        operation="hybrid",
        measure="published_yoy",
        parameters={"analytical_steps": [sub_step], "evidence_needs": ["state tariff updates"]},
        external_requests=[ext_req],
    )
    plan = PlanV1.from_dict(hybrid_payload)
    assert isinstance(plan.parameters, HybridParams)
    assert plan.to_dict() == hybrid_payload

    nested_payload = _sample_plan_dict(
        operation="hybrid",
        measure="published_yoy",
        parameters={"analytical_steps": [hybrid_payload], "evidence_needs": ["nested"]},
        external_requests=[ext_req],
    )
    with pytest.raises(ContractError, match="hybrid"):
        PlanV1.from_dict(nested_payload)


@pytest.mark.parametrize("bad_override", [
    {"schema_version": "2"},
    {"extra_key": True},
    {"operation": "execute_sql"},
    {"measure": "arbitrary"},
    {"obligations": []},
])
def test_plan_rejects_unknown_keys_enums_versions_and_empty_obligations(bad_override):
    payload = _sample_plan_dict(**bad_override)
    with pytest.raises(ContractError):
        PlanV1.from_dict(payload)


def test_discriminated_parameter_and_compatibility_validation():
    # Unknown param key
    with pytest.raises(ContractError, match="unknown keys"):
        PlanV1.from_dict(_sample_plan_dict(parameters={"unexpected": 1}))
    # Non-finite Decimal
    with pytest.raises(ContractError, match="finite"):
        ThresholdParams(operator="gt", value_decimal="NaN", reference=None)
    # Invalid compare dimension endpoint
    with pytest.raises(ContractError, match="scope.geographies"):
        PlanV1.from_dict(_sample_plan_dict(
            operation="compare",
            measure="index",
            parameters={"dimension": "geography", "left": "Tamil Nadu", "right": "Kerala", "sign": "left_minus_right"},
        ))
    # Back series restricted to All India GENERAL
    with pytest.raises(ContractError, match="Back series"):
        PlanV1.from_dict(_sample_plan_dict(scope=_sample_scope(series="Back").to_dict()))
    # hierarchy_count requires metadata measure
    with pytest.raises(ContractError, match="metadata"):
        PlanV1.from_dict(_sample_plan_dict(
            operation="hierarchy_count",
            measure="index",
            parameters={"root_codes": ["01"], "descendant_level": "sub_class", "distinct_by": "code"},
        ))
    # quarterly_yoy measure mismatch
    with pytest.raises(ContractError, match="mean_monthly_yoy"):
        PlanV1.from_dict(_sample_plan_dict(
            operation="quarterly_yoy",
            measure="index",
            parameters={"quarters": ["2026-Q1"], "method": "mean_monthly_yoy"},
        ))


def test_coverage_receipt_tool_result_and_decimal_serialization():
    cov = Coverage(expected=10, present=9, missing_keys=["2026-09|Kerala"], null_values=1, duplicate_keys=[], complete=False, truncated=False)
    rec = Receipt(
        id="rcpt:1",
        kind=ReceiptKind.CALCULATION,
        source_uri=None,
        capture="cpi-snapshot:abc123",
        sha256="deadbeef",
        locator={"period": "2026-09"},
        retrieved_at="2026-12-22T10:00:00Z",
        verification="independent_decimal_replay",
        input_receipt_ids=("rcpt:0",),
        formula="a - b",
    )
    res = ToolResult(
        schema_version=SCHEMA_VERSION,
        status=ToolStatus.PARTIAL,
        rows=[{"value": Decimal("12.3450")}],
        units="percentage_point",
        coverage=cov,
        receipts=(rec,),
        warnings=("One cell null",),
    )
    encoded = json.dumps(res.to_dict())
    decoded = ToolResult.from_dict(json.loads(encoded))
    assert decoded.rows == ({"value": "12.3450"},)
    with pytest.raises(ContractError, match="non-finite"):
        serialize_json_value({"bad": math.nan})


def test_budget_enforcement_and_error_semantics():
    tracker = BudgetTracker(Budget(max_model_calls=2, max_tool_invocations=1, max_rows=5, max_question_chars=20))
    tracker.check_question("short question")
    with pytest.raises(BudgetExceeded) as exc_info:
        tracker.check_question("x" * 21)
    assert exc_info.value.budget_name == "max_question_chars"

    tracker.record_model_call(input_tokens=100, output_tokens=50)
    tracker.record_model_call(input_tokens=100, output_tokens=50)
    with pytest.raises(BudgetExceeded, match="max_model_calls"):
        tracker.record_model_call()

    tracker.record_tool_invocation(rows=5)
    with pytest.raises(BudgetExceeded, match="max_rows"):
        tracker.record_tool_invocation(rows=6)
    with pytest.raises(BudgetExceeded, match="max_tool_invocations"):
        tracker.record_tool_invocation(rows=1)

    tracker.check_scope(_sample_scope())
    with pytest.raises(BudgetExceeded, match="max_geographies"):
        BudgetTracker(Budget(max_geographies=1)).check_scope(_sample_scope())

    clar = Clarification("Pick one", choices=["A", "B"])
    assert clar.choices == ("A", "B")
    assert isinstance(Unsupported("Out of scope"), ContractError)


def test_external_evidence_proposal_gate_and_research_result():
    ev = ExternalEvidence.from_dict({
        "id": "ext:1",
        "canonical_url": "https://example.gov.in/report",
        "publisher": "Kerala State Planning Board",
        "title": "Economic Review",
        "published_at": "2026-10-01",
        "retrieved_at": "2026-12-22T10:00:00Z",
        "content_sha256": "abc123",
        "excerpt": "Tariff revision noted.",
        "scope": "Kerala, 2026",
        "evidence_type": "official",
        "claim_class": "observation",
        "limitations": ["No causal identification"],
    })
    assert ev.evidence_type == EvidenceType.OFFICIAL
    assert ev.claim_class == ClaimClass.OBSERVATION

    prop = Proposal(
        operation=Operation.RANK,
        measure=Measure.PUBLISHED_YOY,
        scope_text="top 5 states in Sep 2026",
        period_phrases=("September 2026",),
        candidate_categories=("CPI (General)",),
        candidate_geographies=(),
        candidate_sectors=("Combined",),
        requested_output="top 5",
    )
    assert prop.operation == Operation.RANK

    plan = PlanV1.from_dict(_sample_plan_dict())
    obls = derive_obligations(plan.operation, plan.scope, plan.parameters)
    assert "publisher_source_replay" in obls

    gate = GateDecision(
        status=ResolutionStatus.ANSWERED,
        satisfied_obligations=obls,
        unmet_obligations=(),
        reasons=(),
    )
    rr = ResearchResult(
        schema_version="1",
        status=gate.status,
        plan_v1=plan,
        answer="Verified.",
        rows=(),
        coverage=None,
        receipts=(),
        citations=(ev,),
        unresolved=(),
    )
    assert rr.to_dict()["status"] == "answered"
