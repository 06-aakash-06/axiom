"""Check that reportable calculations answer the confirmed scope and bind their operands."""
from dataclasses import replace

from src.axiom.data import shift
from src.axiom.dataset_qualification import Status, assess_vintage
from src.axiom.graph import Obligation
from src.axiom.investigation_contracts import Objective, Purpose
from src.axiom.investigation_tools import TOOL_ERRORS, VerifiedOperands
from src.axiom.semantic_evidence import (
    AnnualChangeRequest, ComparatorRequest, ComparisonRequest, verify_annual_change,
    verify_comparator, verify_observed_relationship,
)
from src.axiom.semantic_ontology import series_id


def verify_result(tools, call):
    """Replay a result against this run's verified source calls and scoped contract."""
    try:
        return _verify_result(tools, call)
    except TOOL_ERRORS:
        return False


def _verify_result(tools, call):
    discovery = tools.discovery
    if (discovery is None or discovery.query != tools.graph_query
            or tools.history.get(call.action) is not call or not call.success
            or not any(row is call for row in tools.trace)
            or not call.id.endswith("-" + tools.run_id)):
        return False

    action, _, key = call.action.partition(" ")
    if action == "relate":
        refs = tuple(key.split())
        parents = {row.id: row for row in tools.history.values()}
        if (len(refs) != 2 or refs != call.dependencies
                or any(ref not in tools.movements or ref not in parents for ref in refs)
                or any(not verify_result(tools, parents[ref]) for ref in refs)):
            return False
        operands = VerifiedOperands({r: c.result for r, c in tools.observations.items() if c.success})
        return verify_observed_relationship(*(tools.movements[ref] for ref in refs), call.result, operands)

    candidate = tools.candidates().get(key)
    target = tools.request.target
    is_comparator = action == "decompose"
    if is_comparator and target.dataset != "cpi":
        return False
    native = replace(target, unit="index_point") if is_comparator else target
    obligation = Obligation.COMPARATORS if is_comparator else Obligation.MOVEMENT
    if (candidate is None or not candidate.requests or candidate.obligation != obligation
            or any(series_id(r) != candidate.series for r in candidate.requests)):
        return False
    direct = candidate.series == series_id(native)
    if direct:
        if candidate.permitted_use != "direct_native_calculation" or candidate.qualification.status != Status.DIRECT:
            return False
    elif (is_comparator or tools.request.purpose != Purpose.CONTEXT or not candidate.path
          or candidate.path[-1].destination != candidate.series
          or candidate.permitted_use != "contextual_same_series_calculation"
          or candidate.qualification.status != Status.CONTEXT):
        return False

    baseline, reference = (replace(candidate.requests[0], period=period) for period in discovery.query.periods)
    requests = (baseline, reference)
    if is_comparator or (action == "annual" and reference.unit != "percent_yoy"):
        requests = tuple(dict.fromkeys((*requests, *(replace(r, period=shift(r.period, -12))
                                                      for r in requests))))
    expected_candidate = (tuple(sorted(requests, key=lambda r: r.period)) if is_comparator
                          else (baseline, reference))
    if candidate.requests != expected_candidate:
        return False
    if is_comparator:
        requests = expected_candidate

    calls = [tools.observations.get(r) for r in requests]
    if any(c is None or not c.success or c.verification != "source_replayed"
           or not c.id.endswith("-" + tools.run_id)
           or not any(row is c for row in tools.trace) for c in calls):
        return False
    if tuple(c.id for c in calls) != call.dependencies:
        return False
    rows = tuple(c.result for c in calls)
    if any(row.series != tools.data.series(r) or row.period != r.period
           or row.observed != row.expected for r, row in zip(requests, rows, strict=True)):
        return False
    if assess_vintage(rows, tools.request.vintage)[1].status != Status.DIRECT:
        return False
    operands = VerifiedOperands(dict(zip(requests, rows, strict=True)))
    if action == "observe":
        return call.result == rows
    if action == "compare":
        operation = "difference" if reference.unit == "percent_yoy" else "percent_change"
        expected = ComparisonRequest(reference, baseline, operation)
        return (tools.movements.get(call.id) == expected and
                call.result == operands.compare(reference, baseline, operation))
    if action == "annual":
        expected = AnnualChangeRequest(reference, baseline)
        return tools.movements.get(call.id) == expected and verify_annual_change(expected, call.result, operands)
    return is_comparator and verify_comparator(
        ComparatorRequest(baseline, reference, tools.request.vintage), call.result, operands)


def assess_completeness(request, findings, discovery, gaps, termination):
    """Evaluate objective obligations from verified findings and named gaps."""
    obligations = {}

    def record(name, entries=(), *, satisfied=None, reason):
        refs = list(dict.fromkeys(item["result_id"] for item in entries))
        fulfilled = bool(refs) if satisfied is None else satisfied
        obligations[name] = {"status": "satisfied" if fulfilled else "unresolved", "result_ids": refs,
                             "reason": None if fulfilled else reason}

    record("scoped_discovery", satisfied=discovery is not None, reason="Scoped graph discovery is required.")
    if request.objective == Objective.GAPS:
        record("evidence_requirements", satisfied=discovery is not None and bool(gaps),
               reason="Report a scoped coverage or evidence gap.")
    else:
        headline = [item for item in findings["headline"] if item["operation"] != "observations"
                    and item.get("rate_kind") != "derived_from_native_levels"]
        record("native_movement", headline, reason="Verify the requested statistic over both ordered periods.")
    if (request.objective in {Objective.MOVEMENT, Objective.MECHANISM}
            and request.target.dataset == "cpi" and request.target.unit == "percent_yoy"):
        record("mechanical_comparators", findings["mathematical"],
               reason="Verify both current indexes and their prior-year comparators.")
    if request.objective in {Objective.COMPARE, Objective.DIVERGENCE}:
        relations = [item for item in findings["relationships"]
                     if any(item[side]["series"].dataset == request.target.dataset
                            and series_id(item[side]["series"]) == series_id(request.target)
                            for side in ("left", "right"))]
        record("qualified_comparison", relations,
               reason="Verify a descriptive relationship involving the target and a qualified counterpart.")
    if request.objective == Objective.MECHANISM or request.mechanism:
        record("mechanism_identification",
               reason="Establish channel-specific exposure, timing and controls for alternative explanations.")
    if request.constraints:
        record("unresolved_scope_constraints", reason="Resolve the stated scope constraints.")
    missing = [name for name, row in obligations.items() if row["status"] != "satisfied"]
    has_findings = any(findings.values())
    addressed = not missing and termination == "model_finished"
    if termination == "model_unavailable":
        status = "execution_failure"
    elif addressed:
        status = "supported_findings"
    elif "mechanism_identification" in missing and (has_findings or discovery is not None):
        status = "insufficient_mechanism_evidence"
    elif has_findings:
        status = "partial_findings"
    elif termination in {"round_budget", "tool_budget", "no_progress"}:
        status = "execution_failure"
    else:
        status = "bounded_abstention"
    return {"status": status, "objective_addressed": addressed, "obligations": obligations,
            "missing_obligations": missing, "evidence_gaps": gaps}
