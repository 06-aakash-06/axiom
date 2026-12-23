"""Bounded structured CPI proposal, deterministic native binding, and traces.

The model chooses analytical intent and proposes text candidates. This module
never accepts model-supplied identifiers, numeric answers, SQL, or executable
expressions without deterministic catalogue and request-text checks.
"""
from __future__ import annotations

from calendar import month_name
from copy import copy
from dataclasses import dataclass, replace
from hashlib import sha256
import json
import math
import re
from time import perf_counter
from typing import Any, Protocol

from src.axiom.analytical_contracts import (
    Budget,
    BudgetExceeded,
    BudgetTracker,
    CategoryRef,
    CatalogueView,
    Clarification,
    CompareParams,
    ContractError,
    ExternalRequest,
    HierarchyCountParams,
    HybridParams,
    ImputationAuditParams,
    Measure,
    Operation,
    PlanV1,
    Proposal,
    ProposalResult,
    QuarterlyYoyParams,
    RankParams,
    RetrieveParams,
    Scope,
    Sector,
    SeriesKind,
    ThresholdParams,
    Unsupported,
    WeightedBasketParams,
    derive_obligations,
)
from src.axiom.cpi_conventions import selected_conventions
from src.axiom.semantic_catalogue import CategoryNode
from src.axiom.cpi_geographies import states_in_capture


_PROPOSAL_KEYS = {"operation", "concepts", "ambiguities"}
_OP_SCHEMA = [operation.value for operation in Operation]
_MONTHS = {
    "january": 1, "jan": 1, "february": 2, "feb": 2, "march": 3, "mar": 3,
    "april": 4, "apr": 4, "may": 5, "june": 6, "jun": 6, "july": 7, "jul": 7,
    "august": 8, "aug": 8, "september": 9, "sep": 9, "sept": 9, "october": 10,
    "oct": 10, "november": 11, "nov": 11, "december": 12, "dec": 12,
}
_MONTH_PATTERN = "|".join(sorted(_MONTHS, key=len, reverse=True))
_DATE_RE = re.compile(r"(?<!\d)(20\d{2})-(0[1-9]|1[0-2])(?!\d)")
_MONTH_YEAR_RE = re.compile(rf"\b({_MONTH_PATTERN})\.?\s+(20\d{{2}})\b", re.IGNORECASE)
_YEAR_MONTH_RE = re.compile(rf"\b(20\d{{2}})\s+({_MONTH_PATTERN})\.?\b", re.IGNORECASE)
_QUARTER_RE = re.compile(
    r"\b(?:q\s*([1-4])\s*(?:of\s*)?(20\d{2})|"
    r"(20\d{2})\s*q\s*([1-4])|"
    r"(first|1st|second|2nd|third|3rd|fourth|4th)\s+quarter(?:\s+of)?\s+(20\d{2})|"
    r"quarter\s+([1-4])(?:\s+of)?\s+(20\d{2}))\b",
    re.IGNORECASE,
)
_UNSAFE_TEXT_RE = re.compile(
    r"(?:;|`|\b(?:select|insert|update|delete|drop|alter|create|pragma|attach|detach|exec|execute|system)\b)",
    re.IGNORECASE,
)


class StructuredProposalProvider(Protocol):
    def propose(self, prompt: str, schema: dict[str, Any]) -> Any: ...


@dataclass(frozen=True)
class BindingTrace:
    result: PlanV1 | Clarification | Unsupported
    trace: tuple[dict[str, Any], ...]


def proposal_schema() -> dict[str, Any]:
    """Minimal strict schema for operation choice, unresolved concepts, and ambiguity."""
    concept = {
        "type": "object",
        "properties": {
            "kind": {"type": "string", "enum": ["category", "geography"]},
            "phrase": {"type": "string"},
        },
        "required": ["kind", "phrase"],
        "additionalProperties": False,
    }
    return {
        "type": "object",
        "additionalProperties": False,
        "required": sorted(_PROPOSAL_KEYS),
        "properties": {
            "operation": {"type": "string", "enum": _OP_SCHEMA},
            "concepts": {"type": "array", "items": concept},
            "ambiguities": {"type": "array", "items": {"type": "string"}},
        },
    }


def _strict_json_loads(raw: str) -> Any:
    def reject_duplicates(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate_json_key")
            result[key] = value
        return result

    def reject_constant(_value):
        raise ValueError("non_finite_json_number")

    return json.loads(raw, object_pairs_hook=reject_duplicates, parse_constant=reject_constant)


def _text_tuple(value: Any, field: str, *, max_items: int, max_chars: int) -> tuple[str, ...]:
    if not isinstance(value, list) or len(value) > max_items:
        raise ValueError(f"{field}_shape")
    if any(not isinstance(item, str) or not item.strip() or len(item) > max_chars for item in value):
        raise ValueError(f"{field}_item")
    if len({item.casefold() for item in value}) != len(value):
        raise ValueError(f"{field}_duplicate")
    return tuple(value)


def _normal(value: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", value.casefold()))


class _GroundingError(ValueError):
    """Sanitized validation error identifying which candidate concept failed grounding."""

    def __init__(self, field: str, phrase: str, reason: str = "ungrounded") -> None:
        self.field = field
        self.sanitized_phrase = re.sub(r"[\x00-\x1f\x7f]+", " ", phrase).strip()[:80]
        self.detail_reason = reason
        super().__init__(f"candidate_not_grounded:{field}")


def _has_phrase(text: str, phrase: str) -> bool:
    normalized_text = _normal(text)
    normalized_phrase = _normal(phrase)
    return bool(normalized_phrase) and f" {normalized_phrase} " in f" {normalized_text} "


def _candidate_grounded(field: str, candidate: str, text: str, catalogue: CatalogueView) -> bool:
    """Allow exact spans or a canonical label supported by a clear user synonym."""
    normalized = _normal(candidate)
    nodes = _rich_nodes(catalogue) if field in {"candidate_categories", "candidate_geographies"} else ()
    by_code = _node_by_code(nodes)
    exact_category = candidate.strip() in by_code or any(_normal(node.label) == normalized for node in nodes)
    exact_geography = any(_normal(name) == normalized for name in catalogue.geographies())
    exact_sector = any(_normal(name) == normalized for name in catalogue.sectors())

    if field == "period_phrases":
        if re.fullmatch(r"20\d{2}-(0[1-9]|1[0-2])", candidate.strip()):
            year, month = candidate.strip().split("-")
            return bool(re.search(
                rf"\b(?:{re.escape(month_name[int(month)])}|{re.escape(month_name[int(month)][:3])})\.?\s+{year}\b|"
                rf"\b{year}\s+(?:{re.escape(month_name[int(month)])}|{re.escape(month_name[int(month)][:3])})\.?\b",
                text, re.IGNORECASE,
            ))
        if re.fullmatch(r"20\d{2}-Q[1-4]", candidate.strip(), re.IGNORECASE):
            return candidate.upper() in {item.upper() for item in _parse_quarters(text, _available_anchor(catalogue) or "2000-01")}
        is_time_phrase = bool(re.search(
            rf"\b(?:{_MONTH_PATTERN})\.?\b|\b20\d{{2}}-(?:0[1-9]|1[0-2])\b|\bq[1-4]\b|"
            r"\b(?:latest|most recent|this month|current month|last month|previous month|prior month)\b|"
            r"\b(?:first|second|third|fourth|1st|2nd|3rd|4th)\s+quarter\b|"
            r"\b(?:last|previous|prior)\s+\d+\s+months?\b",
            candidate, re.IGNORECASE,
        ))
        return is_time_phrase and _has_phrase(text, candidate)

    if field == "candidate_sectors":
        aliases = {
            "rural": (r"\brural\b", r"\bvillage(?:s)?\b", r"\bvillage[- ]dwellers?\b", r"\bcountryside\b"),
            "urban": (r"\burban\b", r"\bcit(?:y|ies)\b", r"\bcity[- ]dwellers?\b", r"\btown(?:s)?\b"),
            "combined": (r"\bcombined\b", r"\boverall population\b"),
        }
        if normalized in aliases:
            return _contains_any(text, aliases[normalized])
        return _has_phrase(text, candidate) and any(_contains_any(candidate, patterns) for patterns in aliases.values())
    if field == "candidate_geographies":
        if exact_category or exact_sector:
            return False
        if normalized in {"all india", "india", "national", "nationwide", "countrywide"}:
            return _contains_any(text, (r"\bindia\b", r"\bnational(?:ly)?\b", r"\bnationwide\b", r"\bcountrywide\b"))
        if exact_geography:
            return _has_phrase(text, candidate)
        if normalized in {"states", "all states", "states and uts", "all states and uts",
                          "subnational geographies", "across states"}:
            return _has_phrase(text, candidate)
        return _has_phrase(text, candidate)
    if field == "candidate_categories":
        if exact_geography or exact_sector:
            return False
        if candidate.strip() in by_code and re.search(
                r'\b(?:division|group|class|sub[- ]?class|item|category)\s+codes?\s*[\'\"]?'
                + re.escape(candidate.strip()) + r'(?![a-z0-9.])', text, re.IGNORECASE):
            return True
        if _contains_any(text, (r"\bnon[- ]?food\b",)) and normalized in {
            "food", "food and beverages", "food beverages",
        }:
            return False
        matches = [by_code[candidate.strip()]] if candidate.strip() in by_code else [
            node for node in nodes if _normal(node.label) == normalized
        ]
        if not matches:
            resolver = getattr(catalogue, "resolve_category", None)
            if callable(resolver):
                matches = list(resolver(candidate))
        if not matches:
            return _has_phrase(text, candidate)
        if _has_phrase(text, candidate):
            return True
        mentions = catalogue.category_mentions(text) if callable(getattr(catalogue, 'category_mentions', None)) else ()
        grounded = {node.ref.code for node in (*mentions, *_category_alias_nodes(text, nodes))}
        if callable(getattr(catalogue, 'ancestors', None)):
            grounded.update(parent.ref.code for node in mentions for parent in catalogue.ancestors(node.ref.code))
        return any(node.ref.code in grounded for node in matches)
    return False


def _contains_any(text: str, patterns: tuple[str, ...]) -> bool:
    return any(re.search(pattern, text, re.IGNORECASE) for pattern in patterns)


def _proposal_from_payload(data: Any, question: str, catalogue: CatalogueView) -> Proposal:
    if not isinstance(data, dict) or set(data) != _PROPOSAL_KEYS:
        raise ValueError("proposal_keys")
    try:
        operation = Operation(data["operation"])
    except (ValueError, TypeError) as error:
        raise ValueError("operation_enum") from error
    if not isinstance(data["concepts"], list) or len(data["concepts"]) > 16:
        raise ValueError("concepts_shape")
    categories: list[str] = []
    geographies: list[str] = []
    for concept in data["concepts"]:
        if not isinstance(concept, dict) or set(concept) != {"kind", "phrase"}:
            raise ValueError("concepts_item")
        kind = concept["kind"]
        phrase = concept["phrase"]
        if kind not in {"category", "geography"}:
            raise ValueError("concepts_kind")
        if not isinstance(phrase, str) or not phrase.strip() or len(phrase) > 160:
            raise ValueError("concepts_item")
        field = "candidate_categories" if kind == "category" else "candidate_geographies"
        if not _candidate_grounded(field, phrase, question, catalogue):
            raise _GroundingError(field, phrase, f"ungrounded_{kind}")
        (categories if kind == "category" else geographies).append(phrase)
    if len({value.casefold() for value in categories}) != len(categories):
        raise ValueError("candidate_categories_duplicate")
    if len({value.casefold() for value in geographies}) != len(geographies):
        raise ValueError("candidate_geographies_duplicate")
    ambiguities = _text_tuple(data["ambiguities"], "ambiguities", max_items=8, max_chars=160)
    if any(_UNSAFE_TEXT_RE.search(phrase) for phrase in (*categories, *geographies, *ambiguities)):
        raise ValueError("unsafe_candidate_text")
    measure = Measure.METADATA if operation == Operation.HIERARCHY_COUNT else (
        Measure.INDEX if operation == Operation.WEIGHTED_BASKET else Measure.PUBLISHED_YOY
    )
    return Proposal(
        operation=operation,
        measure=measure,
        # Binding always reads the original user request. Requiring the model to
        # copy an exact span lost apostrophes and normalized semantic aliases.
        scope_text=question,
        period_phrases=(),
        candidate_categories=tuple(categories),
        candidate_geographies=tuple(geographies),
        candidate_sectors=(),
        # Keep the frozen contract's intent field while deriving its display text
        # from the validated operation instead of a redundant model paraphrase.
        requested_output=_operation_output_label(operation),
        ambiguities=ambiguities,
    )


def _operation_output_label(operation: Operation) -> str:
    return {
        Operation.RETRIEVE: "CPI retrieval",
        Operation.RANK: "ranked CPI results",
        Operation.THRESHOLD: "CPI threshold matches",
        Operation.COMPARE: "CPI comparison",
        Operation.HIERARCHY_COUNT: "CPI hierarchy count",
        Operation.WEIGHTED_BASKET: "fixed-weight CPI basket",
        Operation.QUARTERLY_YOY: "quarterly CPI inflation",
        Operation.IMPUTATION_AUDIT: "CPI imputation audit",
        Operation.HYBRID: "CPI research with outside evidence",
    }[operation]


def _candidate_context(catalogue: CatalogueView, question: str, limit: int) -> dict[str, Any]:
    if len(catalogue.categories()) > 400:
        rich_view = getattr(catalogue, "model_category_view", None)
        if callable(rich_view):
            categories = [
                {"code": item["code"], "level": item["level"], "label": item["label"],
                 "parent_code": item["parent_code"]}
                for item in rich_view(question, limit=limit)
            ]
        else:
            categories = [
                {"code": category.code, "level": category.level}
                for category in catalogue.categories()[:limit]
            ]
    else:
        node_reader = getattr(catalogue, "category_nodes", None)
        if callable(node_reader):
            labels = {node.ref.code: node.label for node in node_reader()}
            parents = {node.ref.code: node.parent_code for node in node_reader()}
            categories = [
                {"code": category.code, "level": category.level, "label": labels.get(category.code),
                 "parent_code": parents.get(category.code), "parent_label": labels.get(parents.get(category.code))}
                for category in catalogue.categories()
            ]
        else:
            categories = [{"code": category.code, "level": category.level} for category in catalogue.categories()]
    return {
        "geographies": list(catalogue.geographies()),
        "sectors": list(catalogue.sectors()),
        "native_categories": categories,
    }


def _proposal_prompt(question: str, anchor: str, catalogue_view: dict[str, Any], repair: str | None = None) -> str:
    instructions = (
        "You are the semantic proposal stage for a bounded CPI planner. Return exactly one JSON object "
        "matching the supplied schema. Choose the single analytical operation. Use concepts only for a CPI "
        "category concept the deterministic parser cannot resolve from the request, or a place phrase that "
        "does not match a native geography. Each concept has kind category or geography and a short phrase "
        "copied from the user request. Do not extrapolate narrower classes from broad concepts. Unqualified "
        "household fuel inflation uses the documented electricity, gas and other fuels proxy, so omit any "
        "candidate category unless explicitly named or needed for disambiguation. Do not return dates, "
        "measures, sectors, native geography names, codes, "
        "or operation parameters as concepts: the local planner extracts and validates those from the original "
        "request. Common headline/overall CPI means the native GENERAL category. Emit an empty concepts list "
        "when no additional concept is needed. Emit ambiguities only for a genuine unresolved user choice "
        "that cannot be settled by explicit wording, deterministic extraction, or a documented default; ordinary "
        "requests have an empty ambiguities list. Do not answer the question, invent source identifiers, infer "
        "observations, write SQL, name tools, or add keys. Operation cues: ranking language selects rank; a "
        "numeric cutoff selects threshold; two requested quantities compared select compare; a fixed-weight "
        "basket selects weighted_basket; calendar-quarter analysis selects quarterly_yoy; imputation flags "
        "select imputation_audit; CPI analysis plus a request for outside dated evidence selects hybrid. Use "
        "retrieve for a direct CPI lookup. The latest-period anchor below comes from the catalogue, not the system date."
    )
    body = {
        "user_request": question,
        "latest_available_period_anchor": anchor,
        "catalogue_metadata_only": catalogue_view,
    }
    prompt = instructions + "\nINPUT JSON:\n" + json.dumps(body, ensure_ascii=False, separators=(",", ":"))
    if repair:
        prompt += ("\nThe prior response failed validation (" + repair + "). Remove an ungrounded "
                   "concept when no literal replacement is present. Return a valid object.")
    return prompt


def _copy_provider_with_budget(provider: StructuredProposalProvider, budget: Budget) -> StructuredProposalProvider:
    """Apply ceilings to the existing Ollama adapter without mutating a shared instance."""
    try:
        bounded = copy(provider)
    except Exception:
        bounded = provider
    if hasattr(bounded, "timeout"):
        bounded.timeout = min(float(getattr(bounded, "timeout")), budget.provider_timeout_s)
    if hasattr(bounded, "num_ctx"):
        bounded.num_ctx = min(int(getattr(bounded, "num_ctx")), budget.max_input_tokens)
    if hasattr(bounded, "num_predict"):
        bounded.num_predict = min(int(getattr(bounded, "num_predict")), budget.max_output_tokens)
    return bounded


class SemanticPlanner:
    """Model proposal with strict parse/repair and deterministic CPI grounding."""

    def __init__(self, provider: StructuredProposalProvider):
        self.provider = provider

    def propose(self, question: str, catalogue: CatalogueView, anchor: str, budget: Budget) -> ProposalResult:
        tracker = BudgetTracker(budget)
        trace: list[dict[str, Any]] = []
        try:
            tracker.check_question(question)
            periods = catalogue.periods()
            if not periods:
                return ProposalResult(None, 0, False, (), "catalogue_has_no_period_anchor")
            effective_anchor = anchor if anchor in periods else periods[-1]
            # Keep prompt metadata comfortably below the provider input ceiling;
            # the binder still grounds against the complete native catalogue.
            metadata = _candidate_context(catalogue, question, min(16, budget.max_categories))
            prompt = _proposal_prompt(question, effective_anchor, metadata)
            schema = proposal_schema()
            # Conservative preflight estimate; actual provider counts are checked on return.
            estimated_tokens = math.ceil(len(prompt.encode("utf-8")) / 2.5)
            if estimated_tokens > budget.max_input_tokens:
                raise BudgetExceeded("max_input_tokens_estimate", budget.max_input_tokens, estimated_tokens)
        except BudgetExceeded as error:
            return ProposalResult(None, 0, False, ({"event": "budget_rejected", "budget": error.budget_name},),
                                  "budget_exceeded")
        except Exception as error:
            return ProposalResult(None, 0, False, (), f"input_invalid:{type(error).__name__}")

        calls = 0
        repair_attempted = False
        repair_error: str | None = None
        while calls < min(2, budget.max_model_calls):
            call_started = perf_counter()
            try:
                bounded_provider = _copy_provider_with_budget(self.provider, budget)
                response = bounded_provider.propose(prompt, schema)
                elapsed = perf_counter() - call_started
            except Exception as error:
                failure_event = {
                    "event": "model_call_failed", "call": calls + 1,
                    "failure_type": type(error).__name__, "elapsed_s": round(perf_counter() - call_started, 4),
                }
                diagnostics = getattr(error, "diagnostics", None)
                if isinstance(diagnostics, dict):
                    for key in ("http_status", "http_outcome", "provider_error_type", "provider_error_code",
                                "provider_error_param", "sanitized_error_message", "safe_rate_limit_headers",
                                "request_id", "elapsed_s"):
                        if key in diagnostics:
                            failure_event[key] = diagnostics[key]
                trace.append(failure_event)
                json_generation_failure = (
                    isinstance(diagnostics, dict)
                    and diagnostics.get("http_status") == 400
                    and diagnostics.get("provider_error_code") == "json_validate_failed"
                )
                if json_generation_failure and calls == 0 and budget.max_model_calls >= 2:
                    calls = 1
                    repair_attempted = True
                    repair_error = "provider_json_validate_failed"
                    prompt = _proposal_prompt(question, effective_anchor, metadata, repair=repair_error)
                    continue
                return ProposalResult(None, calls + 1, repair_attempted, tuple(trace), "provider_unavailable")
            calls += 1
            raw = getattr(response, "response", None)
            if not isinstance(raw, str):
                trace.append({"event": "model_response_invalid", "call": calls, "reason": "response_not_text"})
                parse_error = "response_not_text"
                raw_hash = None
            else:
                raw_hash = sha256(raw.encode("utf-8", "replace")).hexdigest()
                parse_error = None
            input_tokens = getattr(response, "input_tokens", 0)
            output_tokens = getattr(response, "output_tokens", 0)
            try:
                tracker.record_model_call(
                    input_tokens=input_tokens if type(input_tokens) is int and input_tokens >= 0 else 0,
                    output_tokens=output_tokens if type(output_tokens) is int and output_tokens >= 0 else 0,
                )
            except BudgetExceeded as error:
                trace.append({"event": "budget_rejected", "call": calls, "budget": error.budget_name})
                return ProposalResult(None, calls, repair_attempted, tuple(trace), "budget_exceeded")
            trace.append({
                "event": "model_call", "call": calls,
                "provider": getattr(response, "model_identity", None) or getattr(self.provider, "model", "injected"),
                "input_tokens": input_tokens if type(input_tokens) is int else None,
                "output_tokens": output_tokens if type(output_tokens) is int else None,
                "elapsed_s": round(float(getattr(response, "elapsed_s", elapsed)), 4),
                "response_sha256": raw_hash,
                "finish_reason": getattr(response, "finish_reason", None),
                "model_identity": (getattr(response, "model_identity", None)
                    if isinstance(getattr(response, "model_identity", None), str)
                    and re.fullmatch(r'[A-Za-z0-9_.:/-]{1,160}', response.model_identity) else None),
            })
            provider_metadata = getattr(response, "provider_metadata", None)
            if isinstance(provider_metadata, dict):
                call_trace = trace[-1]
                for key in ("provider", "service_tier", "reasoning_tokens", "rate_limit_headers",
                            "context_budget", "strict_schema_compile", "response_mode"):
                    if key in provider_metadata:
                        call_trace[key] = provider_metadata[key]
            rejected_detail: dict[str, str] = {}
            if parse_error is None:
                try:
                    parsed = _strict_json_loads(raw)
                    proposal = _proposal_from_payload(parsed, question, catalogue)
                    trace.append({"event": "proposal_validated", "operation": proposal.operation.value,
                                  "measure": proposal.measure.value, "candidate_counts": {
                                      "categories": len(proposal.candidate_categories),
                                      "geographies": len(proposal.candidate_geographies),
                                      "sectors": len(proposal.candidate_sectors),
                                      "period_phrases": len(proposal.period_phrases),
                                  }})
                    return ProposalResult(proposal, calls, repair_attempted, tuple(trace), None)
                except (ValueError, TypeError, ContractError, json.JSONDecodeError) as error:
                    if isinstance(error, _GroundingError):
                        rejected_detail = {"rejected_value": error.sanitized_phrase, "detail": error.detail_reason}
                    parse_error = str(error) if str(error) in {
                        "proposal_keys", "operation_enum", "concepts_shape", "concepts_item", "concepts_kind",
                        "candidate_categories_duplicate", "candidate_geographies_duplicate", "ambiguities_shape",
                        "ambiguities_item", "ambiguities_duplicate", "candidate_not_grounded",
                        "duplicate_json_key", "non_finite_json_number", "unsafe_candidate_text",
                    } else (
                        str(error) if str(error).startswith("candidate_not_grounded:") and
                        str(error).split(":", 1)[1] in {
                            "candidate_categories", "candidate_geographies",
                        } else "invalid_json_or_schema"
                    )
            reject_event: dict[str, Any] = {"event": "proposal_parse_rejected", "call": calls, "reason": parse_error,
                                             "response_sha256": raw_hash}
            reject_event.update(rejected_detail)
            trace.append(reject_event)
            if calls == 1 and budget.max_model_calls >= 2:
                repair_attempted = True
                repair_error = (
                    f"{parse_error}: {rejected_detail['rejected_value']}"
                    if "rejected_value" in rejected_detail else parse_error
                )
                prompt = _proposal_prompt(question, effective_anchor, metadata, repair=repair_error)
                continue
            return ProposalResult(None, calls, repair_attempted, tuple(trace), "invalid_structured_proposal")
        return ProposalResult(None, calls, repair_attempted, tuple(trace), "model_call_budget_exhausted")

    def bind(self, proposal: Proposal, catalogue: CatalogueView) -> PlanV1 | Clarification | Unsupported:
        return self.bind_detailed(proposal, catalogue).result

    def bind_detailed(self, proposal: Proposal, catalogue: CatalogueView) -> BindingTrace:
        trace: list[dict[str, Any]] = [{"event": "binding_started"}]
        try:
            if not isinstance(proposal, Proposal):
                return BindingTrace(Clarification("A validated structured proposal is required."), tuple(trace))
            trace[0]["operation"] = proposal.operation.value
            candidates = (
                *proposal.period_phrases, *proposal.candidate_categories,
                *proposal.candidate_geographies, *proposal.candidate_sectors,
            )
            candidate_groups = (
                ("period_phrases", proposal.period_phrases),
                ("candidate_categories", proposal.candidate_categories),
                ("candidate_geographies", proposal.candidate_geographies),
                ("candidate_sectors", proposal.candidate_sectors),
            )
            if any(not _candidate_grounded(field, candidate, proposal.scope_text, catalogue)
                   for field, values in candidate_groups for candidate in values):
                return BindingTrace(Clarification("A proposal candidate is not grounded in the original request."),
                                    tuple(trace + [{"event": "binding_clarification", "reason": "candidate_not_grounded"}]))
            if _UNSAFE_TEXT_RE.search(proposal.requested_output) or any(
                _UNSAFE_TEXT_RE.search(candidate) for candidate in candidates
            ):
                return BindingTrace(Clarification("The proposal contains text outside the structured planning vocabulary."),
                                    tuple(trace + [{"event": "binding_clarification", "reason": "unsafe_proposal_text"}]))
            if proposal.ambiguities:
                external_only = (_operation_cue(proposal.scope_text) == (Operation.HYBRID,) and all(
                    re.fullmatch(r'\s*(?:the\s+)?(?:request\s+includes?\s+)?(?:socioeconomic\s+|economic\s+)?'
                                 r'(?:impact|weather|rainfall|policy|supply|context)\s+(?:which\s+)?(?:is\s+)?'
                                 r'not\s+(?:an?\s+)?(?:cpi|consumer price index)\s+measure\s*[.!]?\s*',
                                 ambiguity, re.I) for ambiguity in proposal.ambiguities))
                if not external_only:
                    return BindingTrace(Clarification(
                        "The proposal reports material ambiguity: " + "; ".join(proposal.ambiguities),
                        proposal.ambiguities,
                    ), tuple(trace + [{"event": "binding_clarification", "reason": "model_ambiguity"}]))
                trace.append({'event':'external_evidence_uncertainty_preserved', 'count':len(proposal.ambiguities)})

            expected = _operation_cue(proposal.scope_text)
            if expected is not None and proposal.operation not in expected:
                strong_count = (expected == (Operation.HIERARCHY_COUNT,)
                                and bool(re.search(r'\bhow many\b', proposal.scope_text, re.IGNORECASE)))
                explicit_core = (expected == (Operation.WEIGHTED_BASKET,)
                                 and bool(re.search(r'\bcore\s+(?:cpi|inflation)\b', proposal.scope_text, re.IGNORECASE)))
                compound_audit = expected == (Operation.HYBRID,) and _quarter_audit_requested(proposal.scope_text)
                reference_threshold = expected == (Operation.THRESHOLD,) and _national_reference_requested(proposal.scope_text)
                explicit_retrieval = expected == (Operation.RETRIEVE,)
                explicit_audit = expected == (Operation.IMPUTATION_AUDIT,) and bool(
                    re.search(r'\bimput(?:e|ed|ation)\b', proposal.scope_text, re.IGNORECASE))
                explicit_context = (expected == (Operation.HYBRID,) and
                    _contains_any(proposal.scope_text,(r'\bimpact\b',r'\bweather\b',r'\brainfall\b',
                        r'\bmandi\b',r'\bpolicy\b',r'\bsupply\s+factors?\b',r'\bdrove\b',r'\bcaus(?:e|ed)\b')))
                if strong_count or explicit_core or compound_audit or reference_threshold or explicit_context or explicit_retrieval or explicit_audit:
                    trace.append({'event':'operation_bound_from_explicit_request',
                                  'proposed':proposal.operation.value,'selected':expected[0].value})
                    proposal = replace(proposal, operation=expected[0],
                                       requested_output=_operation_output_label(expected[0]))
                else:
                    choices = tuple(item.value for item in expected)
                    return BindingTrace(Clarification(
                        f"The proposed {proposal.operation.value} operation conflicts with the request wording.", choices,
                    ), tuple(trace + [{"event": "binding_clarification", "reason": "operation_cue_conflict",
                                       "proposed": proposal.operation.value, "choices": choices}]))

            periods_result = _resolve_periods(proposal, catalogue)
            if isinstance(periods_result, (Clarification, Unsupported)):
                return BindingTrace(periods_result, tuple(trace + [{"event": "binding_clarification",
                    "reason": "period_resolution"}]))
            periods, quarters, method, date_conventions = periods_result
            if (_national_reference_requested(proposal.scope_text)
                    and any(not period.startswith('2026-') for period in periods)):
                return BindingTrace(Clarification('The state classification is available only for the 2026 capture.'),
                                    tuple(trace + [{'event':'binding_clarification','reason':'geography_vintage'}]))

            operation = proposal.operation
            measure = proposal.measure
            if operation == Operation.HIERARCHY_COUNT:
                measure = Measure.METADATA
            elif operation == Operation.WEIGHTED_BASKET:
                measure = Measure.INDEX
            elif operation == Operation.QUARTERLY_YOY:
                measure = Measure.PUBLISHED_YOY if method == "mean_monthly_yoy" else Measure.INDEX
            else:
                resolved_measure = _resolve_measure(proposal.scope_text, measure)
                if isinstance(resolved_measure, Clarification):
                    return BindingTrace(resolved_measure, tuple(trace + [{"event": "binding_clarification",
                        "reason": "measure_resolution"}]))
                if resolved_measure != measure:
                    trace.append({"event": "measure_bound_from_user_text", "model_measure": measure.value,
                                  "selected_measure": resolved_measure.value})
                measure = resolved_measure

            geographies_result = _resolve_geographies(proposal, catalogue)
            if isinstance(geographies_result, (Clarification, Unsupported)):
                return BindingTrace(geographies_result, tuple(trace + [{"event": "binding_clarification",
                    "reason": "geography_resolution"}]))
            geographies, geo_conventions, geo_mapping = geographies_result

            sectors_result = _resolve_sectors(proposal, catalogue)
            if isinstance(sectors_result, (Clarification, Unsupported)):
                return BindingTrace(sectors_result, tuple(trace + [{"event": "binding_clarification",
                    "reason": "sector_resolution"}]))
            sectors, sector_conventions, sector_mapping = sectors_result

            nodes = _rich_nodes(catalogue)
            category_result = _resolve_categories(proposal, catalogue, nodes)
            if isinstance(category_result, (Clarification, Unsupported)):
                return BindingTrace(category_result, tuple(trace + [{"event": "binding_clarification",
                    "reason": "category_resolution"}]))
            categories, category_conventions, category_mapping = category_result
            vegetable_roots = _fresh_vegetable_nodes(nodes)
            vegetable_aggregate = bool(vegetable_roots and
                {n.ref for n in vegetable_roots} <= set(categories) and
                not _contains_any(proposal.scope_text, (r'\bpulses?\b',)))
            if vegetable_aggregate and operation == Operation.RETRIEVE:
                trace.append({'event':'operation_bound_from_explicit_request',
                              'proposed':operation.value,'selected':Operation.HYBRID.value})
                operation = Operation.HYBRID

            series = SeriesKind.BACK if _contains_any(proposal.scope_text, (
                r"\bback[\s-]+series\b", r"\bbackseries\b",
                r"\blinked[\s-]+(?:back[\s-]+)?series\b", r"\b2012\s*[- ]base\b",
            )) else SeriesKind.CURRENT
            if series == SeriesKind.BACK and (
                geographies != ("All India",) or any(item.code != "GENERAL" for item in categories)
            ):
                return BindingTrace(Clarification(
                    "The native Back series supports All India General only. Confirm a Current series request or narrow to that scope.",
                    ("Current series", "Back series: All India General"),
                ), tuple(trace + [{"event": "binding_clarification", "reason": "back_series_scope"}]))

            capture = _latest_capture(catalogue)
            if not capture:
                return BindingTrace(Clarification("No available CPI source capture can be selected."),
                                    tuple(trace + [{"event": "binding_clarification", "reason": "capture_missing"}]))

            parameters_result = _parameters_for(
                operation, measure, proposal, catalogue, nodes, categories, geographies, sectors,
                periods, quarters, method, series,
            )
            if isinstance(parameters_result, (Clarification, Unsupported)):
                return BindingTrace(parameters_result, tuple(trace + [{"event": "binding_clarification",
                    "reason": "parameters"}]))
            parameters, final_categories, final_geographies, final_sectors, final_periods, external_requests, extra_conventions = parameters_result

            # Back series is restricted by the shared contract; reject before constructing PlanV1.
            if series == SeriesKind.BACK and (
                final_geographies != ("All India",) or any(item.code != "GENERAL" for item in final_categories)
            ):
                return BindingTrace(Clarification("The selected Back series scope is not supported."),
                                    tuple(trace + [{"event": "binding_clarification", "reason": "back_series_scope"}]))
            scope = Scope(
                dataset="cpi", base_year=2024, series=series, geographies=final_geographies,
                sectors=final_sectors, categories=final_categories, periods=final_periods, capture=capture,
            )
            budget_result = _check_default_scope_budget(scope)
            if budget_result is not None:
                return BindingTrace(budget_result, tuple(trace + [{"event": "binding_clarification",
                    "reason": "scope_budget"}]))
            convention_ids = list(date_conventions + geo_conventions + sector_conventions + category_conventions + extra_conventions)
            if series == SeriesKind.CURRENT:
                convention_ids.append("default.series.current")
            if measure == Measure.PUBLISHED_YOY:
                convention_ids.append("measure.published_yoy")
            if method == "ratio_of_quarter_mean_indices":
                convention_ids.append("quarter.ratio_of_mean_indices")
            elif method == "mean_monthly_yoy":
                convention_ids.append("quarter.mean_monthly_yoy")
            conventions = selected_conventions(*convention_ids)
            obligations = derive_obligations(operation, scope, parameters, external_requests)
            plan = PlanV1(
                schema_version="1", intent=proposal.requested_output.strip(), scope=scope,
                operation=operation, measure=measure, parameters=parameters,
                conventions=conventions, obligations=obligations, external_requests=external_requests,
            )
            trace.append({
                "event": "scope_candidates_bound",
                "native_category_refs": [item.to_dict() for item in final_categories],
                "geographies": list(final_geographies),
                "sectors": [sector.value for sector in final_sectors],
                "explicit_sector_override": bool(re.search(
                    r"\b(?:instead of|rather than|not)\b", proposal.scope_text, re.IGNORECASE
                )),
                "assumption_conventions": [item.id for item in conventions],
            })
            trace.append({
                "event": "binding_complete", "operation": operation.value, "measure": measure.value,
                "native_codes": [item.code for item in final_categories],
                "geographies": list(final_geographies), "sectors": [sector.value for sector in final_sectors],
                "periods": list(final_periods), "capture_selected": True,
                "convention_ids": [item.id for item in conventions],
            })
            trace.append({"event": "obligations_derived", "obligations": list(obligations)})
            return BindingTrace(plan, tuple(trace))
        except BudgetExceeded as error:
            return BindingTrace(Clarification(str(error)), tuple(trace + [{"event": "binding_clarification",
                "reason": "scope_budget", "budget": error.budget_name}]))
        except ContractError as error:
            return BindingTrace(Clarification(str(error)), tuple(trace + [{"event": "binding_clarification",
                "reason": "contract_validation"}]))
        except (ValueError, TypeError, KeyError) as error:
            return BindingTrace(Clarification(f"The request could not be grounded safely ({type(error).__name__})."),
                                tuple(trace + [{"event": "binding_clarification", "reason": "grounding_error"}]))


def _rich_nodes(catalogue: CatalogueView) -> tuple[CategoryNode, ...]:
    reader = getattr(catalogue, "category_nodes", None)
    if not callable(reader):
        return tuple(CategoryNode(item, item.code, None) for item in catalogue.categories())
    return tuple(reader())


def _node_by_code(nodes: tuple[CategoryNode, ...]) -> dict[str, CategoryNode]:
    return {node.ref.code: node for node in nodes}


def _latest_capture(catalogue: CatalogueView) -> str | None:
    captures = catalogue.captures()
    return captures[-1] if captures else None


def _quarter_audit_requested(text: str) -> bool:
    return (bool(re.search(r'\b(?:quarters?|q\s*[1-4])\b', text, re.IGNORECASE))
            and bool(re.search(r'\bimput(?:e|ed|ation)\b', text, re.IGNORECASE))
            and bool(re.search(r'\b(?:inflation|rates?|indices|indexes|index)\b', text, re.IGNORECASE)))


def _national_reference_requested(text: str) -> bool:
    return (bool(re.search(r'\b(?:all\s+states|which\s+states|states\s+(?:where|that|with)|state[- ]wise)\b', text, re.IGNORECASE))
            and bool(re.search(r'\b(?:all\s+india|national)\b', text, re.IGNORECASE))
            and bool(re.search(r'\b(?:exceed(?:ed|s)?|above|below|higher\s+than|lower\s+than)\b', text, re.IGNORECASE)))


def _operation_cue(text: str) -> tuple[Operation, ...] | None:
    # Strong operation words are used as consistency checks, never as a fallback planner.
    if _contains_any(text, (r"\bwhy\b", r"\bwhat (?:caused|drove)\b", r"\baffect(?:s|ed|ing)?\b",
                            r"\bimpact\b", r"\bevidence\b", r"\bresearch\b", r"\bexplain how\b",
                            r"\b(?:weather|rainfall|mandi|supply)\b.*\b(?:factors?|drove|caus(?:e|ed))\b")):
        return (Operation.HYBRID,)
    if _quarter_audit_requested(text):
        return (Operation.HYBRID,)
    if _contains_any(text, (r"\bweighted?\b", r"\bfixed[- ]weight(?:ed)?\b", r"\bbasket\b", r"\bcore\s+(?:cpi|inflation)\b", r"\bexclud(?:e|ing)\b.*\b(?:food|fuel|item)",
                            r"\bremove\b.*\b(?:food|fuel|item)")):
        return (Operation.WEIGHTED_BASKET,)
    if _contains_any(text, (r"\bquarter(?:ly)?\b.*\b(?:yoy|year[- ](?:on|over)[- ]year|inflation|rate)\b",
                            r"\b(?:yoy|year[- ](?:on|over)[- ]year)\b.*\bquarter(?:ly)?\b")):
        return (Operation.QUARTERLY_YOY,)
    if _contains_any(text, (r"\bimput(?:e|ed|ation)\b", r"\bdivision flags?\b", r"\bnull flags?\b")):
        return (Operation.IMPUTATION_AUDIT,)
    if _national_reference_requested(text):
        return (Operation.THRESHOLD,)
    if _contains_any(text, (r"\b(?:at least|at most|no less than|no more than|greater than|less than|above|below|over|under|exceeds?)\s+-?\d",
                            r"(?:>=|<=|>|<)\s*-?\d")):
        return (Operation.THRESHOLD,)
    if _contains_any(text, (r"\bcompare\b", r"\bversus\b", r"\bvs\.?\b", r"\bdifference\b", r"\bgap\b",
                            r"\bhow much (?:higher|lower|more|less)\b")):
        return (Operation.COMPARE,)
    if _contains_any(text, (r"\b(?:top|bottom)\s+\d+\b", r"\b(?:rank|ranking)\b", r"\bhighest\b", r"\blowest\b",
                            r"\bmost\b", r"\bleast\b", r"\blargest\b", r"\bsmallest\b")):
        return (Operation.RANK,)
    if _contains_any(text, (r"\bhow many\b.*\b(?:items?|groups?|divisions?|class(?:es)?|sub[- ]?class(?:es)?)\b",)):
        return (Operation.HIERARCHY_COUNT,)
    if (re.search(r'\b(?:show|list|report)\b', text, re.I)
            and re.search(r'\b(?:yoy|year[- ](?:on|over)[- ]year)\b', text, re.I)
            and not re.search(r'\b(?:which|higher|lower|faster|slower|more|less|change[ds]?)\b', text, re.I)):
        return (Operation.RETRIEVE,)
    return None


def _available_anchor(catalogue: CatalogueView) -> str | None:
    periods = catalogue.periods()
    return periods[-1] if periods else None


def _month_delta(period: str, offset: int) -> str:
    year, month = map(int, period.split("-"))
    ordinal = year * 12 + month - 1 + offset
    return f"{ordinal // 12:04d}-{ordinal % 12 + 1:02d}"


def _month_ordinal(period: str) -> int:
    year, month = map(int, period.split("-"))
    return year * 12 + month - 1


def _native_level(phrase: str) -> str:
    value = phrase.casefold().replace("-", " ").strip()
    if "sub" in value and "class" in value:
        return "sub_class"
    if value in {"classes", "class"}:
        return "class"
    return value[:-1] if value.endswith("s") else value


def _parse_quarters(text: str, anchor: str) -> tuple[str, ...]:
    found: list[str] = []
    ordinal_map = {"first": 1, "1st": 1, "second": 2, "2nd": 2, "third": 3, "3rd": 3, "fourth": 4, "4th": 4}
    interval = re.search(r'\bq\s*([1-4])\s*[-–—]\s*q\s*([1-4])\s*\)?\s*(?:of\s+)?(20\d{2})\b', text, re.IGNORECASE)
    if interval:
        start, end, year = map(int, interval.groups())
        return tuple(f'{year:04d}-Q{q}' for q in range(start, end + 1)) if start <= end else ()
    first_n = re.search(r'\bfirst\s+(one|two|three|four|[1-4])\s+quarters?\s+(?:of\s+)?(20\d{2})\b', text, re.IGNORECASE)
    if first_n:
        count = {'one':1,'two':2,'three':3,'four':4}.get(first_n.group(1).casefold())
        count = count or int(first_n.group(1))
        return tuple(f'{int(first_n.group(2)):04d}-Q{q}' for q in range(1,count+1))
    for match in _QUARTER_RE.finditer(text):
        if match.group(1) and match.group(2):
            quarter, year = int(match.group(1)), int(match.group(2))
        elif match.group(3) and match.group(4):
            year, quarter = int(match.group(3)), int(match.group(4))
        elif match.group(5) and match.group(6):
            quarter, year = ordinal_map[match.group(5).casefold()], int(match.group(6))
        elif match.group(7) and match.group(8):
            quarter, year = int(match.group(7)), int(match.group(8))
        else:
            continue
        found.append(f"{year:04d}-Q{quarter}")
    if found:
        return tuple(dict.fromkeys(found))
    if re.search(r"\b(last|previous|prior) quarter\b", text, re.IGNORECASE):
        year, month = map(int, anchor.split("-"))
        current_q = (month - 1) // 3 + 1
        if current_q == 1:
            return (f"{year - 1:04d}-Q4",)
        return (f"{year:04d}-Q{current_q - 1}",)
    if re.search(r"\b(?:this|current) quarter\b", text, re.IGNORECASE):
        year, month = map(int, anchor.split("-"))
        return (f"{year:04d}-Q{(month - 1) // 3 + 1}",)
    return ()


def _extract_month_mentions(text: str, anchor: str) -> tuple[str, ...]:
    found: list[tuple[int, str]] = []
    for match in _DATE_RE.finditer(text):
        found.append((match.start(), f"{match.group(1)}-{match.group(2)}"))
    for match in _MONTH_YEAR_RE.finditer(text):
        month = _MONTHS[match.group(1).casefold().rstrip(".")]
        found.append((match.start(), f"{match.group(2)}-{month:02d}"))
    for match in _YEAR_MONTH_RE.finditer(text):
        month = _MONTHS[match.group(2).casefold().rstrip(".")]
        found.append((match.start(), f"{match.group(1)}-{month:02d}"))
    # Month name without a year is tied to the anchor year, never the system clock.
    bare_month_re = re.compile(rf"\b({_MONTH_PATTERN})\.?\b(?!\s+20\d{{2}})", re.IGNORECASE)
    anchor_year = anchor[:4]
    for match in bare_month_re.finditer(text):
        if re.search(r"\b20\d{2}\s+$", text[max(0, match.start() - 8):match.start()]):
            continue
        month = _MONTHS[match.group(1).casefold().rstrip(".")]
        found.append((match.start(), f"{anchor_year}-{month:02d}"))
    found.sort()
    unique: list[str] = []
    for _, period in found:
        if period not in unique:
            unique.append(period)
    return tuple(unique)


def _resolve_periods(proposal: Proposal, catalogue: CatalogueView):
    text = proposal.scope_text
    available = set(catalogue.periods())
    anchor = _available_anchor(catalogue)
    if not anchor:
        return Clarification("The catalogue has no available monthly period to anchor this request.")
    if proposal.operation == Operation.HIERARCHY_COUNT:
        return (), (), None, ()
    quarters = _parse_quarters(text, anchor)
    operation = proposal.operation
    method = None
    if operation == Operation.IMPUTATION_AUDIT and quarters:
        periods = tuple(sorted({f'{int(q[:4]):04d}-{month:02d}' for q in quarters
                                for month in range((int(q[-1])-1)*3+1, (int(q[-1])-1)*3+4)}))
        if not set(periods) <= available:
            return Clarification('The requested audit quarter is not available in the native catalogue.')
        return periods, quarters, None, ()
    if operation == Operation.QUARTERLY_YOY or (operation == Operation.HYBRID and _quarter_audit_requested(text)):
        if not quarters:
            return Clarification("Specify a calendar quarter, such as Q2 2026.", ("YYYY-Q1", "YYYY-Q2", "YYYY-Q3", "YYYY-Q4"))
        if re.search(r"\b(?:mean|average)\s+(?:of\s+)?monthly\s+(?:yoy|rates?)\b", text, re.IGNORECASE):
            method = "mean_monthly_yoy"
        else:
            method = "ratio_of_quarter_mean_indices"
        periods: list[str] = []
        for quarter in quarters:
            year, q = int(quarter[:4]), int(quarter[-1])
            start_month = (q - 1) * 3 + 1
            current = [f"{year:04d}-{month:02d}" for month in range(start_month, start_month + 3)]
            periods.extend(current)
            if method == "ratio_of_quarter_mean_indices":
                periods.extend(f"{year - 1:04d}-{month:02d}" for month in range(start_month, start_month + 3))
        periods = sorted(set(periods))
        if not set(periods) <= available:
            return Clarification("The requested quarter does not have all required native monthly periods.",
                                 tuple(sorted(set(periods) & available)))
        return tuple(periods), quarters, method, ()

    if operation == Operation.HYBRID and quarters:
        periods = tuple(sorted({f'{int(q[:4]):04d}-{month:02d}' for q in quarters
                                for month in range((int(q[-1])-1)*3+1, (int(q[-1])-1)*3+4)}))
        if not set(periods) <= available:
            return Clarification('The requested quarter has unavailable native months.')
        return periods, quarters, None, ()

    if _contains_any(text, (r"\bthis month\b", r"\bcurrent month\b", r"\blatest\b", r"\bmost recent\b")):
        explicit = _extract_month_mentions(text, anchor)
        periods = explicit or (anchor,)
        conventions = ("date.relative.latest_capture",)
    elif re.search(r"\b(last|previous|prior)\s+(\d+)\s+months?\b", text, re.IGNORECASE):
        match = re.search(r"\b(last|previous|prior)\s+(\d+)\s+months?\b", text, re.IGNORECASE)
        count = int(match.group(2))
        if not 1 <= count <= 36:
            return Clarification("Relative month range exceeds the 36-month planner limit.")
        explicit = _extract_month_mentions(text, anchor)
        if len(explicit) >= 2 and re.search(r'\b(?:from|through|until|to)\b',text,re.IGNORECASE):
            start, end = min(explicit,key=_month_ordinal), max(explicit,key=_month_ordinal)
            span = _month_ordinal(end) - _month_ordinal(start) + 1
            if span != count:
                return Clarification('The explicit month range conflicts with the requested number of months.')
            periods = tuple(_month_delta(start,index) for index in range(span))
            conventions = ()
        else:
            offset = 0 if match.group(1).casefold() == "last" else 1
            periods = tuple(_month_delta(anchor, -(offset + idx)) for idx in range(count))
            conventions = ("date.relative.latest_capture",)
    elif re.search(r"\b(last|previous|prior) month\b", text, re.IGNORECASE):
        periods = (_month_delta(anchor, -1),)
        conventions = ("date.relative.latest_capture",)
    else:
        mentions = _extract_month_mentions(text, anchor)
        if mentions:
            if len(mentions) > 1 and re.search(r"\b(from|through|until|to)\b", text, re.IGNORECASE):
                start, end = min(mentions, key=_month_ordinal), max(mentions, key=_month_ordinal)
                span = _month_ordinal(end) - _month_ordinal(start) + 1
                if span > 36:
                    return Clarification("The requested monthly range exceeds the 36-month planner limit.")
                periods = tuple(_month_delta(start, offset) for offset in range(span))
            else:
                periods = tuple(sorted(set(mentions), key=_month_ordinal))
            conventions = ("date.relative.latest_capture",) if any(
                re.search(rf"\b{re.escape(month_name)}\b(?!\s+20\d{{2}})", text, re.IGNORECASE)
                for month_name in _MONTHS
            ) else ()
        elif re.search(r"\b20\d{2}\b", text):
            return Clarification("CPI observations are monthly; add a month or calendar quarter to the year.")
        else:
            periods = (anchor,)
            conventions = ("date.relative.latest_capture",)
    periods = tuple(sorted(set(periods), key=_month_ordinal))
    if len(periods) > 36:
        return Clarification("The requested monthly scope exceeds the 36-month planner limit.")
    missing = tuple(period for period in periods if period not in available)
    if missing:
        return Clarification("One or more requested months are outside the available CPI catalogue.", missing)
    return tuple(periods), (), None, conventions


def _resolve_geographies(proposal: Proposal, catalogue: CatalogueView):
    text = proposal.scope_text
    available = catalogue.geographies()
    if _national_reference_requested(text):
        if re.search(r'\bterritor(?:y|ies)\b|\buts?\b', text, re.IGNORECASE):
            values = tuple(name for name in available if name != 'All India')
            return values, (), ({'phrase':'subnational candidates','native':'all native subnational geographies'},)
        values = states_in_capture(available)
        if values is None:
            return Clarification('The state-only classification does not match the native CPI geography universe.')
        return values, ('geography.states_2026',), ({'phrase':'states','native':'28 states, union territories excluded'},)
    selected: list[str] = []
    mapping: list[dict[str, str]] = []
    for name in sorted(available, key=len, reverse=True):
        if _has_phrase(text, name):
            selected.append(name)
            mapping.append({"phrase": name, "native": name})
    for candidate in proposal.candidate_geographies:
        key = _normal(candidate)
        sector_alias_words = {'village','villages','city','cities','town','towns','rural','urban'}
        qualifier_words = {'across','in','the','all','india','national','nationwide','countrywide'}
        candidate_words = set(key.split())
        if candidate_words & sector_alias_words and candidate_words <= sector_alias_words | qualifier_words:
            mapping.append({'phrase':candidate, 'native':'population sector and geography qualifiers'})
            continue
        if key in {"state", "states", "all states", "states and uts", "all states and uts",
                   "subnational geographies", "across states"}:
            selected.extend(name for name in available if name != "All India")
            mapping.append({"phrase": candidate, "native": "all native subnational geographies"})
            continue
        if key in {"india", "national", "nationwide", "countrywide", "all india"}:
            if "All India" in available and "All India" not in selected:
                selected.append("All India")
                mapping.append({"phrase": candidate, "native": "All India"})
            continue
        matches = [name for name in available if _normal(name) == key]
        if len(matches) == 1:
            if matches[0] not in selected:
                selected.append(matches[0])
            mapping.append({"phrase": candidate, "native": matches[0]})
        elif not matches:
            return Clarification(f"The requested geography {candidate!r} is not in the native CPI catalogue.", available)
        else:
            return Clarification(f"The geography phrase {candidate!r} matches multiple native places.", tuple(matches))
    # Generic nationwide expressions are exact aliases, never partial city/state matches.
    if not selected and _contains_any(text, (r"\bnational(?:ly)?\b", r"\bnationwide\b", r"\bcountrywide\b",
                                                   r"\bacross india\b", r"\bindia wide\b")):
        if "All India" in available:
            selected = ["All India"]
            mapping.append({"phrase": "nationwide alias", "native": "All India"})
    if not selected and _contains_any(text, (r"\ball states\b", r"\bstates and uts\b", r"\bacross states\b")):
        selected = [name for name in available if name != "All India"]
        mapping.append({"phrase": "all states and union territories", "native": "all native subnational geographies"})
    if not selected and proposal.operation in {Operation.RANK, Operation.THRESHOLD} and _contains_any(
        text, (r"\bstates?\b", r"\bstate[- ]wise\b")
    ):
        selected = [name for name in available if name != "All India"]
        mapping.append({"phrase": "state universe", "native": "all native subnational geographies"})
    if not selected:
        if _contains_any(text, (r"\bdistrict\b", r"\bdistricts\b")) or (
            _contains_any(text, (r"\bcity\b",)) and not _contains_any(
                text, (r"\bcity[- ]dwellers?\b", r"\bcity residents?\b", r"\burban population\b", r"\bcity[- ]dwelling\b")
            )
        ):
            return Clarification("The native CPI geography catalogue does not include city or district series.", available)
        if _contains_any(text, (
            r"\b(?:coastal|inland|hilly|mountain(?:ous)?|desert|arid|tribal|border|peri[- ]?urban|suburban|"
            r"metropolitan|metro|north(?:ern)?|south(?:ern)?|east(?:ern)?|west(?:ern)?|central|"
            r"north[- ]?east(?:ern)?)\s+(?:areas?|regions?|zones?|belts?|corridors?|cities|towns|"
            r"villages?|states?|districts?)\b",
            r"\b(?:taluks?|tehsils?|wards?|localit(?:y|ies)|neighbourhoods?|neighborhoods?|metros?|"
            r"metropolitan|tier[- ]?[123])\b",
            r"\b(?:in|across|for)\s+(?:the\s+)?(?:coast|coastal|hills?|plains?|border|suburbs?)\b",
        )):
            return Clarification(
                "The requested geographic region is not represented in the native CPI catalogue. "
                "Select All India or a native state/union territory.",
                available,
            )
        selected = ["All India"] if "All India" in available else []
        if not selected:
            return Clarification("No default native CPI geography is available.")
        conventions = ("default.geography.all_india",)
    else:
        conventions = ()
    selected = list(dict.fromkeys(selected))
    return tuple(selected), conventions, tuple(mapping)


def _resolve_sectors(proposal: Proposal, catalogue: CatalogueView):
    text = proposal.scope_text
    available = catalogue.sectors()
    sector_aliases = (
        ("Rural", (r"\brural\b", r"\bvillage(?:s)?\b", r"\bvillage[- ]dwellers?\b", r"\bcountryside\b")),
        ("Urban", (r"\burban\b", r"\bcit(?:y|ies)\b", r"\bcity[- ]dwellers?\b", r"\btown(?:s)?\b", r"\btown[- ]dwellers?\b")),
        ("Combined", (r"\bcombined\b", r"\ball[- ]india combined\b")),
    )
    explicit: list[str] = []
    mapping: list[dict[str, str]] = []
    for candidate in proposal.candidate_sectors:
        normalized_candidate = _normal(candidate)
        native = next((name for name in available if _normal(name) == normalized_candidate), None)
        if native is None:
            native = next((name for name, patterns in sector_aliases if _contains_any(candidate, patterns)), None)
        if native is None:
            return Clarification(f"The candidate sector {candidate!r} has no native CPI binding.", available)
    for native, patterns in sector_aliases:
        if native in available and _contains_any(text, patterns):
            explicit.append(native)
            matching = next((m.group(0) for pattern in patterns if (m := re.search(pattern, text, re.IGNORECASE))), native)
            mapping.append({"phrase": matching, "native": native})
    override = re.search(
        r"\b(?:use|select|set|make|switch to)\s+(rural|urban|combined)\b.*?\b(?:instead of|rather than|not)\s+(rural|urban|combined)\b",
        text, re.IGNORECASE,
    )
    if override:
        chosen = override.group(1).title()
        explicit = [chosen]
        mapping.append({"phrase": override.group(1), "native": chosen, "override": "explicit user choice"})
    elif len(explicit) > 1 and proposal.operation not in {Operation.COMPARE, Operation.HYBRID, Operation.RANK}:
        negative = re.search(r"\b(rural|urban|combined)\b\s*(?:,|but)?\s*not\s+\b(rural|urban|combined)\b", text, re.IGNORECASE)
        if negative:
            explicit = [negative.group(1).title()]
        else:
            return Clarification("The request names multiple sectors without saying to compare them.", tuple(explicit))
    if explicit:
        if proposal.operation == Operation.COMPARE:
            def mentioned_at(name):
                patterns = next(patterns for native, patterns in sector_aliases if native == name)
                positions = [m.start() for pattern in patterns if (m := re.search(pattern, text, re.IGNORECASE))]
                return min(positions) if positions else len(text)
            explicit.sort(key=mentioned_at)
        return tuple(dict.fromkeys(explicit)), (), tuple(mapping)
    if _contains_any(text, (r"\bacross sectors\b", r"\ball sectors\b")):
        return tuple(name for name in ("Rural", "Urban", "Combined") if name in available), (), (
            {"phrase": "all native sectors", "native": "Rural, Urban, Combined"},
        )
    if _contains_any(text, (r"\brural and urban\b", r"\burban and rural\b")):
        return tuple(name for name in ("Rural", "Urban") if name in available), (), (
            {"phrase": "rural and urban", "native": "Rural, Urban"},
        )
    if "Combined" not in available:
        return Clarification("No native Combined sector is available for the documented default.")
    return ("Combined",), ("default.sector.combined",), ()


def _find_general(nodes: tuple[CategoryNode, ...]) -> CategoryNode | None:
    return next((node for node in nodes if node.ref.code == "GENERAL" and node.ref.level == "general"), None)


_FRESH_VEGETABLE_LABELS = (
    'leafy or stem vegetables fresh or chilled', 'fruit bearing vegetables fresh or chilled',
    'green leguminous vegetables fresh or chilled', 'other vegetables fresh or chilled',
)


def _fresh_vegetable_nodes(nodes):
    matched = tuple(n for label in _FRESH_VEGETABLE_LABELS for n in nodes
                    if n.ref.level == 'sub_class' and _normal(n.label) == label)
    return matched if len(matched) == len(_FRESH_VEGETABLE_LABELS) else ()


def _category_alias_nodes(text: str, nodes: tuple[CategoryNode, ...]) -> tuple[CategoryNode, ...]:
    if _contains_any(text, (r"\bheadline\b", r"\boverall\b", r"\bgeneral\s+cpi\b", r"\bheadline inflation\b")):
        general = _find_general(nodes)
        return (general,) if general else ()
    vegetable_basket = bool(re.search(r'\bveg(?:etables?|gies)?\b', text, re.I)) and not re.search(
        r'\b(?:other|leafy|stem|fruit[- ]bearing|leguminous|dried|frozen|processed|pickled) (?:fresh )?vegetables?\b',
        text, re.I,
    )
    if vegetable_basket and _contains_any(text, (r'\bspices?\b',)):
        vegetables = _fresh_vegetable_nodes(nodes)
        spices = [n for n in nodes if n.ref.level == 'sub_class'
                  and {'spices','herbs','seeds'} <= set(_normal(n.label).split())]
        if vegetables and len(spices) == 1:
            return (*vegetables, spices[0])
    if (_contains_any(text, (r'\bfuel\b',)) and not _contains_any(text, (r'\b(?:transport|petrol|diesel)\b',))
            and not any(_has_phrase(text, n.label) for n in nodes if n.ref.level == 'item' and 'fuel' in _normal(n.label))):
        fuel = [n for n in nodes if n.ref.level == 'group'
                and _normal(n.label) == 'electricity gas and other fuels']
        if len(fuel) == 1:
            return (fuel[0],)
    if (vegetable_basket
            and _contains_any(text, (r'\bpulses?\b',))
            and not _contains_any(text, (r'\b(?:versus|compare)\b',))):
        labels = (*_FRESH_VEGETABLE_LABELS, 'pulses')
        candidates = [n for label in labels for n in nodes if n.ref.level == 'sub_class' and _normal(n.label) == label]
        if len(candidates) == len(labels):
            return tuple(candidates)
    if (vegetable_basket
            and not _contains_any(text, (r'\b(?:pulses?|spices?)\b',))):
        fresh = _fresh_vegetable_nodes(nodes)
        if fresh:
            return fresh
    if vegetable_basket and _contains_any(text, (r"\bfresh\s+vegetables?\b",)):
        fresh = _fresh_vegetable_nodes(nodes)
        if fresh:
            return fresh
        exact = [node for node in nodes if "fresh vegetable" in _normal(node.label)]
        if len(exact) == 1:
            return (exact[0],)
        if len(exact) > 1:
            return tuple(exact)
        fresh_subclasses = [
            node for node in nodes
            if node.ref.level == "sub_class" and "vegetable" in _normal(node.label)
            and _contains_any(node.label, (r"\bfresh\b", r"\bchilled\b"))
        ]
        if fresh_subclasses:
            return tuple(fresh_subclasses)
    rich = next((node for node in nodes if "fresh vegetables" == _normal(node.label)), None)
    if rich and vegetable_basket:
        return (rich,)
    return ()


def _resolve_categories(proposal: Proposal, catalogue: CatalogueView, nodes: tuple[CategoryNode, ...]):
    text = proposal.scope_text
    mapping: list[dict[str, str]] = []
    selected: list[CategoryNode] = []
    enumerates_divisions = bool(re.search(
        r'\b(?:each|all)(?:\s+of)?\s+(?:the\s+)?(?:\d+\s+)?divisions?\b', text, re.IGNORECASE))
    if enumerates_divisions and proposal.operation in {Operation.COMPARE, Operation.HIERARCHY_COUNT}:
        selected = [node for node in nodes if node.ref.level == 'division']
        if not selected:
            return Clarification('The native catalogue has no division hierarchy.')
        count = re.search(r'\b(?:each|all)(?:\s+of)?\s+(?:the\s+)?(\d+)\s+divisions?\b', text, re.IGNORECASE)
        if count and int(count.group(1)) != len(selected):
            return Clarification('The requested division count does not match the native catalogue.')
        if any(_has_phrase(text, node.label) for node in selected):
            return Clarification('Specify whether to use all native divisions or only the named divisions.')
        return tuple(node.ref for node in selected), (), tuple(
            {'phrase':'each native division','code':node.ref.code,'level':node.ref.level} for node in selected)
    if proposal.operation == Operation.WEIGHTED_BASKET and _contains_any(
            text, (r'\bcore\s+(?:cpi|inflation)\b',)):
        return (), (), ()
    code_mentions = re.findall(r'\b(division|group|class|sub[- ]?class|item|category)\s+codes?\s*(?:[\'\"]([a-z0-9]+(?:\.[a-z0-9]+)*)[\'\"]|([0-9]+(?:\.[0-9]+)*))',
                               text, re.IGNORECASE)
    if code_mentions:
        by_code = _node_by_code(nodes)
        for level, quoted, unquoted in code_mentions:
            code = quoted or unquoted
            node = by_code.get(code)
            declared = _native_level(level)
            if node is None or (declared != 'category' and node.ref.level != declared):
                return Clarification('A requested native category code or its declared level is unavailable.')
            if node.ref.code not in {n.ref.code for n in selected}:
                selected.append(node)
        selected_codes = {n.ref.code for n in selected}
        for candidate in proposal.candidate_categories:
            exact = [n for n in nodes if n.ref.code == candidate.strip() or _normal(n.label) == _normal(candidate)]
            if exact and not any(n.ref.code in selected_codes for n in exact):
                return Clarification('A proposed category label conflicts with the explicitly named native codes.')
        return tuple(n.ref for n in selected), (), tuple(
            {'phrase':'explicit native code','code':n.ref.code,'level':n.ref.level} for n in selected)
    alias_nodes = _category_alias_nodes(text, nodes)
    if (not alias_nodes and not proposal.candidate_categories and _contains_any(text, (r'\bveg(?:etables?|gies)?\b',))
            and _contains_any(text, (r'\bspices?\b',))):
        return Clarification('The separate native fresh-vegetable and spice categories are unavailable.')
    if (not alias_nodes and not proposal.candidate_categories and _contains_any(text, (r'\bveg(?:etables?|gies)?\b',))
            and _contains_any(text, (r'\bpulses?\b',))):
        return Clarification('Specify the native vegetable and pulse categories; the available aggregate includes additional foods.')
    if alias_nodes:
        selected.extend(alias_nodes)
        mapping.extend({"phrase": "headline/overall alias" if node.ref.code == "GENERAL" else
                        ("vegetables and pulses aggregate proxy" if node.ref.level == 'class' else "fresh vegetables alias"),
                        "code": node.ref.code, "level": node.ref.level} for node in alias_nodes)
    else:
        by_code = _node_by_code(nodes)
        for candidate in proposal.candidate_categories:
            if proposal.operation == Operation.WEIGHTED_BASKET and _normal(candidate) in {
                "non food", "nonfood", "whole basket", "full basket", "all items",
            }:
                continue
            direct = by_code.get(candidate.strip())
            if direct:
                matches = (direct,)
            else:
                matches = catalogue.resolve_category(candidate) if callable(getattr(catalogue, "resolve_category", None)) else ()
                if not matches:
                    normalized = _normal(candidate)
                    matches = tuple(node for node in nodes if _normal(node.label) == normalized)
            if len(matches) == 1:
                selected.append(matches[0])
                mapping.append({"phrase": candidate, "code": matches[0].ref.code, "level": matches[0].ref.level})
            elif len(matches) > 1:
                return Clarification(f"Category phrase {candidate!r} maps to more than one native CPI category.",
                                     tuple(f"{node.label} ({node.ref.code}, {node.ref.level})" for node in matches))
            else:
                return Clarification(f"Category phrase {candidate!r} has no native CPI binding.")
    if not selected:
        exact_mentions = [node for node in nodes if node.label and _has_phrase(text, node.label)]
        if exact_mentions:
            selected.extend(node for node in exact_mentions if not any(
                _normal(other.label) != _normal(node.label) and _has_phrase(other.label, node.label)
                for other in exact_mentions
            ))
            if len({_normal(node.label) for node in selected}) != len(selected):
                return Clarification('A named category has multiple native levels. Specify the level or code.',
                                     tuple(f'{node.label} ({node.ref.code})' for node in selected))
            mapping.extend({"phrase": node.label, "code": node.ref.code, "level": node.ref.level} for node in selected)
    if not selected and proposal.operation == Operation.WEIGHTED_BASKET and _contains_any(
        text, (r"\bnon[- ]?food\b", r"\bwhole\s+(?:cpi\s+)?basket\b", r"\ball\s+(?:native\s+)?items\b", r"\bfull[- ]basket\b")
    ):
        return (), (), ()
    if not selected and _contains_any(text, (r"\bcore inflation\b", r"\bcore cpi\b")):
        return Clarification(
            "Core CPI is not a native CPI measure. The available ex-food-and-fuel proxy requires explicit confirmation of its category exclusions.",
            ("Use the documented ex-food-and-fuel proxy", "Select a native category"),
        )
    if not selected:
        return Clarification("Name a native CPI category or use headline/overall CPI for GENERAL.",
                             tuple(f"{node.label} ({node.ref.code})" for node in nodes if node.ref.level == "division"))
    # The model may omit a second category named by the user. Add exact native
    # division names, and refuse ambiguous abbreviated conjunctions rather than
    # silently executing a narrower interpretation.
    selected_codes = {n.ref.code for n in selected}
    for node in (n for n in nodes if n.ref.level == 'division' and n.ref.code not in selected_codes):
        if _has_phrase(text, node.label):
            selected.append(node)
            mapping.append({'phrase':node.label,'code':node.ref.code,'level':node.ref.level})
            continue
        first = _normal(node.label).split()[0] if _normal(node.label) else ''
        if (len(first) >= 5 and re.search(r'\band\s+(?:the\s+)?' + re.escape(first) + r'\b', text, re.I)):
            candidates = catalogue.resolve_category(first) if callable(getattr(catalogue,'resolve_category',None)) else ()
            if len(candidates) == 1 and candidates[0].ref.code == node.ref.code:
                selected.append(node)
                mapping.append({'phrase':first,'code':node.ref.code,'level':node.ref.level})
            else:
                return Clarification(f'The additional category {first!r} is ambiguous; specify its native category.',
                                     tuple(f'{n.label} ({n.ref.code})' for n in candidates))
    # Remove ancestor/descendant duplicates while preserving distinct categories.
    unique = {node.ref.code: node for node in selected}
    selected = list(unique.values())
    convention_ids = []
    if vegetable_refs := _fresh_vegetable_nodes(nodes):
        if ({n.ref for n in vegetable_refs} <= {n.ref for n in selected}
                and not any(_normal(n.label) == 'pulses' for n in selected)):
            convention_ids.append('category.fresh_vegetable_basket')
    if (len(selected) == 5 and any(_normal(n.label) == 'pulses' for n in selected)
            and all(n.ref.level == 'sub_class' for n in selected)):
        convention_ids.append('category.vegetables_pulses_subclasses')
    if any(node.ref.code == "GENERAL" for node in selected) and _contains_any(text, (r"\bheadline\b", r"\boverall\b")):
        convention_ids.append("measure.headline.general")
    if any("fresh vegetable" in _normal(node.label) for node in selected):
        convention_ids.append("category.fresh_vegetables_native")
    if any(node.ref.level == 'class' and {'vegetables','tubers','pulses'} <= set(_normal(node.label).split())
           for node in selected):
        convention_ids.append('category.vegetables_pulses_aggregate')
    if any(_normal(node.label) == 'electricity gas and other fuels' for node in selected):
        convention_ids.append('category.household_fuel_proxy')
    if (any(node.ref.level == 'class' and 'vegetables' in _normal(node.label).split() for node in selected)
            and any(node.ref.level == 'sub_class' and 'spices' in _normal(node.label).split() for node in selected)):
        convention_ids.append('category.vegetables_spices_aggregates')
    return tuple(node.ref for node in selected), tuple(convention_ids), tuple(mapping)


def _resolve_measure(text: str, proposed: Measure) -> Measure | Clarification:
    normalized = text.casefold()
    yoy_cue = bool(re.search(
        r"\b(?:yoy|year[- ](?:on|over)[- ]year|inflation|published rate|inflation rate|percentage change)\b", normalized
    ))
    index_cue = bool(re.search(r"\b(?:index|index level|price level)\b", normalized))
    override = re.search(
        r"\buse\s+(?:the\s+)?(index(?: level)?|published (?:yoy )?rate|inflation rate|yoy|year[- ](?:on|over)[- ]year)\b"
        r".*?\b(?:instead of|rather than|not)\s+(?:the\s+)?(index(?: level)?|published (?:yoy )?rate|inflation rate|yoy|year[- ](?:on|over)[- ]year)\b",
        normalized,
    )
    if override:
        selected = Measure.INDEX if "index" in override.group(1) else Measure.PUBLISHED_YOY
        return selected
    if yoy_cue and index_cue:
        return Clarification(
            "This request asks for both index levels and published YoY rates (a compound multi-measure request "
            "not executed in a single plan). Select one measure to continue.",
            (Measure.INDEX.value, Measure.PUBLISHED_YOY.value),
        )
    if yoy_cue:
        return Measure.PUBLISHED_YOY
    if index_cue:
        return Measure.INDEX
    if proposed == Measure.METADATA:
        return Clarification("A metadata-only measure is supported only for native hierarchy counts.")
    return proposed


def _decimal_after_operator(text: str) -> tuple[str, str] | None:
    patterns = (
        (r"\b(?:at least|no less than)\s+(-?\d+(?:\.\d+)?)", "gte"),
        (r"\b(?:at most|no more than)\s+(-?\d+(?:\.\d+)?)", "lte"),
        (r"\b(?:greater than|more than|above|over|exceeds?)\s+(-?\d+(?:\.\d+)?)", "gt"),
        (r"\b(?:less than|below|under)\s+(-?\d+(?:\.\d+)?)", "lt"),
        (r"\b(?:greater than|more than|above|over|exceeds?)\s+(-?\d+(?:\.\d+)?)\s*%", "gt"),
    )
    for pattern, operator in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            return operator, match.group(1)
    return None


def _rank_target(text: str, categories: tuple[CategoryRef, ...], geographies: tuple[str, ...], sectors: tuple[str, ...]):
    if _contains_any(text, (r"\bstates?\b", r"\bgeograph(?:y|ies)\b", r"\bterritor(?:y|ies)\b")):
        return "geography"
    if _contains_any(text, (r"\bsectors?\b", r"\bpopulations?\b")):
        return "sector"
    level_word = re.search(r"\b(items?|groups?|divisions?|classes?|sub[- ]classes?)\b", text, re.IGNORECASE)
    if level_word or _contains_any(text, (r"\bcategories\b", r"\bcommodit(?:y|ies)\b")):
        return "category"
    counts = {"geography": len(geographies), "sector": len(sectors), "category": len(categories)}
    candidates = [key for key, value in counts.items() if value > 1]
    return candidates[0] if len(candidates) == 1 else None


def _category_universe(nodes: tuple[CategoryNode, ...], selected: tuple[CategoryRef, ...], level: str | None):
    by_code = _node_by_code(nodes)
    children: dict[str, list[CategoryNode]] = {}
    for node in nodes:
        if node.parent_code is not None:
            children.setdefault(node.parent_code, []).append(node)
    if level is None:
        return tuple(selected)
    universe: dict[str, CategoryRef] = {}
    for ref in selected:
        root = by_code.get(ref.code)
        if root is None:
            continue
        candidates = [root]
        frontier = [(root.ref.code, 0)]
        seen = {root.ref.code}
        while frontier:
            parent, depth = frontier.pop(0)
            if depth >= 32:
                continue
            for child in children.get(parent, ()):
                if child.ref.code in seen:
                    continue
                seen.add(child.ref.code)
                candidates.append(child)
                frontier.append((child.ref.code, depth + 1))
        for node in candidates:
            if node.ref.level == level:
                universe[node.ref.code] = node.ref
    return tuple(universe.values())


def _parameters_for(operation, measure, proposal, catalogue, nodes, categories, geographies, sectors,
                    periods, quarters, method, series):
    text = proposal.scope_text
    external_requests: tuple[ExternalRequest, ...] = ()
    conventions: list[str] = []
    final_categories = tuple(categories)
    final_geographies = tuple(geographies)
    final_sectors = tuple(Sector(item) for item in sectors)
    final_periods = tuple(periods)
    if operation == Operation.RETRIEVE:
        return (RetrieveParams(), final_categories, final_geographies, final_sectors, final_periods, (), ())
    if operation == Operation.RANK:
        target = _rank_target(text, final_categories, final_geographies, sectors)
        if target is None:
            return Clarification("Specify what to rank: geographies, sectors, or native categories.",
                                 ("geographies", "sectors", "categories"))
        number_words = dict(zip(('one', 'two', 'three', 'four', 'five', 'six', 'seven', 'eight', 'nine',
                                 'ten', 'eleven', 'twelve', 'thirteen', 'fourteen', 'fifteen', 'sixteen',
                                 'seventeen', 'eighteen', 'nineteen', 'twenty', 'thirty', 'forty'),
                                (*range(1, 21), 30, 40)))
        number = r"(?:\d+|" + '|'.join(number_words) + r")"
        n_match = re.search(r"\b(?:top|bottom|rank)\s+(?:the\s+)?(" + number + r")\b", text, re.IGNORECASE)
        if n_match is None:
            n_match = re.search(r"\b(" + number + r")\s+(?:states?|geographies|sectors?|items?|groups?|divisions?|categories)\b", text, re.IGNORECASE)
        token = n_match.group(1).casefold() if n_match else None
        n = (int(token) if token.isdigit() else number_words[token]) if token else None
        if n is not None and (n < 1 or n > 400):
            return Clarification("The ranking size must be between 1 and 400.")
        direction = "asc" if _contains_any(text, (r"\bbottom\b", r"\blowest\b", r"\bleast\b", r"\bsmallest\b")) else "desc"
        if target == "geography":
            if (re.search(r"\bstates?\b", text, re.IGNORECASE)
                    and not re.search(r"\bterritor(?:y|ies)\b", text, re.IGNORECASE)):
                selected_states = states_in_capture(catalogue.geographies())
                if selected_states is None or any(not period.startswith('2026-') for period in final_periods):
                    return Clarification('The state-only classification is unavailable for this native universe or period.')
                final_geographies = selected_states
                conventions.append('geography.states_2026')
            else:
                final_geographies = tuple(name for name in catalogue.geographies() if name != "All India")
            if not final_geographies:
                return Clarification("No native subnational geographies are available to rank.")
        elif target == "sector":
            final_sectors = tuple(Sector(name) for name in catalogue.sectors())
        else:
            level_match = re.search(r"\b(items?|groups?|divisions?|classes?|sub[- ]classes?)\b", text, re.IGNORECASE)
            level = None
            if level_match:
                level = _native_level(level_match.group(1))
            if level:
                universe = _category_universe(nodes, final_categories, level)
                if not universe:
                    universe = tuple(node.ref for node in nodes if node.ref.level == level)
                final_categories = universe
            if len(final_categories) < 2:
                return Clarification("A category ranking needs at least two native categories or a named item/group level.")
        if n is None:
            if re.search(r"\btop\b", text, re.IGNORECASE):
                n = 5
                conventions.append("default.rank.top_five")
            elif re.search(r"\b(?:rank|ranking)\b", text, re.IGNORECASE) and not _contains_any(
                text, (r"\bhighest\b", r"\blowest\b", r"\bmost\b", r"\bleast\b")
            ):
                n = {"geography": len(final_geographies), "sector": len(final_sectors),
                     "category": len(final_categories)}[target]
                conventions.append("default.rank.all_named_universe")
            else:
                n = 1
        if n > {"geography": len(final_geographies), "sector": len(final_sectors),
                "category": len(final_categories)}[target]:
            return Clarification("The requested ranking size exceeds the selected native comparison universe.")
        return (RankParams(n=n, direction=direction), final_categories, final_geographies, final_sectors,
                final_periods, (), tuple(conventions))
    if operation == Operation.THRESHOLD:
        if _national_reference_requested(text):
            if len(final_periods) != 1 or len(final_sectors) != 1 or len(final_categories) != 1:
                return Clarification('A national reference comparison needs one period, sector and native category.')
            if _contains_any(text, (r'\b(?:below|lower\s+than)\b',)):
                operator = 'lt'
            elif _contains_any(text, (r'\b(?:exceed(?:ed|s)?|above|higher\s+than)\b',)):
                operator = 'gt'
            else:
                return Clarification('Specify whether candidates must be above or below the national reference.')
            reference = {'period':final_periods[0], 'geography':'All India',
                         'sector':final_sectors[0].value, 'category_code':final_categories[0].code}
            return (ThresholdParams(operator=operator,value_decimal='0',reference=reference),final_categories,
                    final_geographies,final_sectors,final_periods,(),())
        parsed = _decimal_after_operator(text)
        if parsed is None:
            return Clarification("Specify a numeric threshold and comparison operator, such as at least 5 percent.")
        operator, value = parsed
        return (ThresholdParams(operator=operator, value_decimal=value, reference=None), final_categories,
                final_geographies, final_sectors, final_periods, (), ())
    if operation == Operation.COMPARE:
        explicit_pairs = []
        if len(final_geographies) >= 2:
            explicit_pairs.append(("geography", final_geographies[0], final_geographies[1]))
        if len(final_sectors) >= 2:
            explicit_pairs.append(("sector", final_sectors[0].value, final_sectors[1].value))
        enumerated_categories = bool(re.search(
            r'\b(?:each|all)(?:\s+of)?\s+(?:the\s+)?(?:\d+\s+)?divisions?\b', text, re.IGNORECASE))
        if len(final_categories) >= 2 and not enumerated_categories:
            explicit_pairs.append(("category", final_categories[0].code, final_categories[1].code))
        if len(explicit_pairs) != 1:
            return Clarification("Name exactly two geographies, sectors, or categories to compare.",
                                 ("geography", "sector", "category"))
        dimension, left, right = explicit_pairs[0]
        params = CompareParams(dimension=dimension, left=left, right=right)
        if dimension == "geography":
            final_geographies = (left, right)
        elif dimension == "sector":
            final_sectors = (Sector(left), Sector(right))
        else:
            final_categories = tuple(item for item in final_categories if item.code in {left, right})
        return params, final_categories, final_geographies, final_sectors, final_periods, (), ()
    if operation == Operation.HIERARCHY_COUNT:
        level_match = re.search(r"\b(items?|groups?|divisions?|sub[- ]?class(?:es)?|class(?:es)?)\b", text, re.IGNORECASE)
        if not level_match:
            return Clarification("Specify the native descendant level to count: divisions, groups, classes, sub-classes, or items.")
        level = _native_level(level_match.group(1))
        if re.search(
            r"\b(?:list|show|enumerate|display|return|also\s+give|give\s+the)\b.{0,40}\b"
            r"(?:divisions?|groups?|sub[- ]?class(?:es)?|class(?:es)?|items?|codes?)\b",
            text, re.IGNORECASE,
        ):
            return Clarification(
                "Compound request detected: counting descendants and separately listing hierarchy codes "
                "cannot be returned completely in one hierarchy-count plan. Request the count only to proceed.",
                (f"Count {level} codes only",),
            )
        roots = tuple(item.code for item in final_categories)
        if not roots:
            return Clarification("Name a native parent CPI category whose descendants should be counted.")
        return (HierarchyCountParams(root_codes=roots, descendant_level=level), final_categories,
                final_geographies, final_sectors, (), (), ())
    if operation == Operation.WEIGHTED_BASKET:
        by_code = _node_by_code(nodes)
        selected_nodes = [by_code[item.code] for item in final_categories if item.code in by_code]
        include_nodes: list[CategoryNode] = []
        exclude_nodes: list[CategoryNode] = []
        core_proxy = bool(re.search(r'\bcore\s+(?:cpi|inflation)\b', text, re.IGNORECASE))
        excluded_match = re.search(r"\b(?:exclude|excluding|remove|without)\s+(.+?)(?:\s+(?:from|for|in|compared)\s+|$)", text, re.IGNORECASE)
        if core_proxy:
            if not (_contains_any(text, (r'\bfood\b',)) and _contains_any(text, (r'\bfuel\b',))):
                return Clarification('Confirm the exact food and fuel exclusions for the core proxy.')
            food = [n for n in nodes if n.ref.level == 'division' and _normal(n.label) == 'food and beverages']
            fuel = [n for n in nodes if n.ref.level == 'group' and _normal(n.label) == 'electricity gas and other fuels']
            transport = [n for n in nodes if n.ref.level == 'class' and _normal(n.label) == 'fuels and lubricants for personal transport equipment']
            if len(food) != 1 or len(fuel) != 1 or len(transport) != 1 or not callable(getattr(catalogue, 'descendants', None)):
                return Clarification('The core proxy requires the native food, household energy and personal transport fuel categories.')
            for root in (food[0], fuel[0], transport[0]):
                exclude_nodes.extend((root, *catalogue.descendants(root.ref.code)))
            conventions.append('measure.core_ex_food_fuel_proxy')
        elif excluded_match:
            clause = excluded_match.group(1).strip()
            resolver = getattr(catalogue, 'resolve_category', None)
            if not callable(resolver):
                return Clarification("A native category catalogue is required for basket exclusions.")
            parts = re.split(r'\s+and\s+|\s*,\s*', clause, flags=re.IGNORECASE)
            solutions = []
            def resolve_parts(start, chosen, exact_only):
                if len(solutions) > 1: return
                if start == len(parts):
                    solutions.append(tuple(chosen)); return
                for end in range(start + 1, len(parts) + 1):
                    phrase = ' and '.join(parts[start:end]).strip()
                    exact = tuple(n for n in nodes if _normal(n.label) == _normal(phrase) or n.ref.code == phrase)
                    candidates = exact if exact else (resolver(phrase) if not exact_only and end == start + 1 else ())
                    if len(candidates) == 1:
                        resolve_parts(end, [*chosen, candidates[0]], exact_only)
            exact_clause = tuple(n for n in nodes if _normal(n.label) == _normal(clause) or n.ref.code == clause)
            if len(exact_clause) == 1:
                solutions = [exact_clause]
            else:
                resolve_parts(0, [], True)
                if not solutions:
                    resolve_parts(0, [], False)
            if len(solutions) != 1:
                return Clarification("The basket exclusions do not bind unambiguously to native categories.")
            for exclusion in solutions[0]:
                exclude_nodes.extend([exclusion, *catalogue.descendants(exclusion.ref.code)] if callable(getattr(catalogue, "descendants", None)) else [exclusion])
            conventions.append("basket.fixed_published_weights")
        include_match = re.search(r"\b(?:include|including|limited to|basket of)\s+(.+?)(?:\s+(?:excluding|without|for|in)\s+|$)", text, re.IGNORECASE)
        if include_match:
            inclusion_candidates = catalogue.resolve_category(include_match.group(1)) if callable(getattr(catalogue, "resolve_category", None)) else ()
            if len(inclusion_candidates) != 1:
                return Clarification("The basket inclusion does not bind to exactly one native category.")
            include_nodes = [inclusion_candidates[0], *catalogue.descendants(inclusion_candidates[0].ref.code)] if callable(getattr(catalogue, "descendants", None)) else [inclusion_candidates[0]]
        if not include_nodes and not exclude_nodes:
            leaf_level = "item" if any(node.ref.level == "item" for node in nodes) else None
            if leaf_level is None:
                return Clarification("A native item hierarchy is required to construct a weighted basket.")
            all_items = [node for node in nodes if node.ref.level == leaf_level]
            if _contains_any(text, (r"\bnon[- ]?food\b",)):
                food = [node for node in nodes if _normal(node.label) in {"food and beverages", "food"}]
                excluded_codes = {child.ref.code for root in food for child in (root, *catalogue.descendants(root.ref.code))}
                include_nodes = [node for node in all_items if node.ref.code not in excluded_codes]
                exclude_nodes = [node for node in all_items if node.ref.code in excluded_codes]
            elif _contains_any(text, (r"\bwhole\s+(?:cpi\s+)?basket\b", r"\ball\s+(?:native\s+)?items\b", r"\bfull[- ]basket\b")):
                include_nodes = all_items
            else:
                return Clarification("Specify the included/excluded native item set or explicitly request the full basket.")
        include_codes = tuple(dict.fromkeys(node.ref.code for node in include_nodes if node.ref.level == "item"))
        exclude_codes = tuple(dict.fromkeys(node.ref.code for node in exclude_nodes if node.ref.level == "item"))
        if not include_codes and not exclude_codes:
            return Clarification("The selected basket categories contain no native item codes.")
        if not include_codes and len(exclude_codes) == sum(node.ref.level == "item" for node in nodes):
            return Clarification("The exclusions leave no native CPI items in the basket.")
        output = "yoy" if re.search(r"\b(?:yoy|year[- ](?:on|over)[- ]year|inflation)\b", text, re.IGNORECASE) else "index"
        if output == "yoy":
            measure = Measure.INDEX
            if (len(final_periods) == 2 and _month_delta(max(final_periods), -12) == min(final_periods)
                    and re.search(r'\b(?:compared\s+(?:to|with)|prior|previous)\b', text, re.IGNORECASE)):
                final_periods = (max(final_periods),)
            prior_periods = {_month_delta(period, -12) for period in final_periods}
            if prior_periods.intersection(final_periods):
                return Clarification("Specify which months are current periods for the weighted YoY calculation.")
            paired = set(final_periods) | prior_periods
            if len(paired) > 36 or not paired <= set(catalogue.periods()):
                return Clarification("The requested weighted YoY range and matched prior-year months exceed available scope.")
        if len(final_geographies) != 1 or len(final_sectors) != 1:
            return Clarification("A weighted basket needs exactly one geography and one population sector.")
        conventions.append("basket.fixed_published_weights")
        final_categories = tuple({node.ref.code: node.ref for node in (*include_nodes, *exclude_nodes)}.values())
        params = WeightedBasketParams(
            include_codes=include_codes, exclude_codes=exclude_codes,
            weight_basis="published_workbook_all_india_share_2024", output=output,
        )
        return params, final_categories, final_geographies, final_sectors, final_periods, (), tuple(conventions)
    if operation == Operation.QUARTERLY_YOY:
        if not quarters:
            return Clarification("Specify at least one calendar quarter.")
        selected_method = method or "ratio_of_quarter_mean_indices"
        measure = Measure.PUBLISHED_YOY if selected_method == "mean_monthly_yoy" else Measure.INDEX
        return (QuarterlyYoyParams(quarters=quarters, method=selected_method), final_categories,
                final_geographies, final_sectors, final_periods, (), ())
    if operation == Operation.IMPUTATION_AUDIT:
        include_prior = bool(re.search(r"\b(?:prior|previous|both)\b", text, re.IGNORECASE))
        if include_prior:
            prior_periods = {_month_delta(period, -12) for period in final_periods}
            missing = prior_periods - set(catalogue.periods())
            if missing:
                return Clarification("A prior-year month required for the imputation audit is unavailable.", tuple(sorted(missing)))
            if prior_periods.intersection(final_periods):
                return Clarification("Choose current months that do not overlap their requested prior-year months.")
        return (ImputationAuditParams(include_prior=include_prior), final_categories, final_geographies,
                final_sectors, final_periods, (), ())
    if operation == Operation.HYBRID:
        if not final_categories:
            return Clarification("A hybrid CPI and evidence request needs a native CPI category.")
        if not final_periods:
            return Clarification("A hybrid request needs a catalogue-anchored monthly period.")
        if _quarter_audit_requested(text):
            if not quarters:
                return Clarification('Specify the quarters for the inflation and imputation audit.')
            current = tuple(sorted({f'{int(q[:4]):04d}-{month:02d}' for q in quarters
                                    for month in range((int(q[-1])-1)*3+1, (int(q[-1])-1)*3+4)}))
            selected_method = method or 'ratio_of_quarter_mean_indices'
            capture = _latest_capture(catalogue) or 'unavailable'
            quarter_scope = Scope('cpi',2024,series,final_geographies,final_sectors,
                                  final_categories,final_periods,capture)
            audit_scope = Scope('cpi',2024,series,final_geographies,final_sectors,
                                final_categories,current,capture)
            quarter_params = QuarterlyYoyParams(quarters,selected_method)
            audit_params = ImputationAuditParams(selected_method == 'ratio_of_quarter_mean_indices')
            quarter_step = PlanV1('1','Quarterly CPI inflation',quarter_scope,Operation.QUARTERLY_YOY,
                Measure.INDEX if selected_method == 'ratio_of_quarter_mean_indices' else Measure.PUBLISHED_YOY,
                quarter_params,selected_conventions('quarter.ratio_of_mean_indices' if selected_method == 'ratio_of_quarter_mean_indices' else 'quarter.mean_monthly_yoy'),
                derive_obligations(Operation.QUARTERLY_YOY,quarter_scope,quarter_params),())
            audit_step = PlanV1('1','Audit imputation flags for quarterly operands',audit_scope,
                Operation.IMPUTATION_AUDIT,Measure.INDEX,audit_params,(),
                derive_obligations(Operation.IMPUTATION_AUDIT,audit_scope,audit_params),())
            return (HybridParams((quarter_step,audit_step),()),final_categories,final_geographies,
                    final_sectors,final_periods,(),())
        vegetable_roots = _fresh_vegetable_nodes(nodes)
        vegetable_refs = tuple(n.ref for n in vegetable_roots)
        vegetable_aggregate = bool(vegetable_refs and set(vegetable_refs) <= set(final_categories)
                                   and not _contains_any(text, (r'\bpulses?\b',)))
        step = PlanV1(
            schema_version="1", intent="Retrieve the native CPI evidence component of the hybrid request.",
            scope=Scope("cpi", 2024, series, final_geographies, final_sectors,
                        final_categories, final_periods, _latest_capture(catalogue) or "unavailable"),
            operation=Operation.RETRIEVE, measure=Measure.PUBLISHED_YOY if measure == Measure.PUBLISHED_YOY else Measure.INDEX,
            parameters=RetrieveParams(), conventions=selected_conventions("default.geography.all_india", "default.sector.combined"),
            obligations=derive_obligations(
                Operation.RETRIEVE,
                Scope("cpi", 2024, series, final_geographies, final_sectors,
                      final_categories, final_periods, _latest_capture(catalogue) or "unavailable"),
                RetrieveParams(),
            ),
            external_requests=(),
        )
        steps = [step]
        if vegetable_aggregate:
            if measure != Measure.PUBLISHED_YOY:
                return Clarification('Specify year-on-year inflation for the fresh-vegetable basket.')
            prior = {_month_delta(p, -12) for p in final_periods}
            if prior.intersection(final_periods) or not prior <= set(catalogue.periods()):
                return Clarification('Matched prior-year months are unavailable or overlap the current basket scope.')
            steps = []
            for geography in final_geographies:
                for sector in final_sectors:
                    child_scope = Scope('cpi', 2024, series, (geography,), (sector,), vegetable_refs,
                                        final_periods, _latest_capture(catalogue) or 'unavailable')
                    basket = WeightedBasketParams(tuple(n.ref.code for n in vegetable_roots), (),
                                                  'published_workbook_scoped_subclass_share_2024', 'yoy')
                    steps.append(PlanV1('1', 'Fresh or chilled vegetable basket', child_scope,
                        Operation.WEIGHTED_BASKET, Measure.INDEX, basket,
                        selected_conventions('basket.fixed_published_weights', 'category.fresh_vegetable_basket'),
                        derive_obligations(Operation.WEIGHTED_BASKET, child_scope, basket), ()))
            other = tuple(c for c in final_categories if c not in vegetable_refs)
            if other:
                other_scope = Scope('cpi', 2024, series, final_geographies, final_sectors, other,
                                    final_periods, _latest_capture(catalogue) or 'unavailable')
                steps.append(PlanV1('1', 'Other requested native CPI categories', other_scope,
                    Operation.RETRIEVE, measure, RetrieveParams(), (),
                    derive_obligations(Operation.RETRIEVE, other_scope, RetrieveParams()), ()))
            if len(steps) > 6:
                return Clarification('Narrow the geography and sector scope to six analytical steps.')
        needs = []
        for pattern, need in ((r'\bfuel\b','fuel'), (r'\b(?:weather|rainfall|monsoon)\b','weather'),
                              (r'\bmandi\b','mandi'), (r'\bpolic(?:y|ies)\b','policy'),
                              (r'\bsocioeconomic\s+impact\b','socioeconomic impact')):
            if re.search(pattern,text,re.IGNORECASE): needs.append(need)
        if 'fuel' in needs and 'socioeconomic impact' in needs:
            needs.insert(needs.index('fuel') + 1, 'electricity tariff')
        outside_requested = (_operation_cue(text) == (Operation.HYBRID,) and not _quarter_audit_requested(text))
        if not needs and outside_requested:
            needs = ['economic context']
        if len(needs) * len(final_geographies) > Budget().max_searches:
            return Clarification('Narrow the requested locations or external evidence topics to fit the research budget.')
        topics = [term for pattern,term in ((r'\bveg(?:etables?|gies)?\b','vegetables'),
                    (r'\bspices?\b','spices'), (r'\bpulses?\b','pulses'),
                    (r'\bfuel\b','fuel'), (r'\bpetrol\b','petrol'), (r'\bdiesel\b','diesel'))
                  if re.search(pattern,text,re.IGNORECASE)]
        if not topics:
            lookup = {n.ref.code:n.label for n in nodes}
            topics = [lookup[c.code] for c in final_categories if c.code in lookup][:3]
        def focused_query(geography, need):
            subject = 'rainfall weather' if need == 'weather' else ' '.join(topics)
            search = ' '.join((geography, subject, need, min(final_periods), max(final_periods)))[:600]
            # Preserve the entire user question for claim and causal checks;
            # only the first line is sent to the external discovery provider.
            return search + '\nResearch question: ' + proposal.scope_text
        requests = tuple(ExternalRequest(
            query=focused_query(geography, need), geography=geography,
            period_start=min(final_periods), period_end=max(final_periods), evidence_need=need,
            permitted_source_types=('official','research','reporting'))
            for geography in final_geographies for need in needs)
        params = HybridParams(analytical_steps=tuple(steps), evidence_needs=tuple(needs))
        return (params, final_categories, final_geographies, final_sectors, final_periods, requests, ())
    return Unsupported(f"Operation {operation.value!r} is outside the Stream A planner boundary.")


def _check_default_scope_budget(scope: Scope):
    tracker = BudgetTracker(Budget())
    try:
        tracker.check_scope(scope)
    except BudgetExceeded as error:
        return Clarification(str(error))
    return None
