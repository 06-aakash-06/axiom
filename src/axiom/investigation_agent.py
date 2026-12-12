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
from src.axiom.investigation_verification import assess_completeness, verify_result
from src.axiom.semantic_evidence import AnnualChange, ComparatorResult, ObservedRelationship
from src.discovery.model import MODELS, Ollama, ProposalProvider


# Each rule checks a descriptive implication of a proposed edge.
DIRECTIONAL_IMPLICATIONS = {
    ("wpi", "concept:crude_petroleum", "ppac"):
        "Rising national crude WPI accompanies a rise in the qualified local pump series.",
}


PLANS = ("discover_scope", "establish_movement", "test_context", "check_comparators",
         "examine_divergence", "inspect_gaps", "finish", "abstain")
def offer(tools, remaining):
    available = tools.actions()
    reports = tuple(publishable(tools))
    if tools.discovery is None and "discover" in available:
        return ("discover",), ()
    if remaining == 1 and reports:
        return tuple(f"report {ref}" for ref in preferred_findings(tools)), ()
    if tools.request.objective != Objective.GAPS:
        headline = "annual c0" if (tools.request.objective == Objective.DIVERGENCE
                                   and tools.request.target.unit == "percent_yoy") else "compare c0"
        if headline in available:
            return (headline,), tuple(item for item in available if item != headline)
        diagnostic = next((item for item in available if item.startswith("decompose ")), None)
        if (diagnostic and tools.request.target.unit == "percent_yoy"
                and tools.request.objective in {Objective.MOVEMENT, Objective.MECHANISM}):
            return (diagnostic,), tuple(item for item in available if item != diagnostic)
        priority = evidence_priority(tools, available)
        if priority:
            return tuple(priority), tuple(available)
    return (*available, *(f"report {ref}" for ref in preferred_findings(tools)), "abstain"), tuple(available)


def evidence_priority(tools, available):
    """Keep the next round focused on the pending evidence obligation."""
    request = tools.request
    if request.objective == Objective.DIVERGENCE:
        operation = "annual" if request.target.unit == "percent_yoy" else "compare"
        relationships = []
        for action in available:
            if not action.startswith("relate "):
                continue
            _, left, right = action.split()
            series = tuple(tools.data.series(tools.movements[ref].reference) for ref in (left, right))
            if tools.target in series and any(item.dataset != tools.target.dataset for item in series):
                relationships.append(action)
        if relationships and not any(call.success and call.action.startswith("relate ")
                                     for call in tools.history.values()):
            return relationships
        if not any(tools.data.series(spec.reference).dataset != tools.target.dataset
                   and call.action.startswith(operation + " ")
                   for call in tools.history.values() if (spec := tools.movements.get(call.id)) is not None):
            candidates = [(f"{operation} {key}", item.requests[0]) for key, item in tools.candidates().items()
                          if item.requests and item.requests[0].dataset != tools.target.dataset
                          and f"{operation} {key}" in available]
            return [action for action, native in candidates if native.geography == tools.target.geography] or [
                action for action, _ in candidates]
    if request.objective == Objective.MECHANISM and tools.discovery is not None:
        # Proposed mechanism endpoints identify statistical constructs to
        # inspect. They confer no new mappings or causal authority.
        hypotheses = [hypothesis.path[-1].edge for hypothesis in tools.discovery.hypotheses]
        subjects = {endpoint.removeprefix("concept:") for edge in hypotheses
                    for endpoint in (edge.subject, edge.object) if endpoint.startswith("concept:")}
        categories = {edge.object.removeprefix("cpi:category:") for edge in hypotheses
                      if edge.object.startswith("cpi:category:")}
        complementary, components = [], []
        for key, item in tools.candidates().items():
            action = f"compare {key}"
            if action not in available:
                continue
            native = tools.data.series(item.requests[0])
            if native.dataset != tools.target.dataset and native.concept in subjects:
                complementary.append(action)
            if native.dataset == "cpi" and native.code in categories and native.unit == "index_point":
                components.append(action)
        return complementary or components
    return []


def schema(tools, remaining):
    primary, extra = offer(tools, remaining)
    findings = publishable(tools)
    return {
        "type": "object",
        "properties": {
            "plan": {"type": "string", "enum": list(PLANS)},
            "first": {"type": "string", "enum": list(primary[:100])},
            "parallel": {"type": "array", "maxItems": min(len(extra), tools.budget.batch - 1),
                         "items": {"type": "string", "enum": list(extra[:90]) or ["none"]}},
            "findings": {"type": "array", "maxItems": 12,
                         "items": {"type": "string", "enum": list(findings) or ["no_findings"]}},
        },
        "required": ["plan", "first", "parallel", "findings"],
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
    primary, extra = offer(tools, remaining)
    context = {
        "scope": {**asdict(r), "label": tools.target.label}, "rounds_remaining": remaining,
        "candidates": candidates, "primary_actions": primary[:100], "available_actions": extra[:90],
        "prior_results": attempts,
        "gaps": {key: messages[:2] for key, messages in tools.gaps().items()
                 if not key.startswith("c") or key in {"complementary", "constraints"}},
        "last_error": error,
    }
    return (
        "You plan one round of an official economic investigation. The JSON fields are plan, first, "
        "parallel, findings. first names one exact action from primary_actions. Use discover before calculations. "
        "When multiple complementary series and the native movement are relevant, put their independent "
        "actions together in first and parallel, up to six total. Use an empty findings array when calling tools. "
        "For example: first=compare c0, parallel=[compare c2, decompose c8]. "
        "In this example the candidate IDs are illustrative; select from available_actions in the supplied context. "
        "compare gives a percentage-point difference for published annual rates and relative movement for levels. "
        "annual gives the change between annual rates, derived when the source provides levels. "
        "decompose calculates the mechanical current and prior-year index effects on CPI annual rates. "
        "relate describes alignment or divergence between two completed movements of the same family. "
        "verify replays a result. gaps lists missing evidence and rejected candidates. "
        "For a divergence objective, use annual for both a published annual headline and a complementary "
        "level series, or compare for both index levels, then relate the verified results. "
        "For mechanisms, inspect qualified context and consider decomposition for annual CPI. "
        "If a tool fails, use available scope, results and gaps to revise your strategy. "
        "When the primary actions offer only report actions, select a verified headline if present. "
        "Use parallel=[] and put other relevant verified result IDs in findings. Report the headline, "
        "relevant mathematical results and selected contextual results. "
        "If no relevant evidence can be published, use first=abstain with empty arrays. "
        "No numerical, causal or forecasting prose. Context: "
        + json.dumps(context, separators=(",", ":"))
    )


def proposal(raw, batch):
    obj = json.loads(raw)
    if (not isinstance(obj, dict) or set(obj) != {"plan", "first", "parallel", "findings"}
            or obj["plan"] not in PLANS or not isinstance(obj["first"], str)
            or not obj["first"] or len(obj["first"]) > 80):
        raise QueryError("Model returned an invalid structured proposal.")
    extra, findings = (obj[key] for key in ("parallel", "findings"))
    for values, limit in ((extra, batch - 1), (findings, 12)):
        if (not isinstance(values, list) or len(values) > limit
                or any(not isinstance(item, str) or not item or len(item) > 80 for item in values)):
            raise QueryError("Model returned invalid tool or finding references.")
    first = obj["first"]
    if first.startswith("report "):
        if extra:
            raise QueryError("Finish tool execution before reporting findings.")
        return {"plan": "finish", "calls": [], "findings": [first.removeprefix("report "), *findings]}
    if first == "abstain":
        if extra or findings:
            raise QueryError("Abstention cannot carry tool calls or findings.")
        return {"plan": "abstain", "calls": [], "findings": []}
    if findings or any(action == "abstain" or action.startswith("report ") for action in extra):
        raise QueryError("Resolve tool calls before selecting findings.")
    return {"plan": obj["plan"], "calls": [first, *extra], "findings": []}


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


def publishable(tools):
    return {call.id: call for call in tools.history.values()
            if call.success and call.verification in {"source_replayed", "calculation_replayed"}}


def preferred_findings(tools):
    """Keep one scoped result per series/calculation family for a bounded report."""
    by_family = {}
    rank = {"headline": 0, "mathematical": 1, "relationships": 2, "complementary": 3, "component": 4}
    for ref, call in publishable(tools).items():
        kind, body, rows = render_finding(call.result)
        if kind == "native":
            kind = ("headline" if rows[0].series == tools.target else
                    "component" if rows[0].series.dataset == "cpi" else "complementary")
            family = (rows[0].series, "movement")
            if body["operation"] == "observations" and family in by_family:
                continue
            if body.get("rate_kind") == "derived_from_native_levels":
                family = (rows[0].series, "annual")
        elif kind == "relationships":
            if tools.target not in (rows[0].series, call.result.right.reference.series):
                kind = "component"
            family = (call.result.left.reference.series, call.result.right.reference.series,
                      call.result.left.operation)
        else:
            family = ("mechanical",)
        current = by_family.get(family)
        if current is None or body.get("operation") != "observations":
            by_family[family] = (rank[kind], ref)
    return [ref for _, ref in sorted(by_family.values(), key=lambda item: item[0])][:12]


def bind_findings(tools, references):
    verified = publishable(tools)
    if any(ref not in verified or not verify_result(tools, verified[ref]) for ref in references):
        raise QueryError("Findings must reference successful verified publishable tool results.")
    findings = {name: [] for name in ("headline", "mathematical", "contextual", "relationships")}
    sources = {}
    for ref in dict.fromkeys(references):
        call = verified[ref]
        kind, body, observations = render_finding(call.result)
        if kind == "native":
            kind = "headline" if observations[0].series == tools.target else "contextual"
        findings[kind].append({"result_id": ref, "verification": "scope_and_operands_replayed", **body,
                               "observation_ids": [row.id for row in observations]})
        sources.update((row.id, observation_record(row)) for row in observations)
    return findings, tuple(sources.values())


def _same_decomposition_identity(index_series, target_series):
    """Match the exact CPI item/scope while permitting the rate-to-index operation bridge."""
    return (
        index_series.dataset == target_series.dataset == "cpi"
        and index_series.code == target_series.code
        and index_series.geography == target_series.geography
        and index_series.population == target_series.population
        and index_series.frequency == target_series.frequency
        and index_series.base_year == target_series.base_year
        and index_series.measure == "index"
        and target_series.measure == "yoy"
        and target_series.unit == "percent_yoy"
    )


def run_verified_decomposition(request):
    """Run existing CPI decomposition tools and independent replay without model inference."""
    tools = InvestigationTools(request, Budget(rounds=1, tools=48, workers=2, batch=2),
                               source_factory=AvailableSources)
    with ThreadPoolExecutor(max_workers=2) as executor:
        tools.execute(["discover"], executor)
        exact_target = tools.target
        choices = []
        for action in tools.actions():
            if not action.startswith("decompose "):
                continue
            candidate = tools.candidates().get(action.split()[1])
            if candidate and any(_same_decomposition_identity(tools.data.series(native), exact_target)
                                 for native in candidate.requests):
                choices.append(action)
        if not choices:
            return {"status": "blocked", "run_id": tools.run_id, "request": request,
                    "findings": {}, "trace": tuple(tools.trace),
                    "termination": "no_qualified_cpi_decomposition_candidate"}
        action = sorted(choices)[0]
        tools.execute([action], executor)
        calculation = tools.history.get(action)
        if calculation is None or not calculation.success or calculation.verification != "calculation_replayed":
            return {"status": "blocked", "run_id": tools.run_id, "request": request,
                    "findings": {}, "trace": tuple(tools.trace),
                    "termination": "decomposition_calculation_failed"}
        verify_action = f"verify {calculation.id}"
        tools.execute([verify_action], executor)
        replay = tools.history.get(verify_action)
        if replay is None or not replay.success or replay.verification != "result_replayed":
            return {"status": "blocked", "run_id": tools.run_id, "request": request,
                    "findings": {}, "trace": tuple(tools.trace),
                    "termination": "independent_decomposition_replay_failed"}
        findings, sources = bind_findings(tools, [calculation.id])
    return {"status": "complete", "run_id": tools.run_id, "request": request,
            "completeness": {"status": "complete", "verified_tool": calculation.id,
                             "replay_tool": replay.id},
            "findings": findings, "sources": sources, "trace": tuple(tools.trace),
            "model_calls": 0, "termination": "deterministic_calculation_and_independent_replay",
            "authority": "verified CPI decomposition; arithmetic, not causation"}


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
        for (upstream_dataset, subject, downstream_dataset), implication in DIRECTIONAL_IMPLICATIONS.items():
            if edge.subject != subject:
                continue
            upstream = [c for s, c in comparisons.items()
                        if s.dataset == upstream_dataset and "concept:" + s.concept == subject]
            downstream = [c for s, c in comparisons.items()
                          if s.dataset == downstream_dataset and "concept:" + s.concept == edge.object]
            if len(upstream) == len(downstream) == 1:
                a, b = upstream[0], downstream[0]
                if a.result.value > 0:
                    record["status"] = ("consistent_with_simple_contemporaneous_implication"
                                        if b.result.value > 0 else "simple_contemporaneous_increase_unsupported")
                    record["implication"] = implication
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
                call = model.propose(prompt(tools, budget.rounds - index, error), schema(tools, budget.rounds - index))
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
                if not decision["calls"] and decision["plan"] == "finish":
                    bind_findings(tools, decision["findings"])
                    references = decision["findings"]
                    termination = "model_finished"
                    break
                if not decision["calls"] and decision["plan"] == "abstain":
                    termination = "model_abstained"
                    break
                if index + 1 == budget.rounds and publishable(tools):
                    raise QueryError("The final round must select verified results for reporting.")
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
    model_references = tuple(references)
    if termination in {"model_finished", "round_budget", "tool_budget", "no_progress", "model_unavailable"}:
        references = list(dict.fromkeys((*references, *preferred_findings(tools))))[:12]
    verified = publishable(tools)
    rejected = [ref for ref in references if ref not in verified or not verify_result(tools, verified[ref])]
    references = [ref for ref in references if ref not in rejected]
    findings, sources = bind_findings(tools, references)
    gaps = tools.gaps()
    if rejected:
        gaps.update({ref: ["Result failed investigation scope or operand verification."] for ref in rejected})
    completeness = assess_completeness(request, findings, tools.discovery, gaps, termination)
    hypotheses = assess_hypotheses(tools, references)
    result = {
        "status": completeness["status"], "run_id": tools.run_id, "completeness": completeness,
        "request": request, "validated_target": tools.target, "findings": findings,
        "hypotheses": hypotheses, "gaps": gaps, "sources": sources,
        "limitations": [
            "Complementary comparisons retain native construct, scope, frequency and publication metadata.",
            "Observed directions and mechanical index effects do not identify economic causes.",
            "This investigation uses the frozen catalogue and the requested publication policy.",
        ],
        "discovery": tools.discovery, "trace": tuple(tools.trace), "model_rounds": rounds,
        "model_finding_ids": model_references,
        "retained_verified_result_ids": [ref for ref in references if ref not in model_references],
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
        return 3 if result["status"] in {"bounded_abstention", "execution_failure"} else 0
    except (QueryError, OSError, ValueError, EOFError) as error:
        print(json.dumps({"status": "error", "message": str(error)}))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
