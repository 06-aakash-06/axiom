"""Run a bounded model-led investigation over qualified frozen evidence."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, is_dataclass, replace
from fractions import Fraction
import json
from pathlib import Path
import re
from time import perf_counter_ns

from src.axiom.data import QueryError
from src.axiom.datasets import Observation, Request
from src.axiom.factual_semantics import aliases, normalize
from src.axiom.graph import CatalogueGraph
from src.axiom.semantic_ontology import MAPPING, SUBJECTS, Relation, Review
from src.axiom.investigation_contracts import (
    Budget, InvestigationRequest, InvestigationSession, Objective, Purpose, parse_request, resolve_native,
)
from src.axiom.investigation_tools import AvailableSources, InvestigationTools
from src.axiom.semantic_evidence import AnnualChange, ComparatorResult, ObservedRelationship
from src.discovery.model import MODELS, Ollama, ProposalProvider


PLANS = ("discover_scope", "establish_movement", "test_context", "check_comparators",
         "examine_divergence", "inspect_gaps", "finish", "abstain")
SCHEMA = {
    "type": "object",
    "properties": {
        "plan": {"type": "string", "enum": list(PLANS)},
        "calls": {"type": "array", "maxItems": 6, "items": {"type": "string"}},
        "findings": {"type": "array", "maxItems": 12, "items": {"type": "string"}},
    },
    "required": ["plan", "calls", "findings"],
    "additionalProperties": False,
}


def encode(value):
    if isinstance(value, Observation):
        return {**vars(value), "id": value.id}
    if isinstance(value, Fraction):
        return str(value)
    if is_dataclass(value):
        return vars(value)
    raise TypeError(type(value).__name__)


def prompt(tools, remaining, error):
    r = tools.request
    candidates = []
    for key, candidate in tools.candidates().items():
        series = tools.graph.ontology.nodes[candidate.series]
        native = series.request
        candidates.append([
            key, series.label, native.dataset, native.geography, native.unit, native.frequency,
            candidate.obligation, "eligible" if tools.allowed(candidate) else "excluded",
        ])
    attempts = []
    for action, call in tools.history.items():
        if not call.success:
            attempts.append([call.id, action, "failed", call.error])
        elif action not in {"discover", "gaps"}:
            result = call.result
            value = getattr(result, "value", None)
            if isinstance(result, ComparatorResult):
                value = {"current_index_pp": float(result.numerator_effect_pp),
                         "prior_year_index_pp": float(result.denominator_effect_pp)}
            if isinstance(result, ObservedRelationship):
                value = result.alignment
            if isinstance(value, Fraction):
                value = float(value)
            attempts.append([call.id, action, "verified", value])
    context = {
        "scope": {**asdict(r), "label": tools.target.label}, "rounds_remaining": remaining,
        "candidates": candidates, "available_actions": tools.actions()[:90], "prior_results": attempts,
        "gaps": tools.gaps(), "last_error": error,
    }
    return (
        "Plan one round of an official economic investigation. Return JSON with plan, calls, findings. "
        "Use discover first to resolve qualified candidates. Choose up to six exact action strings from "
        "available_actions, with findings empty. Independent selections in one batch can run in parallel. "
        "compare returns a native movement (percentage-point difference for published annual rates, relative "
        "change for levels). annual compares annual rates over the window (derived for levels). decompose "
        "tests the mechanical prior-year comparator explanation. relate compares two completed movements "
        "of the same family, preserving market and geographic differences. For divergence involving a "
        "published annual rate use annual for each side and then relate. For mechanisms, inspect relevant "
        "qualified context and consider decompose for CPI annual changes. Choose relevant candidates based on "
        "subject, geography and measure. Establish a native headline where possible. If a tool fails, change "
        "strategy using the verified results and gaps. Finish with calls empty and findings containing only "
        "the completed verified result IDs tN to report. If no publishable evidence exists, abstain with both "
        "arrays empty. Include the most useful verified IDs, including relevant context and comparator effects. "
        "Do not produce numerical, causal or forecasting prose. "
        + json.dumps(context, separators=(",", ":"))
    )


def proposal(raw, batch):
    obj = json.loads(raw)
    if not isinstance(obj, dict) or set(obj) != set(SCHEMA["required"]) or obj["plan"] not in PLANS:
        raise QueryError("Model returned an invalid structured proposal.")
    calls, findings = (obj[key] for key in ("calls", "findings"))
    for values, limit in ((calls, batch), (findings, 12)):
        if (not isinstance(values, list) or len(values) > limit
                or any(not isinstance(item, str) or not item or len(item) > 80 for item in values)):
            raise QueryError("Model returned invalid tool or finding references.")
    if obj["plan"] == "finish" and not calls and findings:
        return obj
    if obj["plan"] == "abstain" and not calls and not findings:
        return obj
    if obj["plan"] in PLANS[:-2] and calls and not findings:
        return obj
    raise QueryError("Select tools for a planning round or findings for a terminal round.")


def observation_record(row):
    return {"id": row.id, "series": row.series, "period": row.period, "value": row.value,
            "source": row.source, "locators": row.locators, "publication_status": row.publication_status,
            "edition": row.edition, "vintage": row.vintage, "status_sources": row.status_sources,
            "method": row.method, "observed": row.observed, "expected": row.expected}


def render_finding(result):
    if isinstance(result, ComparatorResult):
        return ("mathematical", {
            "unit": "percentage_point", "convention": result.convention, "authority": result.authority,
            "baseline_derived_rate": result.baseline_yoy, "reference_derived_rate": result.reference_yoy,
            "current_index_effect": result.numerator_effect_pp, "prior_year_index_effect": result.denominator_effect_pp,
            "derived_rate_change": result.total_pp,
        }, result.operands)
    if isinstance(result, ObservedRelationship):
        left, right = (render_finding(movement) for movement in (result.left, result.right))
        return ("relationships", {"observed_direction": result.alignment, "left": left[1], "right": right[1],
                                  "limitations": result.edge.limitations}, (*left[2], *right[2]))
    if isinstance(result, tuple):
        return ("native", {"operation": "observations", "unit": result[0].series.unit,
                           "series": result[0].series}, result)
    rows = (result.baseline, result.reference)
    body = {"operation": result.operation, "unit": result.unit, "value": result.value,
            "series": result.reference.series}
    if isinstance(result, AnnualChange):
        body.update({"rate_kind": result.rate_kind, "baseline_annual_rate": result.baseline_rate,
                     "reference_annual_rate": result.reference_rate})
        rows += tuple(calc.baseline for calc in result.lag_comparisons)
    return "native", body, rows


def bind_findings(tools, references):
    verified = {call.id: call for call in tools.history.values()
                if call.success and call.verification in {"source_replayed", "calculation_replayed"}}
    if any(ref not in verified for ref in references):
        raise QueryError("Findings must reference successful verified publishable tool results.")
    findings = {name: [] for name in ("headline", "mathematical", "contextual", "relationships")}
    sources = {}
    for ref in dict.fromkeys(references):
        call = verified[ref]
        kind, body, observations = render_finding(call.result)
        if kind == "native":
            kind = "headline" if observations[0].series == tools.target else "contextual"
        findings[kind].append({"result_id": ref, **body, "observation_ids": [row.id for row in observations]})
        sources.update((row.id, observation_record(row)) for row in observations)
    return findings, tuple(sources.values())


def assess_hypotheses(tools, references):
    if tools.discovery is None:
        return []
    comparisons = {call.result.reference.series: call for call in tools.history.values()
                   if call.id in references and call.success and call.action.startswith("compare ")}
    assessments = []
    for hypothesis in tools.discovery.hypotheses:
        edge = hypothesis.path[-1].edge
        record = {"id": edge.id, "proposal": edge.rationale, "status": "insufficient_mechanism_evidence",
                  "remaining_evidence": hypothesis.missing_evidence, "limitations": edge.limitations,
                  "result_ids": []}
        # The graph already constrained the path and geographical authority.
        # Compare only a descriptive contemporaneous implication of its native
        # upstream crude and downstream pump series, never the wider mechanism.
        if edge.subject == "concept:crude_petroleum":
            upstream = [c for s, c in comparisons.items() if s.dataset == "wpi" and s.concept == "crude_petroleum"]
            downstream = [c for s, c in comparisons.items()
                          if s.dataset == "ppac" and "concept:" + s.concept == edge.object]
            if len(upstream) == len(downstream) == 1:
                a, b = upstream[0], downstream[0]
                if a.result.value > 0:
                    record["status"] = ("consistent_with_simple_contemporaneous_implication"
                                        if b.result.value > 0 else "simple_contemporaneous_increase_unsupported")
                    record["implication"] = "Rising national crude WPI accompanies a rise in the qualified local pump series."
                    record["result_ids"] = [a.id, b.id]
        assessments.append(record)
    if tools.request.mechanism:
        assessments.append({"proposal": tools.request.mechanism, "status": "insufficient_mechanism_evidence",
                            "remaining_evidence": tools.gaps()["mechanism"], "result_ids": []})
    return assessments


def investigate(request: InvestigationRequest, *, provider: ProposalProvider | None = None,
                budget=Budget(), session: InvestigationSession | None = None,
                source_factory=AvailableSources):
    if not isinstance(budget, Budget):
        raise QueryError("Use a typed investigation budget.")
    started = perf_counter_ns()
    tools = InvestigationTools(request, budget, source_factory=source_factory)
    # Validate a specified economic concept before the first model call.
    if request.concept is not None:
        graph = CatalogueGraph(request.target, tools.data)
        validate_concept(graph, request)
    model = provider if provider is not None else Ollama(MODELS[1])
    termination, error, stagnant = "round_budget", None, 0
    rounds, references = [], []
    with ThreadPoolExecutor(max_workers=budget.workers) as executor:
        for index in range(budget.rounds):
            before = len(tools.trace)
            entry = {"round": index + 1, "tool_start": before}
            rounds.append(entry)
            try:
                asked = perf_counter_ns()
                call = model.propose(prompt(tools, budget.rounds - index, error), SCHEMA)
                entry["model"] = asdict(call)
            except (OSError, ValueError, KeyError, TimeoutError) as exc:
                entry["error"] = str(exc)
                entry["model_elapsed_ns"] = perf_counter_ns() - asked
                termination = "model_unavailable"
                break
            error = None
            try:
                decision = proposal(call.response, budget.batch)
                entry["proposal"] = decision
                if decision["plan"] == "finish":
                    bind_findings(tools, decision["findings"])
                    references = decision["findings"]
                    termination = "model_finished"
                    break
                if decision["plan"] == "abstain":
                    termination = "model_abstained"
                    break
                tools.execute(decision["calls"], executor)
            except QueryError as exc:
                error = entry["error"] = str(exc)
                if "budget" in error and "Tool budget" in error:
                    termination = "tool_budget"
                    break
            except ValueError as exc:
                error = entry["error"] = f"Malformed model JSON: {exc}"
            finally:
                entry["tool_end"] = len(tools.trace)
            if len(tools.trace) >= budget.tools:
                termination = "tool_budget"
                break
            progress = any(item.success for item in tools.trace[before:])
            stagnant = 0 if progress else stagnant + 1
            if stagnant >= 2:
                termination = "no_progress"
                break
    findings, sources = bind_findings(tools, references)
    hypotheses = assess_hypotheses(tools, references)
    result = {
        "status": ("bounded_abstention" if not sources else
                   "supported_findings" if findings["headline"] else "partial_findings"),
        "request": request, "validated_target": tools.target, "findings": findings,
        "hypotheses": hypotheses, "gaps": tools.gaps(), "sources": sources,
        "limitations": [
            "Complementary comparisons retain native construct, scope, frequency and publication metadata.",
            "Observed directions and mechanical index effects do not identify economic causes.",
            "This investigation uses the frozen catalogue and the requested publication policy.",
        ],
        "discovery": tools.discovery, "trace": tuple(tools.trace), "model_rounds": rounds,
        "model_calls": len(rounds), "tool_calls": len(tools.trace),
        "latency_ns": perf_counter_ns() - started, "termination": termination, "budget": budget,
    }
    if session is not None:
        session.remember(result)
    return result


def validate_concept(graph, request):
    resolved = graph.resolve(request.concept)
    if len(resolved) != 1 or resolved[0].kind not in SUBJECTS or request.target.dataset != "cpi":
        raise QueryError("The economic concept must uniquely map to the native CPI target.")
    root, = graph.resolve(request.target)
    direct = {edge.subject if edge.object == root.id else edge.object
              for edge in (*graph.incoming[root.id], *graph.outgoing[root.id])
              if edge.status == Review.ACCEPTED and edge.relation in MAPPING}
    indirect = {edge.object for key in direct for edge in graph.outgoing[key]
                if edge.status == Review.ACCEPTED and edge.relation == Relation.IS_A}
    if resolved[0].id not in direct | indirect:
        raise QueryError("The economic concept does not map to the native CPI target.")


_NATURAL_SCOPE = re.compile(
    r"(explain|investigate|compare) (.+?) (cpi index|cpi annual inflation) in (.+?) "
    r"\((rural|urban|combined)\) from (\d{4}-\d{2}) to (\d{4}-\d{2})"
    r"(?: with (qualified context|native evidence))?[?.]?"
)


def stage_question(session: InvestigationSession, question: str):
    """Bind a deliberately narrow natural-language request before any tools run."""
    match = _NATURAL_SCOPE.fullmatch(normalize(question))
    if match is None:
        return session.stage(issues=("Specify one CPI category, measure, geography, population and two ISO months.",
                                     "Example: Explain Onion CPI annual inflation in Kerala (Combined) from "
                                     "2026-09 to 2026-10 with qualified context."))
    verb, subject, measure, place, population, baseline, reference, purpose = match.groups()
    entities = aliases()
    # Explicit natural-language proposals never default missing scope fields.
    codes = entities["category"].get(subject, set())
    geographies = entities["geography"].get(place, set())
    if len(codes) != 1 or len(geographies) != 1:
        return session.stage(issues=("Choose an unambiguous catalogue category and geography.",))
    try:
        request = InvestigationRequest(
            Request("cpi", next(iter(codes)), next(iter(geographies)), reference,
                    "index_point" if measure == "cpi index" else "percent_yoy", population=population.title()),
            baseline, {"explain": Objective.MOVEMENT, "investigate": Objective.MECHANISM,
                       "compare": Objective.COMPARE}[verb],
            Purpose.CONTEXT if purpose == "qualified context" else Purpose.NATIVE,
        )
        resolve_native(AvailableSources(), request)
    except QueryError as error:
        return session.stage(issues=(str(error),))
    return session.stage(request)


def stage_override(session: InvestigationSession, *, target=None, **fields):
    """Stage a typed follow-up patch. Invalid revisions cannot replace active evidence."""
    if session.current is None:
        raise QueryError("Start with an established investigation scope.")
    active = session.current["request"]
    try:
        revised = replace(active, target=replace(active.target, **(target or {})), **fields)
        resolve_native(AvailableSources(), revised)
        if revised.concept is not None:
            validate_concept(CatalogueGraph(revised.target), revised)
    except (TypeError, QueryError) as error:
        return session.stage(issues=(str(error),))
    return session.stage(revised)


def confirm(session: InvestigationSession, token: str, **options):
    return investigate(session.accept(token), session=session, **options)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--request", type=Path, help="Run a trusted typed investigation JSON request.")
    mode.add_argument("--question", help="Stage a scoped natural-language request for interactive confirmation.")
    parser.add_argument("--save", type=Path)
    args = parser.parse_args()
    try:
        if args.request:
            result = investigate(parse_request(json.loads(args.request.read_text())))
        else:
            session = InvestigationSession()
            pending = stage_question(session, args.question)
            print(json.dumps(pending, default=encode, indent=2), flush=True)
            if pending.token is None:
                return 2
            if input("Type YES to confirm the displayed scope: ") != "YES":
                return 2
            result = confirm(session, pending.token)
        rendered = json.dumps(result, default=encode, ensure_ascii=False, indent=2) + "\n"
        if args.save:
            with args.save.open("x") as file:
                file.write(rendered)
        else:
            print(rendered, end="")
        return 0 if result["status"] != "bounded_abstention" else 3
    except (QueryError, OSError, ValueError, EOFError) as error:
        print(json.dumps({"status": "error", "message": str(error)}))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
