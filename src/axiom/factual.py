"""Operational CPI question pipeline. Model proposals contain literal scope spans."""
import calendar
from dataclasses import asdict, dataclass, replace
from decimal import Decimal
import json
import re

from src.axiom.data import Plan, QueryError, catalogue, dates_in, shift
from src.axiom.registry import RegistryError
from src.axiom.runtime import claim_metadata, execute_plan
from src.axiom.verifier import verify_record
from src.discovery.model import Ollama

FIELDS = ("geography", "sector", "category", "period", "comparison_period", "edition")
OPERATIONS = ("lookup", "difference", "mom", "clarify", "unsupported")
SCHEMA = {"type": "object", "additionalProperties": False,
          "required": ["operation", "measure", *FIELDS],
          "properties": {"operation": {"type": "string", "enum": list(OPERATIONS)},
                         "measure": {"type": ["string", "null"], "enum": ["index", "yoy", None]},
                         **{field: {"type": ["string", "null"]} for field in FIELDS}}}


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


@dataclass(frozen=True)
class Request:
    dataset: str
    operation: str
    scope: Plan
    comparison_period: str | None
    origins: dict


class Session:
    def __init__(self):
        self.reset()

    def reset(self):
        self.scope = None
        self.previous = None


def aliases():
    catalogue_data = catalogue()
    categories = {}
    for code, label, _ in catalogue_data["categories"]:
        categories.setdefault(label.casefold(), []).append(code)
    for alias, code in {"headline": "GENERAL",
                        "general": "GENERAL", "cfpi": "CFPI",
                        "food inflation": "CFPI", "food and beverages": "01"}.items():
        categories[alias] = [code]
    categories["aubergine"] = categories["brinjal"]
    return {
        "geography": {**{g.casefold(): [g] for g in catalogue_data["geographies"]},
                      "national": ["All India"], "india": ["All India"]},
        "sector": {s.casefold(): [s] for s in ("Combined", "Rural", "Urban")},
        "category": categories,
    }


def mentioned(question, mapping):
    matches = []
    for label in sorted(mapping, key=len, reverse=True):
        for hit in re.finditer(r"(?<!\w)" + re.escape(label) + r"(?!\w)", question):
            if not any(hit.start() < end and hit.end() > start for start, end, _ in matches):
                matches.append((hit.start(), hit.end(), label))
    return [label for _, _, label in sorted(matches)]


def resolve(question, intent, previous=None, previous_result=None):
    q = question.casefold()
    if re.search(r"\b(as[- ]of|as at|as known|available on|vintage|cutoff)\b", q):
        raise QueryError("Historical as-of queries require an explicit archive policy.")
    if re.search(r"\b(wpi|gdp|iip|forecast|predict|why|contribution|linked|back series|revised|revision)\b", q):
        raise QueryError("The requested operation or dataset is outside factual CPI lookup.")
    if intent.operation not in OPERATIONS or intent.measure not in (None, "index", "yoy"):
        raise QueryError("Invalid operation or measure.")
    for field in FIELDS:
        span = getattr(intent, field)
        if span is not None and (not isinstance(span, str) or not span.strip() or span.casefold() not in q):
            raise QueryError(f"Supply a literal question span for {field}.")
    values, origins = {}, {}
    mappings = aliases()
    for field, mapping in mappings.items():
        explicit = mentioned(q, mapping)
        if field == "category" and "food and beverages" in explicit:
            explicit = [label for label in explicit if label != "food inflation"]
        proposed = getattr(intent, field)
        if proposed is not None and proposed.casefold() not in mapping:
            raise QueryError(f"Unknown {field}: {proposed}.")
        ids = {code for label in explicit for code in mapping[label]}
        if len(ids) > 1 or (ids and proposed and mapping[proposed.casefold()] != list(ids)):
            raise QueryError(f"Clarify the intended {field}.")
        if ids:
            values[field], origins[field] = ids.pop(), "explicit"
        elif proposed:
            values[field], origins[field] = mapping[proposed.casefold()][0], "explicit"
        elif previous:
            values[field], origins[field] = getattr(previous, field), "inherited"
        else:
            values[field], origins[field] = {"geography": "All India", "sector": "Combined",
                                            "category": "GENERAL"}[field], "defaulted"
    # Guard frequent explicit slot shapes independently from the provider.
    if re.search(r"\b(suburban|atlantis)\b|\b(?:sector|state|territory)\s+(?:of\s+)?(?!the\b)", q):
        if re.search(r"\b(suburban|atlantis)\b", q) or re.search(
                r"\b(?:sector|state|territory)\s+(?:of\s+)?([\w -]+)", q) and not (
                    mentioned(q, mappings["geography"]) or mentioned(q, mappings["sector"])):
            raise QueryError("Clarify the explicitly requested geography or sector.")
    masks = [label for mapping in mappings.values() for label in mentioned(q, mapping)]
    residual = q
    for label in sorted(masks, key=len, reverse=True):
        residual = re.sub(r"(?<!\w)" + re.escape(label) + r"(?!\w)", " @ ", residual)
    if re.search(r"\b(?:in|for)\s+(?!@|the\b|\d|(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)\w*\b)[a-z]", residual):
        raise QueryError("Clarify the scope following ‘in’ or ‘for’.")
    if re.search(r"\b(?:what (?:was|is)|show(?: me)?|give me)\s+(?:the\s+)?(?!@)(?!cpi\b|inflation\b|index\b|price\b|monthly\b|year\b|it\b)([a-z]+)\s+(?:cpi|inflation)\b", residual):
        raise QueryError("Clarify the explicitly requested category or sector.")
    if re.search(r"\b20\d{2}-(?:00|1[3-9]|[2-9]\d)\b", q):
        raise QueryError("Specify a valid reference month.")
    if re.search(r"\bmonthly\b.*\binflation\b|\binflation\b.*\bmonthly\b", q) and not (
            intent.operation == "mom" or re.search(r"\byoy\b|year[- ]on[- ]year|year[- ]over[- ]year", q)):
        raise QueryError("Specify month-on-month movement or the published YoY rate.")
    if re.search(r"\bmonthly\s+(?:price\s+)?movement\b|month[- ]on[- ]month|\bmom\b", q):
        if intent.operation != "mom":
            raise QueryError("The question requests month-on-month movement.")
    if re.search(r"\b(index|index level)\b", q) and intent.measure != "index" and intent.operation != "mom":
        raise QueryError("The question explicitly requests an index.")
    if re.search(r"\byoy\b|year[- ]over[- ]year|year[- ]on[- ]year|\binflation\b", q) and (
            intent.measure == "index" and intent.operation != "mom"):
        raise QueryError("Clarify index versus inflation rate.")
    year = previous.period[:4] if previous else None
    explicit_dates = dates_in(q)
    if explicit_dates:
        year = explicit_dates[-1][:4]
    def month(span):
        if not span:
            return None
        parsed = dates_in(span.casefold()) or (dates_in(f"{span.casefold()} {year}") if year else [])
        if len(parsed) != 1:
            raise QueryError("Specify a valid month and year.")
        return parsed[0]
    inherit_comparison = (
        intent.operation == "lookup" and previous_result and previous_result.get("operation") == "difference"
        and re.fullmatch(r"\s*what about .+?\??\s*", q)
        and not intent.period and not intent.comparison_period
        and not re.search(r"\b(?:index|inflation|yoy|mom)\b", q)
    )
    if inherit_comparison:
        intent = replace(intent, operation="difference", measure=None)
    period = month(intent.period)
    comparison = previous_result["comparison_period"] if inherit_comparison else month(intent.comparison_period)
    if re.search(r"\bsince\b|\bpercentage points?\b|\bcompared (?:with|to)\b", q) and intent.operation != "difference":
        raise QueryError("Specify the requested comparison.")
    recognized_months = set()
    for month_number in range(1, 13):
        names = (calendar.month_name[month_number], calendar.month_abbr[month_number])
        if any(re.search(r"\b" + name.lower() + r"\b", q) for name in names):
            recognized_months.add(f"{month_number:02}")
    if not recognized_months <= {p[-2:] for p in (period, comparison) if p}:
        raise QueryError("Resolve every explicitly named month.")
    if explicit_dates and not set(explicit_dates) <= ({period, comparison} - {None}):
        raise QueryError("The planned months do not match the question.")
    if not period and not previous:
        raise QueryError("Specify the reference month and year.")
    measure = intent.measure or (previous.measure if previous else None)
    if not measure:
        raise QueryError("Specify index or YoY inflation.")
    editions = re.findall(r"\b(?:provisional|final)\b", q)
    if len(set(editions)) > 1 or (intent.edition and intent.edition.casefold() not in editions):
        raise QueryError("Specify one publication edition.")
    edition = editions[0] if editions else previous.edition if previous else None
    reference = period or previous.period
    if intent.operation == "mom":
        measure = "index"
        if comparison and comparison != shift(reference, -1):
            raise QueryError("Month-on-month requires adjacent months.")
        comparison = shift(reference, -1)
    if intent.operation == "difference" and not comparison:
        raise QueryError("Specify the comparison month.")
    if intent.operation == "lookup" and comparison:
        raise QueryError("Clarify the requested operation.")
    origins.update(period="explicit" if period else "inherited",
                   comparison_period="derived" if intent.operation == "mom" else "inherited" if inherit_comparison else "explicit" if comparison else "absent",
                   measure="explicit" if intent.measure else "inherited",
                   edition="explicit" if editions else "inherited" if edition else "absent")
    scope = Plan("fact", reference, **values, measure=measure, edition=edition)
    return Request("CPI", intent.operation, scope, comparison, origins)


def verify_binding(plan, record, registry):
    if record.get("claim") != claim_metadata(plan):
        return {"verified": False, "error": "Claim differs from the independently accepted scope."}
    return verify_record(record, registry)


def render(request, records):
    a = Decimal(records[0]["result"]["published"])
    if len(records) == 1:
        return {"value": format(a, ".2f"), "unit": records[0]["claim"]["unit"]}
    b = Decimal(records[1]["result"]["published"])
    if request.operation == "mom":
        return {"value": str(round((a / b - 1) * 100, 4)), "unit": "percent_mom"}
    return {"value": format(a - b, ".2f"), "unit": "percentage_point" if request.scope.measure == "yoy" else "index_point"}


def validate_answer(request, records, answer):
    return answer == {**render(request, records), "scope": claim_metadata(request.scope),
                      "comparison_period": request.comparison_period}


def run(question, registry, *, session=None, provider=None):
    session = session if session is not None else Session()
    provider = provider if provider is not None else Ollama("qwen2.5:7b-instruct-q4_K_M")
    trace = []
    def stop(status, message):
        return {"status": status, "answer": message, "claims": [], "trace": trace}
    try:
        hints = {field: mentioned(question.casefold(), mapping)
                 for field, mapping in aliases().items()}
        call = provider.propose(
            "Interpret CPI question. Return only JSON. Copy explicit scope spans verbatim from question "
            "including unknown names. Null means omitted. Never copy inherited values into spans. "
            "lookup is one fact; difference subtracts earlier month (comparison_period) from reference "
            "month (period, null if inherited); mom is adjacent index percent change. "
            "A geography or item follow-up alone is lookup. Inflation means yoy. "
            "For month names without years copy the month verbatim. Use clarify if genuinely ambiguous. "
            "Use unsupported for causes, forecasts or other datasets. "
            "Sectors are rural, urban, combined, or an explicitly requested unknown sector. "
            "Commodity names belong in category. Do not combine sector and geography. "
            "Example: potato inflation in Bihar Urban in June 2026 -> lookup, yoy, "
            "Bihar, Urban, potato, June 2026, null comparison, null edition. "
            "Example: how has it changed since May? -> difference, null measure, "
            "null geography, null sector, null category, null period, May comparison, null edition. "
            "Example: what about Odisha? with context -> lookup, null measure, Odisha geography, "
            "all other spans null. Example: give the potato CPI index instead -> lookup, "
            "index, null geography, null sector, potato, null period, null comparison, null edition. "
            "The word index with no inflation wording means index even when changing measure. "
            "For a scope-only follow-up use JSON null measure, so the previous measure persists. "
            "The hints below are recognized text labels. " +
            json.dumps({"question": question, "recognized_labels": hints, "has_verified_context": session.scope is not None},
                       ensure_ascii=False), SCHEMA)
        payload = json.loads(call.response)
        if not isinstance(payload, dict):
            raise ValueError("Planner response must be an object.")
        normalized = {key: None if value == "null" and key in (*FIELDS, "measure")
                      and not re.search(r"\bnull\b", question, re.I) else value
                      for key, value in payload.items()}
        intent = Intent(**normalized)
        trace.append({"stage": "proposal", "intent": payload, "seconds": call.elapsed_s})
    except (OSError, ValueError, TypeError, KeyError):
        return stop("unavailable", "The planner did not produce a usable typed response.")
    if intent.operation in ("unsupported", "clarify"):
        return stop("unsupported" if intent.operation == "unsupported" else "clarification_required",
                    "The planner could not identify a supported factual CPI request.")
    try:
        request = resolve(question, intent, session.scope, session.previous)
        comparison = request.comparison_period
    except QueryError as error:
        return stop("unsupported" if "outside factual" in str(error) or "as-of" in str(error)
                    else "clarification_required", str(error))
    trace.append({"stage": "accepted_plan", **asdict(request), "comparison_period": comparison})
    plans = [request.scope]
    if comparison:
        plans.append(Plan(**{**asdict(request.scope), "period": comparison}))
    records = []
    for plan in plans:
        try:
            record = execute_plan(plan, registry)
        except (QueryError, RegistryError) as error:
            return stop("unavailable", str(error))
        verdict = verify_binding(plan, record, registry)
        trace.append({"stage": "verify_binding", "result": verdict})
        if not verdict["verified"]:
            return stop("verification_failed", verdict["error"])
        records.append({**record, "verification": verdict})
    try:
        answer = render(request, records)
    except ArithmeticError:
        return stop("unavailable", "The requested calculation has an invalid denominator.")
    rendered = {**answer, "scope": claim_metadata(request.scope), "comparison_period": comparison}
    if not validate_answer(request, records, rendered):
        return stop("verification_failed", "Rendered answer differs from verified evidence.")
    session.scope = request.scope
    session.previous = {"operation": request.operation, "comparison_period": comparison, "answer": answer,
                        "operands": [operand for record in records for operand in record["operands"]]}
    return {"status": "answered", "answer": rendered, "claims": records, "trace": trace}
