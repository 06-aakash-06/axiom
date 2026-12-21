"""Factual CPI workflow: propose intent, reconcile scope, execute, and verify."""

from dataclasses import asdict, dataclass, replace
from decimal import Decimal
from fractions import Fraction
import json
import re
from time import perf_counter

from src.axiom.data import Plan, QueryError, shift
from src.axiom.factual_semantics import (
    ABANDON, CONTEXT_REFERENCE, DEFAULTS, ENTITIES, FIELDS, INVALID_SECTOR, OPERATIONS, Issue, aliases,
    bind_periods, bind_statistics, normalize, observe, request_issue, scope_coverage,
)
from src.axiom.registry import RegistryError
from src.axiom.runtime import claim_metadata, execute_plan
from src.axiom.verifier import verify_record
from src.discovery.model import Ollama

SCHEMA = {"type": "object", "additionalProperties": False,
          "required": ["operation", "measure", *FIELDS],
          "properties": {"operation": {"type": "string", "enum": list(OPERATIONS)},
                         "measure": {"type": ["string", "null"], "enum": ["index", "yoy", None]},
                         **{field: {"type": ["string", "null"]} for field in FIELDS}}}


class InferenceBudgetExhausted(ValueError):
    """A configured local session limit was reached before a model call."""


@dataclass(frozen=True)
class Intent:
    operation: str
    measure: str | None
    geography: str | None
    sector: str | None
    category: str | None
    period: str | None
    comparison_period: str | None
    edition: str | None

    @classmethod
    def from_payload(cls, payload):
        if not isinstance(payload, dict) or payload.keys() != SCHEMA["properties"].keys():
            raise ValueError("Expected the typed factual proposal fields.")
        cleaned = {k: None if v == "null" and k != "operation" else v for k, v in payload.items()}
        if any(v is not None and (not isinstance(v, str) or not v.strip() or len(v) > 500)
               for v in cleaned.values()):
            raise ValueError("Invalid proposal field type.")
        result = cls(**cleaned)
        if result.operation not in OPERATIONS or result.measure not in (None, "index", "yoy"):
            raise ValueError("Invalid proposal enum.")
        return result


@dataclass(frozen=True)
class Request:
    dataset: str
    operation: str
    scope: Plan
    comparison_period: str | None
    origins: dict

    @property
    def statistics(self):
        operator, unit = {
            ("lookup", "index"): ("identity", "index_point"),
            ("lookup", "yoy"): ("identity", "percent_yoy"),
            ("difference", "index"): ("subtract", "index_point"),
            ("difference", "yoy"): ("subtract", "percentage_point"),
            ("mom", "index"): ("relative_change", "percent_mom"),
        }[self.operation, self.scope.measure]
        return {"reference_period": self.scope.period, "baseline_period": self.comparison_period,
                "operator": operator, "input_measure": self.scope.measure, "output_unit": unit}


@dataclass
class Pending:
    values: dict
    issues: list[Issue]
    independent: bool = False


class SemanticError(QueryError):
    def __init__(self, issues, evidence, origins, reasons):
        super().__init__(issues[0].message)
        self.issues, self.evidence, self.origins, self.reasons = issues, evidence, origins, reasons


class Session:
    def __init__(self):
        self.reset()

    def reset(self):
        self.scope = None
        self.previous = None
        self.pending = None


def inspect_proposal(evidence, intent):
    """Accept model spans only as text evidence. Re-resolve them by dimension."""
    reasons = []
    if intent is None:
        return reasons
    for name in FIELDS:
        candidate = getattr(intent, name)
        if candidate is None:
            continue
        span = normalize(candidate)
        if not span or not re.search(rf"(?<!\w){re.escape(span)}(?!\w)", evidence.text):
            reasons.append({"field": name, "reason": "discarded_nonliteral_span", "proposal": candidate})
        elif name in ENTITIES and CONTEXT_REFERENCE.fullmatch(span):
            reasons.append({"field": name, "reason": "contextual_reference", "proposal": candidate})
        elif name in ENTITIES and (INVALID_SECTOR.fullmatch(span) or any(
                span in hits for field, hits in evidence.spans.items() if field in ENTITIES and field != name)):
            reasons.append({"field": name, "reason": "resolved_in_catalogue_dimension", "proposal": candidate})
        elif name in ENTITIES and name not in evidence.values and span not in aliases()[name]:
            overlaps = any(re.search(rf"(?<!\w){re.escape(span)}(?!\w)", hit)
                           or re.search(rf"(?<!\w){re.escape(hit)}(?!\w)", span)
                           for hits in evidence.spans.values() for hit in hits)
            if not overlaps:
                evidence.issue(name, f"I could not match the requested {name} ‘{candidate}’ to the CPI catalogue.")
        elif name in evidence.values and name in ENTITIES and evidence.values[name] not in aliases()[name].get(span, ()):
            reasons.append({"field": name, "reason": "used_catalogue_evidence", "proposal": candidate})
    for name in ("period", "comparison_period", "edition"):
        proposed = getattr(intent, name)
        if proposed and name in evidence.spans and normalize(proposed) not in evidence.spans[name]:
            if not any(reason["field"] == name for reason in reasons):
                reasons.append({"field": name, "reason": "used_explicit_role", "proposal": proposed})
    for name in ("operation", "measure"):
        proposed = getattr(intent, name)
        if name in evidence.values and proposed is not None and proposed != evidence.values[name]:
            reasons.append({"field": name, "reason": "used_explicit_statistical_semantics", "proposal": proposed})
    return reasons


def compose(evidence, previous, previous_result, pending):
    candidate_context = None if evidence.independent or (pending and pending.independent) else previous
    values, origins = {}, {}
    if candidate_context:
        values.update({name: getattr(candidate_context, name) for name in (*ENTITIES, "period", "measure", "edition")})
        origins.update(dict.fromkeys(values, "inherited"))
    if pending and not evidence.independent:
        values.update(pending.values)
        origins.update(dict.fromkeys(pending.values, "inherited_pending"))
    for name, default in DEFAULTS.items():
        if name not in values:
            values[name], origins[name] = default, "defaulted"
    for name, value in evidence.values.items():
        values[name], origins[name] = value, "explicit"
    if evidence.default_measure:
        origins["measure"] = "defaulted"
    if values.get("measure") == "index" and evidence.values.get("operation") == "mom":
        origins["measure"] = "derived"
    for name in ("period", "comparison_period"):
        if name in evidence.spans and not re.search(r"\b20\d{2}\b", evidence.spans[name][0]):
            origins[name] = "derived"
    if "operation" not in evidence.values:
        new_period = "period" in evidence.values or "comparison_period" in evidence.values
        override = any(name in evidence.values for name in (*ENTITIES, "edition"))
        if (candidate_context and previous_result and override and not new_period
                and "measure" not in evidence.values and previous_result["operation"] != "lookup"
                and "operation" not in values):
            values.update(operation=previous_result["operation"],
                          comparison_period=previous_result["comparison_period"])
            origins.update(operation="inherited", comparison_period="inherited")
        elif "operation" not in values:
            values["operation"], origins["operation"] = "lookup", "defaulted"
    # A prior comparison target only persists within the same comparison.
    if values["operation"] == "lookup" and "comparison_period" not in evidence.values:
        values.pop("comparison_period", None)
        origins.pop("comparison_period", None)
    if values["operation"] == "mom" and values.get("period") and "comparison_period" not in evidence.values:
        values["comparison_period"] = shift(values["period"], -1)
        origins["comparison_period"] = "derived"
    values.setdefault("comparison_period", None)
    origins.setdefault("comparison_period", "absent")
    return values, origins


def clear_follow_up(evidence, previous):
    if not previous or evidence.independent or not evidence.values:
        return False
    text = CONTEXT_REFERENCE.sub(" ", evidence.text)
    for span in sorted({span for spans in evidence.spans.values() for span in spans}, key=len, reverse=True):
        text = re.sub(rf"(?<!\w){re.escape(span)}(?!\w)", " ", text)
    return not set(re.findall(r"\w+", text)) - {
        "what", "how", "about", "and", "in", "for", "instead", "please",
        "give", "me", "use", "the", "cpi", "same", "one", "of", "sector",
        "actually", "rather", "show", "switch", "to", "it", "edition", "now",
        "as", "state", "commodity", "category", "statistic", "measure", "rate", "minus", "difference", "index", "was",
    }


def unresolved(evidence, pending, values, intent, previous):
    conflicts = list(evidence.issues)
    if pending and not evidence.independent:
        for issue in pending.issues:
            if issue.field not in evidence.values and not any(item.field == issue.field for item in conflicts):
                conflicts.append(issue)
    reference = previous or (pending and "period" in pending.values and
                             any(field in pending.values for field in ENTITIES))
    if not conflicts:
        if CONTEXT_REFERENCE.search(evidence.text) and not clear_follow_up(evidence, reference):
            conflicts.append(Issue("request", "Specify the change to the established CPI scope."))
        elif not evidence.values and not evidence.dates:
            conflicts.append(Issue("request", "Which CPI scope or statistic should I use?"))
        elif intent and intent.operation in ("unsupported", "clarify") and "operation" not in evidence.values:
            # A model veto is overruled only by independently clear lookup evidence.
            clear_lookup = "measure" in evidence.values and bool(evidence.dates or "edition" in evidence.values)
            if not clear_lookup and not clear_follow_up(evidence, reference):
                conflicts.append(Issue("request", "Specify the factual CPI statistic and scope to use."))
        if not conflicts and (issue := request_issue(values)):
            conflicts.append(issue)
    return conflicts


def bind_question(question, previous, pending):
    evidence = observe(question)
    live_pending = pending if not evidence.independent else None
    context = previous if not evidence.independent and not (live_pending and live_pending.independent) else None
    year_context = context
    pending_period = live_pending.values.get("period") if live_pending else None
    if pending_period:
        year_context = Plan("fact", pending_period)
    if live_pending and any(issue.field == "period" for issue in live_pending.issues):
        year_context = None
    if CONTEXT_REFERENCE.search(evidence.text) and context is None and not (
            pending_period and any(field in live_pending.values for field in ENTITIES)):
        evidence.issue("request", "Establish the CPI scope before referring to the same series or statistic.")
    bind_statistics(evidence, context)
    bind_periods(evidence, year_context)
    return evidence


def verify_semantics(question, request, previous, previous_result, pending):
    """Check the plan against observed constraints and unresolved context without trusting model slots."""
    # Reparse the original text, including date links. Never use the
    # reconciler's assigned roles or the proposal as verification evidence.
    original = question if isinstance(question, str) else question.text
    if scope_coverage(original):
        return False
    evidence = bind_question(original, previous, pending)
    actual = {**asdict(request.scope), "operation": request.operation, "comparison_period": request.comparison_period}
    if request.dataset != "CPI" or request.scope.series != "Current" or request.scope.operation != "fact":
        return False
    if evidence.issues or any(actual.get(k) != v for k, v in evidence.values.items()):
        return False
    live_pending = pending if not evidence.independent else None
    context = previous if not evidence.independent and not (live_pending and live_pending.independent) else None
    if live_pending and any(issue.field not in evidence.values for issue in live_pending.issues):
        return False
    saved = live_pending.values if live_pending else {}
    for field in (*ENTITIES, "period", "measure", "edition"):
        if field not in evidence.values:
            expected = saved.get(field, getattr(context, field) if context else DEFAULTS.get(field))
            if actual[field] != expected:
                return False
    operation = evidence.values.get("operation", saved.get("operation"))
    baseline = evidence.values.get("comparison_period", saved.get("comparison_period"))
    if operation is None:
        is_scope_override = any(name in evidence.values for name in (*ENTITIES, "edition"))
        new_statistic = any(name in evidence.values for name in ("measure", "period", "comparison_period"))
        if context and previous_result and is_scope_override and not new_statistic:
            operation = previous_result["operation"]
            baseline = previous_result["comparison_period"]
        else:
            operation = "lookup"
    if operation == "mom" and baseline is None:
        baseline = shift(actual["period"], -1)
    if operation == "lookup" and "comparison_period" not in evidence.values:
        baseline = None
    if (request.operation, request.comparison_period) != (operation, baseline):
        return False
    return request_issue(actual) is None


def reconcile(question, intent, previous=None, previous_result=None, pending=None):
    evidence = bind_question(question, previous, pending)
    if issue := scope_coverage(question):
        evidence.issue(issue.field, issue.message)
    reasons = inspect_proposal(evidence, intent)
    values, origins = compose(evidence, previous, previous_result, pending)
    issues = unresolved(evidence, pending, values, intent, previous)
    if issues:
        raise SemanticError(issues, evidence, origins, reasons)
    try:
        scope = Plan("fact", **{k: values[k] for k in (*ENTITIES, "period", "edition", "measure")})
    except QueryError as error:
        raise SemanticError([Issue("period", str(error))], evidence, origins, reasons) from error
    origins.update(dataset="defaulted", series="defaulted",
                   vintage="derived" if values["edition"] else "defaulted")
    request = Request("CPI", values["operation"], scope, values["comparison_period"], origins)
    if intent and intent.operation in ("clarify", "unsupported") and not any(
            reason["field"] == "operation" for reason in reasons):
        reasons.append({"field": "operation", "reason": "resolved_from_verified_context_or_explicit_scope",
                        "proposal": intent.operation})
    return request, evidence, reasons


def resolve(question, intent, previous=None, previous_result=None):
    return reconcile(question, intent, previous, previous_result)[0]


def verify_binding(plan, record, registry):
    if record.get("claim") != claim_metadata(plan):
        return {"verified": False, "error": "Claim differs from the independently accepted scope."}
    return verify_record(record, registry)


def operand_plans(request):
    plans = [request.scope]
    if request.comparison_period:
        plans.append(replace(request.scope, period=request.comparison_period))
    return plans


def render(request, records):
    contract = request.statistics
    operator = contract["operator"]
    reference = Decimal(records[0]["result"]["published"])
    if operator == "identity":
        value = format(reference, ".2f")
    else:
        baseline = Decimal(records[1]["result"]["published"])
        if operator == "relative_change":
            if baseline <= 0:
                raise ArithmeticError("Nonpositive prior index.")
            value = str(round((reference / baseline - 1) * 100, 4))
        else:
            value = format(reference - baseline, ".2f")
    return {"value": value, "unit": contract["output_unit"]}


def validate_answer(request, records, answer):
    plans = operand_plans(request)
    if [record.get("claim") for record in records] != [claim_metadata(plan) for plan in plans]:
        return False
    # Replay from published centi-units rather than calling render or its intermediate result.
    key = "index_centi" if request.scope.measure == "index" else "yoy_centi"
    values = [Fraction(record["operands"][0][key], 100) for record in records]
    if request.operation == "lookup":
        expected, unit = values[0], claim_metadata(request.scope)["unit"]
    elif request.operation == "mom":
        if values[1] <= 0:
            return False
        expected = round(100 * (values[0] - values[1]) / values[1], 4)
        unit = "percent_mom"
    else:
        expected = values[0] - values[1]
        unit = "percentage_point" if request.scope.measure == "yoy" else "index_point"
    return (Fraction(answer["value"]) == expected and answer["unit"] == unit
            and answer["scope"] == claim_metadata(request.scope)
            and answer["comparison_period"] == request.comparison_period)


def proposal_prompt(question, session):
    evidence = observe(question)
    return (
        "Interpret the user's factual CPI request. Return the typed JSON object only. "
        "Copy explicitly stated names or periods into their fields, including unknown entity names. "
        "Leave omitted or inherited spans null. Do not write defaults or implied months as spans. "
        "Rural, Urban and Combined are sectors, not geographies. Published inflation is yoy. "
        "An index level is index. A scope-only correction may leave measure null. "
        "Use lookup for one fact, difference for reference minus comparison in points, "
        "mom for adjacent calendar-month index movement in percent. "
        "For 'from May to June', June is the reference. For 'since May', May is the comparison. "
        "Use clarify for multiple interpretations, and unsupported for forecasts, causes or non-CPI requests. "
        + json.dumps({"question": question, "recognized_spans": evidence.spans,
                      "verified_scope": asdict(session.scope) if session.scope else None,
                      "verified_operation": session.previous.get("operation") if session.previous else None,
                      "pending": asdict(session.pending) if session.pending else None}, ensure_ascii=False)
    )


def remember_failure(session, evidence, issues, independent):
    prior = session.pending
    changes = {} if independent or prior is None else dict(prior.values)
    changes.update(evidence)
    # A disputed value must never be stored as an accepted conversational field.
    for issue in issues:
        changes.pop(issue.field, None)
    session.pending = Pending(changes, issues, independent or bool(prior and prior.independent))


def run(question, registry, *, session=None, provider=None):
    session = session if session is not None else Session()
    provider = provider if provider is not None else Ollama("qwen2.5:7b-instruct-q4_K_M")
    trace = []

    def stop(status, message):
        return {"status": status, "answer": message, "claims": [], "trace": trace}

    if ABANDON.fullmatch(normalize(question)):
        session.pending = None
        return stop("cancelled", "Pending request cleared. You can continue from the last verified scope.")
    call_started = perf_counter()
    try:
        call = provider.propose(proposal_prompt(question, session), SCHEMA)
        trace.append({"stage": "proposal", "response": call.response, "seconds": call.elapsed_s})
        payload = json.loads(call.response)
        trace[-1]["intent"] = payload
        intent = Intent.from_payload(payload)
    except InferenceBudgetExhausted as error:
        trace.append({"stage": "reservation_failure", "reason": str(error),
                      "seconds": perf_counter() - call_started})
        return stop("unavailable", "The local inference session budget is exhausted. Restart the evaluator session to begin a new bounded session.")
    except (OSError, ValueError, TypeError, KeyError, RecursionError) as error:
        evidence = observe(question)
        remember_failure(session, evidence.values, [Issue("request",
                         "Restate the requested statistic and scope.")], evidence.independent)
        trace.append({"stage": "proposal_failure", "error_type": type(error).__name__,
                      "seconds": perf_counter() - call_started})
        return stop("unavailable", "I could not interpret this request. Restate the statistic and scope.")

    started = perf_counter()
    pending_before = session.pending
    try:
        request, evidence, reasons = reconcile(question, intent, session.scope, session.previous, session.pending)
    except SemanticError as error:
        evidence = error.evidence
        remember_failure(session, evidence.values, error.issues, evidence.independent)
        trace.append({"stage": "reconciliation", "corrections": error.reasons, "origins": error.origins,
                      "evidence": evidence.spans,
                      "unresolved": [asdict(issue) for issue in error.issues],
                      "seconds": perf_counter() - started})
        message = str(error)
        if pending_before and not evidence.independent and error.issues[0] in pending_before.issues:
            message = ("The previous request is still unresolved. " + message
                       + " Say ‘never mind’ to return to the last verified scope.")
        return stop(error.issues[0].status, message)

    trace.append({"stage": "reconciliation", "corrections": reasons, "evidence": evidence.spans,
                  "independent": evidence.independent, "seconds": perf_counter() - started})
    semantic_verdict = verify_semantics(question, request, session.scope, session.previous, session.pending)
    trace.append({"stage": "verify_semantics", "verified": semantic_verdict})
    if not semantic_verdict:
        remember_failure(session, evidence.values, [Issue("request",
                         "Restate the requested statistic and scope.")], evidence.independent)
        return stop("verification_failed", "The request could not be verified against the stated scope.")
    trace.append({"stage": "accepted_plan", **asdict(request), "statistics": request.statistics})

    records = []
    for plan in operand_plans(request):
        try:
            record = execute_plan(plan, registry)
        except (QueryError, RegistryError) as error:
            field = "comparison_period" if plan != request.scope else "period"
            if request.scope.edition:
                field = "edition"
            remember_failure(session, evidence.values, [Issue(field, str(error))], evidence.independent)
            return stop("unavailable", str(error))
        verdict = verify_binding(plan, record, registry)
        trace.append({"stage": "verify_binding", "result": verdict})
        if not verdict["verified"]:
            remember_failure(session, evidence.values, [Issue("request",
                             "Restate the requested statistic and scope.")], evidence.independent)
            return stop("verification_failed", verdict["error"])
        records.append({**record, "verification": verdict})

    try:
        answer = render(request, records)
        rendered = {**answer, "scope": claim_metadata(request.scope),
                    "comparison_period": request.comparison_period}
        valid = validate_answer(request, records, rendered)
    except ArithmeticError:
        valid = False
    if not valid:
        remember_failure(session, evidence.values, [Issue("request",
                         "Restate the requested statistic and scope.")], evidence.independent)
        return stop("verification_failed", "The calculation did not verify against its published operands.")
    session.scope = request.scope
    session.previous = {"operation": request.operation, "comparison_period": request.comparison_period,
                        "answer": answer,
                        "operands": [operand for record in records for operand in record["operands"]]}
    session.pending = None
    return {"status": "answered", "answer": rendered, "claims": records, "trace": trace}


def structured_lookup(plan, registry):
    """Resolve a user-confirmed lookup with the same production binding and replay."""
    from src.discovery.fixtures import STORE
    if not STORE.is_file():
        return {"status": "unavailable", "answer": "Restore an official CPI capture first.",
                "claims": [], "trace": []}
    request = Request("cpi", "lookup", plan, None, {"scope": "user-selected form"})
    trace = [{"stage": "user_confirmed_scope", "plan": asdict(plan)}]
    try:
        record = execute_plan(plan, registry)
        verdict = verify_binding(plan, record, registry)
        trace.append({"stage": "independent_binding_and_source_replay", "result": verdict})
        answer = {**render(request, [record]), "scope": claim_metadata(plan),
                  "comparison_period": None}
        if verdict["verified"] and validate_answer(request, [record], answer):
            return {"status": "answered", "answer": answer, "trace": trace,
                    "claims": [{**record, "verification": verdict}]}
    except (QueryError, RegistryError) as error:
        return {"status": "unavailable", "answer": str(error), "claims": [], "trace": trace}
    return {"status": "verification_failed", "answer": "Source replay failed.",
            "claims": [], "trace": trace}
