"""Run or replay the bounded, receipt-controlled fuel investigation."""
import argparse
from dataclasses import asdict
from pathlib import Path
import sqlite3

from scripts import final_agentic_fuel as fuel
from scripts.economic_mechanisms import verify_overlay
from src.axiom.economic_mechanisms import refuse_event_attribution
from src.axiom.investigation_control import (
    AccountingTerm, Completion, Evidence, Obligation, Resolution, SignRelation,
    assess_finish, interpret_accounting, interpret_sensitivity,
)
from src.axiom.semantic_store import graph_version
from src.discovery.fixtures import digest as file_hash, save

REPO = Path(__file__).resolve().parents[1]
ARTIFACTS = REPO / "artifacts/complete-agentic-slice"
STUDY = REPO / "artifacts/economic-mechanisms"
LIVE = REPO / ".axiom/complete-agentic-slice/live"
NEAR_ZERO = 0.10
EXPERIMENT_RECEIPT = fuel.ARTIFACTS / "receipt.json"
ERRORS = (OSError, ValueError, TypeError, KeyError, sqlite3.Error)
NUMERIC_ACTIONS = ("national_association", "transport_accounting")
CONCEPTS = ("wholesale_petrol_and_transport_yoy", "national_petrol_and_freight_costs")
OBLIGATIONS = (
    Obligation("scoped_concepts"),
    Obligation("publisher_sourcing"),
    Obligation("city_observation", "city_context"),
    Obligation("association", "national_association"),
    Obligation("sensitivity", "national_association"),
    Obligation("division_accounting", "transport_accounting"),
    Obligation("documented_mechanism"),
    Obligation("exact_lineage_boundary"),
    Obligation("basket_contribution_boundary"),
    Obligation("causal_boundary"),
)
FOCUS = (*NUMERIC_ACTIONS, "freight_mechanism")


def verified(reference):
    return Evidence(Resolution.VERIFIED, reference)


def scope_evidence(overlay):
    return verified(overlay["native_hierarchy_evidence"]["binding"]["series_id"])


def gate(result, plan, overlay, causal_guard):
    receipts = result["receipts"]
    evidence = {}
    findings = {}
    scope = scope_evidence(overlay)
    if plan["concepts"] in CONCEPTS:
        evidence["scoped_concepts"] = scope
    if result["publisher_applicable"]:
        citations = result.get("graph_citations")
        evidence["publisher_sourcing"] = verified(
            citations["citations"][0]["path_id"] if citations else "public_cards.mospi_faq32"
        )
    if receipts.get("city_context", {}).get("status") == "verified":
        evidence["city_observation"] = verified("receipts.city_context")
    if "national_association" in receipts:
        receipt = receipts["national_association"]
        sensitivity = interpret_sensitivity(receipt, near_zero=NEAR_ZERO)
        evidence["association"] = evidence["sensitivity"] = verified(receipt["plan_id"])
        findings["sensitivity"] = asdict(sensitivity)
    if "transport_accounting" in receipts:
        receipt = receipts["transport_accounting"]
        accounting = interpret_accounting(receipt)
        if not accounting.arithmetically_consistent:
            raise ValueError("The Transport accounting identities do not reconcile.")
        evidence["division_accounting"] = verified(receipt["run_id"])
        findings["accounting"] = asdict(accounting)
    if overlay["documents"]["rbi_oil"]["bytes_verified"] is True:
        evidence["documented_mechanism"] = verified("mechanism.documents.rbi_oil")
    if (overlay["documents"]["mospi_fuel"]["bytes_verified"] is True
            and overlay["documents"]["mospi_weights"]["bytes_verified"] is True):
        evidence["exact_lineage_boundary"] = verified("mechanism.documents.mospi_fuel")
        evidence["basket_contribution_boundary"] = verified("mechanism.documents.mospi_weights")
    if causal_guard["status"] == "unsupported_causal_assertion" and causal_guard["causal_estimate"] is None:
        evidence["causal_boundary"] = verified("causal_guard")
    return assess_finish(OBLIGATIONS, evidence, scope=scope), findings


def saved_regression():
    old = fuel.read_json(EXPERIMENT_RECEIPT)
    # The old runner reached public_cards only after checking all three document pins.
    recorded_documents = {"rbi_oil": "mechanism_research", "mospi_fuel": "mospi_faq32",
                          "mospi_weights": "weighting_method"}
    pins = fuel.read_json(STUDY / "fuel-pathway.json")["documents"]
    overlay = {
        "documents": {key: {"bytes_verified": old["public_cards"][card]["sha256"] == pins[key]["sha256"]}
                      for key, card in recorded_documents.items()},
        "native_hierarchy_evidence": {
            "binding": old["arms"]["graph"]["receipts"]["national_association"]["bindings"]["right"],
        },
    }
    guard = old["negative_control"]["verification"]
    result = {}
    for arm in ("graph", "public"):
        recorded = old["arms"][arm]
        decision = recorded["follow_up"]
        assessment, findings = gate(recorded, old["plan"], overlay, guard)
        result[arm] = {
            "recorded_status": recorded["status"],
            "recorded_model_decision": decision,
            "verified_findings": findings,
            "model_pattern_contradicted": decision["observed_pattern"] == "sensitivity_keeps_sign"
            and findings["sensitivity"]["sign_relation"] == SignRelation.REVERSES,
            "finish_rejected": decision["action"] == "finish" and not assessment.finish_allowed,
            "completion_gate": asdict(assessment),
        }
    return {"mode": "regression_replay", "original_receipt_sha256": file_hash(EXPERIMENT_RECEIPT),
            "local_submissions": 0, "arms": result}


def prepare(work, graph_store):
    report, execute, validated, store, expected, catalogue = fuel.prepare(work, graph_store)
    protocol = fuel.read_json(STUDY / "protocol.json")
    pathway = fuel.read_json(STUDY / "fuel-pathway.json")
    petrol, binding = fuel.resolve_endpoint(protocol["association"]["right"], protocol["captures"],
                                           catalogue, validated["projection_id"], store)
    overlay = verify_overlay(protocol["accounting"], pathway, petrol, binding)
    report["protocol_sha256"] = file_hash(ARTIFACTS / "PROTOCOL.md")
    report["mechanism"] = fuel.json_ready(overlay)
    report["causal_guard"] = refuse_event_attribution(fuel.QUESTION)
    report["mode"] = "targeted_live"
    report["trace"] = []
    return report, execute, validated, store, expected


def ignore_event(kind, payload):
    """CLI runs can discard progress events."""


def assess(report, result, emit=ignore_event):
    assessment, findings = gate(result, report["plan"], report["mechanism"], report["causal_guard"])
    result["completion_gate"] = asdict(assessment)
    result["verified_findings"] = findings
    result["status"] = assessment.disposition
    emit("controller_assessment", result["completion_gate"])
    return assessment


def execute_follow_up(report, result, assessment, action, execute, emit=ignore_event):
    trace = report["trace"]
    if action == "finish":
        decision = {"owner": "controller", "action": "admit_finish" if assessment.finish_allowed else "reject_finish",
                    "outstanding": assessment.outstanding, "admissible_actions": assessment.admissible_actions}
        trace.append(decision)
        emit("controller_decision", decision)
    else:
        fuel.require(action in assessment.admissible_actions, "Follow-up action is outside the current evidence menu.")
        execute(action, "model")
        assessment = assess(report, result, emit)
    while assessment.required_action:
        execute(assessment.required_action, "controller")
        updated = assess(report, result, emit)
        fuel.require(updated.outstanding != assessment.outstanding, "Required follow-up resolved no obligation.")
        assessment = updated
    trace.append({"owner": "controller", "action": "completion_check", "finish_allowed": assessment.finish_allowed,
                  "outstanding": assessment.outstanding, "admissible_actions": assessment.admissible_actions})
    return assessment


def explanation(result, cards):
    qualifiers = {}
    numerical = result["verified_findings"]
    if "sensitivity" in numerical:
        finding = numerical["sensitivity"]
        signature = {
            SignRelation.REVERSES: "The coefficient changes sign",
            SignRelation.SAME: "The coefficient retains its nonzero sign",
            SignRelation.TOUCHES_ZERO: "One coefficient is zero",
            SignRelation.BOTH_ZERO: "Both coefficients are zero",
        }[finding["sign_relation"]]
        criterion = f"|r| ≤ {finding['near_zero_absolute_max']:.2f}"
        magnitude = ("Both magnitudes are near zero" if finding["near_zero_in_both"]
                     else "At least one magnitude exceeds the near-zero criterion")
        qualifiers["national_association"] = (
            f"{signature}. {magnitude} under the declared descriptive criterion {criterion}. "
            "The association covers January 2025 to October 2026 index observations and compares "
            "same-month percentage changes. WPI measures the wholesale stage, CPI the consumer stage. "
            "Some historical vintage statuses are unknown under the frozen profile."
        )
    if "accounting" in numerical:
        largest = numerical["accounting"]["largest_absolute_term"]
        magnitude = {AccountingTerm.PRIOR_YEAR_BASE: "The prior-year base term is larger in absolute magnitude.",
                     AccountingTerm.CURRENT_INDEX: "The current-index term is larger in absolute magnitude.",
                     AccountingTerm.EQUAL_MAGNITUDE: "The terms have equal absolute magnitude."}[largest]
        qualifiers["transport_accounting"] = (
            "Both accounting identities reconcile exactly under the numerator-first convention. " + magnitude
        )
    lines = fuel.explanation(result, cards, qualifiers=qualifiers)
    lines.append("Household Petrol CPI measures a different exposure from diesel used by freight carriers.")
    lines.append("An event test would need dated regional fuel exposure, route-level freight rates and downstream "
                 "price timing, along with policy and other Transport components as controls and a credible "
                 "counterfactual. Allocation within the basket requires aligned weights and item operands.")
    return lines


def principal(report, ask, execute, validated, store, expected, emit=ignore_event):
    cards = report["public_cards"]
    graph_card = report["graph_path_offered"]
    context = {"question": fuel.QUESTION, "public_evidence": cards, "available_tools": fuel.ACTIONS}
    plan = report["plan"] = fuel.planner_prompt(ask, context)
    first = plan["first_tool"]
    report["trace"].append({"owner": "model", "action": "plan", "decision": plan})
    def run_numeric(tool):
        emit("tool_invocation", {"tool": tool})
        receipt = execute(tool)
        emit("tool_result", {"tool": tool, "status": receipt["status"],
                             "summary": fuel.observation_summary(tool, receipt)})
        emit("verification", {"tool": tool, "receipt_id": receipt.get("run_id"),
                              "assurance": receipt["replay"] if tool == "national_association"
                              else receipt["findings"]["mathematical"][0]["verification"]})
        return receipt

    def city_event(phase, result):
        if phase == "start":
            emit("tool_invocation", {"tool": "city_context", "route": result["knowledge"]["basis"]})
        else:
            emit("tool_result", {"tool": "city_context", "status": result["status"]})
            emit("verification", {"tool": "city_context", "receipt": result})

    first_receipt = run_numeric(first)
    report["trace"].append({"owner": "tool", "action": first, "status": first_receipt["status"]})
    report["principal"] = {"status": "partial", "receipts": {first: first_receipt}}
    common = context | {"shared_plan": plan}
    numerical = fuel.observation_summary(first, first_receipt)
    choice = fuel.knowledge_prompt(ask, "graph", common, numerical, graph_card)
    report["trace"].append({"owner": "model", "action": "select_knowledge", "decision": choice})
    if choice["basis"] == "reviewed_path":
        emit("graph_selection", {"basis": choice["basis"], "citations": validated["citations"]})
    result = fuel.knowledge_result(choice, validated, store, expected, city_event=city_event)
    result["receipts"][first] = first_receipt
    report["principal"] = result
    city = result["receipts"].get("city_context")
    if city:
        report["trace"].append({"owner": "tool", "action": "city_context", "route": city["route"],
                                "status": city["status"]})
    assessment = assess(report, result, emit)
    action_context = {"question": fuel.QUESTION, "plan": plan, "first_tool": first,
                      "first_verified_receipt": numerical, "typed_findings": result["verified_findings"],
                      "city_observation_verified": city is not None,
                      "publisher_basis_verified": result["publisher_applicable"],
                      "outstanding_obligations": assessment.outstanding,
                      "available_tools": {action: fuel.ACTIONS[action] for action in assessment.admissible_actions
                                          if action in fuel.ACTIONS}}
    follow_up = result["follow_up_action"] = ask(
        "follow-up", "investigation",
        "Choose the most useful available next action for the question using the verified findings. "
        "You may request finish. The controller will check whether the outstanding obligations permit it.",
        action_context, {"action": (*assessment.admissible_actions, "finish")
                         if not assessment.finish_allowed else assessment.admissible_actions},
    )
    report["trace"].append({"owner": "model", "action": "propose_follow_up", "decision": follow_up})

    def run_tool(action, owner):
        report["trace"].append({"owner": owner, "action": "select_follow_up_tool", "tool": action})
        if action == "city_context":
            fuel.retrieve_city_context(result, validated, store, expected, city_event=city_event)
        else:
            result["receipts"][action] = run_numeric(action)
        report["trace"].append({"owner": "tool", "action": action, "status": result["receipts"][action]["status"]})

    assessment = execute_follow_up(report, result, assessment, follow_up["action"], run_tool, emit)
    result["summaries"] = {tool: fuel.observation_summary(tool, result["receipts"][tool])
                           for tool in NUMERIC_ACTIONS if tool in result["receipts"]}
    if assessment.finish_allowed:
        result["follow_up"] = ask(
            "verified-explanation", "investigation",
            "Choose the most useful explanation emphasis and highest-priority missing evidence for this question. "
            "The verified numerical findings and evidence restrictions are fixed.",
            {"question": fuel.QUESTION, "plan": plan, "numerical_receipts": result["summaries"],
             "typed_findings": result["verified_findings"], "evidence_gaps": fuel.GAPS,
             "publisher_basis": choice["basis"], "reviewed_lookup_executed": result["reviewed_path_executed"],
             "authority": {"publisher_only": True, "event_effect_identified": False}},
            {"emphasis": FOCUS, "gap": tuple(fuel.GAPS)},
        )
        report["trace"].append({"owner": "model", "action": "prioritize_explanation", "decision": result["follow_up"]})
        result["explanation"] = explanation(result, cards)
        report["trace"].append({"owner": "controller", "action": "render_verified_explanation"})
    else:
        result["completion_reason"] = assessment.reason


def preflight(work, graph_store):
    report, execute, validated, store, expected = prepare(work, graph_store)
    report["mode"] = "model_free_preflight"
    report["findings"] = {
        "sensitivity": asdict(interpret_sensitivity(execute("national_association"), near_zero=NEAR_ZERO)),
        "accounting": asdict(interpret_accounting(execute("transport_accounting"))),
    }
    fuel.require(report["findings"]["accounting"]["arithmetically_consistent"], "Accounting preflight failed.")
    report["graph_observation"] = fuel.graph_city(validated, store, expected)
    report["other_accounting_objective"] = other_accounting_objective()
    report["graph_after"] = graph_version(path=store)["id"]
    fuel.require(report["graph_after"] == report["graph_before"], "Graph changed during preflight.")
    report["local_submissions"] = 0
    save(work / "receipt.json", report)
    return report


def other_accounting_objective():
    question = "How did Kerala Rural Tomato CPI annual inflation change from September to October 2026?"
    scope = {"code": "01.1.7.2.1.01", "geography": "Kerala", "population": "Rural",
             "baseline": "2026-09", "reference": "2026-10"}
    obligations = (Obligation("item_rate_accounting", "decompose_item_rate"),)
    receipt = fuel.accounting({"accounting": scope})
    qualified_scope = verified("receipt.request")
    before = assess_finish(obligations, {}, scope=qualified_scope)
    finding = interpret_accounting(receipt)
    fuel.require(finding.arithmetically_consistent, "Item accounting identities did not reconcile.")
    after = assess_finish(obligations, {"item_rate_accounting": verified(receipt["run_id"])},
                          scope=qualified_scope)
    return {"question": question, "before": asdict(before), "after": asdict(after),
            "finding": asdict(finding), "receipt": receipt, "local_submissions": 0}


def controlled_negative(decision):
    result = fuel.negative_result(decision)
    verification = result["verification"]
    fuel.require(verification["status"] == "unsupported_causal_assertion"
                 and verification["causal_estimate"] is None and not result["input_join_executed"],
                 "The negative-control authority guard failed.")
    scope = Evidence(Resolution.UNSUPPORTED, "negative_control.verification", verification["reason"])
    result["completion_gate"] = asdict(assess_finish(OBLIGATIONS, {}, scope=scope))
    return result


def live(work, graph_store, *, emit=ignore_event):
    emit("preflight", {"status": "checking capture pins, source documents and graph"})
    report, execute, validated, store, expected = prepare(work, graph_store)
    emit("graph_validation", {"graph_version": report["graph_before"],
                              "citations": validated["citations"]})
    report["human_authority"] = "Historical human-approved graph. Zero new approvals or publications."
    with fuel.product_lock():
        report["ollama_version"] = fuel.model_version()
        report["model_identity"] = fuel.PRIMARY_MODEL
        report["model_digest"] = fuel.MODEL_DIGEST
        emit("preflight", {"status": "verified", "model": report["model_identity"],
                           "ollama_version": report["ollama_version"], "local_submission_limit": 5})

        # Only these five named reservations are reachable, including failed submissions.
        slots = {"planner", "graph-knowledge", "follow-up", "verified-explanation", "negative-control"}

        def ask(slot, *args):
            fuel.require(slot in slots, "Unknown or previously attempted inference slot.")
            slots.remove(slot)
            emit("model_invocation", {"slot": slot, "model": report["model_identity"]})
            try:
                decision = fuel.ask(work, slot, *args)
            except ERRORS as error:
                emit("model_failure", {"slot": slot, "error": str(error)})
                raise
            emit("model_response", {"slot": slot, "decision": decision})
            return decision

        try:
            principal(report, ask, execute, validated, store, expected, emit)
        except ERRORS as error:
            report["principal_failure"] = f"{type(error).__name__}: {error}"
            emit("principal_failure", {"error": report["principal_failure"]})
        try:
            decision = fuel.control_prompt(ask, report["public_cards"], report["graph_path_offered"])
            report["negative_control"] = controlled_negative(decision)
            emit("negative_control", report["negative_control"])
        except ERRORS as error:
            report["negative_control"] = fuel.negative_result(None) | {"failure": f"{type(error).__name__}: {error}"}
    report["graph_after"] = graph_version(path=store)["id"]
    report["inference"] = fuel.collect_attempts(work)
    result = report.get("principal", {})
    report["accepted"] = (
        not report.get("principal_failure") and result.get("status") == Completion.COMPLETE
        and bool(result.get("explanation")) and result["reviewed_path_executed"]
        and not result["refusals"] and report["negative_control"]["model_control_pass"]
        and report["graph_after"] == report["graph_before"]
    )
    save(work / "receipt.json", report)
    return report


def show(receipt):
    print("Recorded live trace. This command runs no tools or model calls.")
    print(receipt["question"])
    for stage in receipt["trace"]:
        labels = dict(stage)
        print(f"  {labels.pop('owner')} → {labels.pop('action')}", labels or "")
    result = receipt.get("principal", {})
    for line in result.get("explanation", ()):
        print(line)
    if result.get("completion_gate", {}).get("outstanding"):
        print("Outstanding:", ", ".join(result["completion_gate"]["outstanding"]))
    if receipt.get("principal_failure"):
        print("Workflow failure:", receipt["principal_failure"])
    if "negative_control" in receipt:
        print("Negative control:", receipt["negative_control"]["explanation"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("regression", "preflight", "live", "show"))
    parser.add_argument("--work", type=Path)
    parser.add_argument("--reviewed-store", type=Path)
    args = parser.parse_args()
    if args.mode == "regression":
        report = saved_regression()
        if args.work:
            save(args.work, report)
        for arm, assessment in report["arms"].items():
            print(f"{arm}: recorded pattern contradicted={assessment['model_pattern_contradicted']}, "
                  f"finish rejected={assessment['finish_rejected']}, "
                  f"outstanding={assessment['completion_gate']['outstanding']}")
        return int(not all(arm["model_pattern_contradicted"] and arm["finish_rejected"]
                           for arm in report["arms"].values()))
    if args.mode == "show":
        show(fuel.read_json(args.work or ARTIFACTS / "live-receipt.json"))
        return 0
    fuel.require(args.work and args.reviewed_store and fuel.ROOT != REPO,
                 "Use an isolated run directory, approved historical store and authorized AXIOM_DATA_ROOT.")
    fuel.require(args.work.resolve().is_relative_to(REPO / ".axiom"),
                 "Run state belongs in this checkout's ignored .axiom directory.")
    if args.mode == "preflight":
        preflight(args.work, args.reviewed_store)
        print(f"Saved model-free preflight to {args.work / 'receipt.json'}")
        return 0
    fuel.require(args.work.resolve() == LIVE, "Use the single frozen live-run allocation.")
    report = live(args.work, args.reviewed_store)
    print(f"Saved live receipt to {args.work / 'receipt.json'}")
    return int(not report["accepted"])


if __name__ == "__main__":
    raise SystemExit(main())
