"""Bounded model decisions compiled into reviewable, run-scoped graph claims."""
from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import asdict
from datetime import datetime, timezone
from itertools import combinations
import json
import math
import os
import re
import stat
from pathlib import Path
import uuid

from src.axiom.semantic_graph import NativeSemanticGraph
from src.axiom.semantic_governance import REQUIRED_OBLIGATIONS, validate_claim
from src.axiom.semantic_store import (
    STORE, append_event, evidence_rows, finish_run, latest_projection, lookup_term,
    projection_terms, save_run, reader,
)
from src.axiom.semantic_tools import SemanticTools


CASE_QUESTIONS = {
    "open": (
        "I want to investigate how Kerala household food prices and local market quotes "
        "relate. Which records are worth examining, and what apparent connection could "
        "lead an analyst to compare the wrong things?"
    ),
    "boundary": (
        "Can a monthly Kerala paddy market quote be compared directly with the available "
        "paddy crop statistics? Choose the records that make the decision worth examining."
    ),
}

CASE_DATASETS = {
    "open": {"cpi", "wpi", "kerala_market", "kerala_des", "kerala_agriculture"},
    "boundary": {"kerala_market", "kerala_agriculture"},
}

STOP_WORDS = frozenset({
    "all", "and", "area", "beverages", "cereals", "consumer", "daily", "district",
    "excluding", "family", "food", "fresh", "general", "goods", "india", "index",
    "item", "items", "kerala", "local", "market", "monthly", "other", "per",
    "price", "prices", "product", "products", "quintal", "rural", "state", "total",
    "unit", "urban", "with", "without", "yield", "kg", "nos", "rs", "tonne",
})

MAX_MENU_CANDIDATES = 12
MAX_CANDIDATE_WORD_FREQUENCY = 50
MAX_TOOL_CALLS = 12
MAX_PRIMARY_CALLS_PER_CASE = 3
ALLOWED_EVIDENCE_AUTHORITIES = frozenset({
    "official_catalogue_metadata", "economic_catalogue_series",
})


def _unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON key {key!r}.")
        result[key] = value
    return result


def _decoded_attributes(term):
    result = {}
    for name, value in term.get("attributes", ()):
        if isinstance(value, str):
            try:
                value = json.loads(value)
            except json.JSONDecodeError:
                pass
        result[name] = value
    return result


def _tokens(label):
    return {
        token for token in re.findall(r"[a-z0-9]+", label.casefold())
        if len(token) >= 4 and token not in STOP_WORDS
    }


def _eligible_term(term, case_id):
    dataset = term["dataset"]
    if dataset not in CASE_DATASETS[case_id]:
        return False
    if case_id == "boundary":
        attributes = _decoded_attributes(term)
        if "paddy" not in _tokens(term["label"]):
            return False
        if re.search(r"\b(excluding|except|without)\s+(?:the\s+)?paddy\b",
                     term["label"], flags=re.IGNORECASE):
            return False
        if dataset == "kerala_market":
            return ("price" in attributes.get("measurements", ())
                    and "market_centre" in attributes.get("geography_levels", ()))
        measurements = set(attributes.get("measurements", ()))
        return (dataset == "kerala_agriculture"
                and bool(measurements & {"area", "production", "yield"})
                and "price" not in measurements)
    attributes = _decoded_attributes(term)
    if dataset == "cpi":
        return (term["code"].startswith("01.")
                and attributes.get("taxonomy_level") == "item")
    if dataset == "wpi":
        return term["code"].startswith("1101") and attributes.get("taxonomy_level") == "3"
    if dataset in {"kerala_market", "kerala_des"}:
        return "price" in attributes.get("measurements", ())
    if dataset == "kerala_agriculture":
        return "price" in attributes.get("measurements", ())
    return False


def _pair_candidates(terms, case_id):
    eligible = [term for term in terms if _eligible_term(term, case_id)]
    by_token = defaultdict(list)
    for term in eligible:
        for token in _tokens(term["label"]):
            by_token[token].append(term)

    document_frequency = Counter({
        token: len({term["id"] for term in rows}) for token, rows in by_token.items()
    })
    candidates = {}
    for token, rows in by_token.items():
        if len(rows) > MAX_CANDIDATE_WORD_FREQUENCY:
            continue
        for left, right in combinations(rows, 2):
            if left["dataset"] == right["dataset"]:
                continue
            if case_id == "boundary" and {left["dataset"], right["dataset"]} != {
                    "kerala_market", "kerala_agriculture"}:
                continue
            identity = tuple(sorted((left["id"], right["id"])))
            score = sum(
                math.log1p(len(eligible) / document_frequency[item])
                for item in (_tokens(left["label"]) & _tokens(right["label"]))
            )
            existing = candidates.get(identity)
            if existing is None or score > existing[0]:
                candidates[identity] = (score, left, right)

    family_groups = defaultdict(list)
    for score, left, right in candidates.values():
        if (left["dataset"], left["label"].casefold()) > (
                right["dataset"], right["label"].casefold()):
            left, right = right, left
        family = tuple(sorted((left["dataset"], right["dataset"])))
        family_groups[family].append((score, left, right))

    for values in family_groups.values():
        values.sort(key=lambda item: (
            -item[0], item[1]["label"].casefold(), item[2]["label"].casefold(),
            item[1]["id"], item[2]["id"],
        ))

    selected = []
    endpoint_counts = Counter()
    family_order = sorted(family_groups)
    family_limit = 2 if case_id == "open" else 8
    family_counts = Counter()
    while family_order and len(selected) < MAX_MENU_CANDIDATES:
        next_families = []
        for family in family_order:
            eligible_items = next((item for item in family_groups[family]
                                   if endpoint_counts[item[1]["id"]] < 2
                                   and endpoint_counts[item[2]["id"]] < 2), None)
            if eligible_items is not None and family_counts[family] < family_limit:
                selected.append((family, eligible_items))
                family_counts[family] += 1
                endpoint_counts[eligible_items[1]["id"]] += 1
                endpoint_counts[eligible_items[2]["id"]] += 1
                family_rows = family_groups[family]
                family_rows.remove(eligible_items)
            if family_groups[family] and family_counts[family] < family_limit:
                next_families.append(family)
        family_order = next_families

    return tuple({
        "candidate_id": f"C{index}",
        "lexical_score": round(score, 6),
        "common_terms": tuple(sorted(_tokens(left["label"]) & _tokens(right["label"]))),
        "left_id": left["id"],
        "right_id": right["id"],
        "source_pair": family,
    } for index, (family, (score, left, right)) in enumerate(selected))


def _attributes_for_model(attributes):
    return {
        key: value for key, value in attributes.items()
        if key in {
            "taxonomy_level", "geography_levels", "measurements", "units", "native_labels",
            "frequency", "temporal_grain", "known_uncertainty",
        }
    }


def _publisher_label(dataset):
    return {
        "cpi": "MoSPI Consumer Price Index",
        "wpi": "MoSPI Wholesale Price Index",
        "kerala_market": "Kerala DES market prices",
        "kerala_des": "Kerala DES state prices",
        "kerala_agriculture": "Kerala agriculture statistics",
    }.get(dataset, "Official economic source")


def _binding_facets(binding):
    """Expose one compact descriptor sample without any native identity fields."""
    selector = binding.selector
    area = selector.get("area") or {}
    facets = {
        "measure": selector.get("measure"),
        "unit": selector.get("unit"),
        "geography": {
            "level": area.get("level"),
            "path": list(area.get("path") or ()),
        } if area else None,
        "time_grain": selector.get("frequency"),
        "population": selector.get("population"),
        "native_edition": selector.get("native_edition"),
        "base_year": selector.get("base_year"),
    }
    return {key: value for key, value in facets.items()
            if value not in (None, "", [], {})}


def _term_card(term, tools, path, bindings):
    source_evidence = []
    parent_chain = []
    current = term
    for depth in range(3):
        evidence_id = current["evidence_id"]
        evidence_rows_for_term = evidence_rows((evidence_id,), path)
        if len(evidence_rows_for_term) != 1:
            raise ValueError("A native term has unresolved source evidence.")
        evidence_card = tools.model_view(evidence_rows_for_term[0])
        source_evidence.append(evidence_card)
        if current["id"] != term["id"]:
            parent_chain.append({
                "label": current["label"],
                "attributes": _attributes_for_model(_decoded_attributes(current)),
                "evidence_handle": evidence_card["evidence_handle"],
            })
        if not current.get("parent_id"):
            break
        current = lookup_term(term["projection_id"], current["parent_id"], path)
        if not current:
            break
    term_handle = tools._handle("term", term["id"])
    return {
        "term_handle": term_handle,
        "publisher": _publisher_label(term["dataset"]),
        "literal_label": term["label"],
        "native_attributes": _attributes_for_model(_decoded_attributes(term)),
        # This is one exact bound series descriptor, not an exhaustive catalogue summary.
        # Its source identity remains local and is exposed only after evidence acquisition.
        "sampled_native_binding_facets": _binding_facets(bindings[0]),
        "known_uncertainty": _decoded_attributes(term).get(
            "known_uncertainty", "not_recorded_in_source_metadata",
        ),
        "parent_chain": tuple(parent_chain),
        "source_evidence": tuple(source_evidence),
    }


def _read_projection_captures(path, projection_id):
    with reader(path) as db:
        row = db.execute("SELECT datasets FROM projection WHERE id=?", (projection_id,)).fetchone()
    if not row:
        raise ValueError("The requested source projection is unavailable.")
    return {item[0]: item[1] for item in json.loads(row["datasets"])}


def build_candidate_frame(case_id, *, projection_id=None, path=STORE):
    if case_id not in CASE_QUESTIONS:
        raise ValueError("Choose the open or boundary case.")
    projection = latest_projection(path)
    if not projection:
        raise ValueError("Project the captured publisher metadata before preparing a case.")
    projection_id = projection_id or projection["id"]
    terms = projection_terms(projection_id, path)
    pairs = _pair_candidates(terms, case_id)
    if not pairs:
        raise ValueError("No fresh, eligible cross-source candidate pair is available.")
    graph = NativeSemanticGraph(projection_id, path=path)
    card_tools = SemanticTools(
        graph, "run:prepare-only", path=path, max_tool_calls=1, compact_workspace=True,
    )
    term_map = {item["id"]: item for item in terms}
    candidates = []
    card_cache = {}

    def card(term, bindings):
        if term["id"] not in card_cache:
            card_cache[term["id"]] = _term_card(term, card_tools, path, bindings)
        return card_cache[term["id"]]

    for pair in pairs:
        left, right = term_map[pair["left_id"]], term_map[pair["right_id"]]
        left_bindings, _ = graph.bindings(left["id"], limit=1)
        right_bindings, _ = graph.bindings(right["id"], limit=1)
        if not left_bindings or not right_bindings:
            continue
        candidates.append({
            **pair,
            "left": card(left, left_bindings),
            "right": card(right, right_bindings),
            "binding_available": True,
        })
    if not candidates:
        raise ValueError("No candidate pair has a qualified native series binding at both endpoints.")
    comparator = min(candidates, key=lambda item: (
        -item["lexical_score"], item["candidate_id"],
    ))["candidate_id"]
    return {
        "case_id": case_id,
        "question": CASE_QUESTIONS[case_id],
        "projection_id": projection_id,
        "candidate_frame_size": len(pairs),
        "candidate_menu": tuple(candidates),
        "lexical_comparator_candidate": comparator,
        "candidate_policy": "tf-idf label overlap with negation screening, exact endpoint coverage, and source-family diversity",
        "capture_map": _read_projection_captures(path, projection_id),
        # Private run-local identity maps are intentionally excluded from the public freeze
        # and every provider prompt. They let the local compiler resolve handles exactly.
        "_term_handles": dict(card_tools._reverse["term"]),
        "_evidence_handles": dict(card_tools._reverse["evidence"]),
    }


def selection_schema(candidate_ids):
    return {
        "type": "object",
        "properties": {
            "candidate_id": {"type": "string", "enum": [*candidate_ids, "abstain"]},
        },
        "required": ["candidate_id"],
        "additionalProperties": False,
    }


def evidence_request_schema(term_handles):
    # One stage-specific choice avoids contradictory action/facet/handle fields.
    # The local compiler maps each exact enum value to one fixed retrieval operation.
    requests = ["inspect_native_series", "inspect_publisher_hierarchy", "ready", "abstain"]
    requests.extend(
        f"counterexample_{side}_{facet}"
        for side in ("left", "right")
        for facet in ("meaning", "grade", "geography", "measure", "unit", "dataset", "parent")
    )
    return {
        "type": "object",
        "properties": {
            "request": {"type": "string", "enum": requests},
        },
        "required": ["request"],
        "additionalProperties": False,
    }


def verdict_schema(evidence_handles):
    evidence = {"type": "array", "items": {
        "type": "string", "enum": list(evidence_handles),
    }, "minItems": 0, "maxItems": 4}
    return {
        "type": "object",
        "properties": {
            "decision": {"type": "string", "enum": [
                "distinct_from", "related_to", "abstain",
            ]},
            "selection_rationale": {"type": "string", "minLength": 1},
            "interpretation": {"type": "string", "minLength": 1},
            "basis_evidence_handles": {**evidence},
            "contrast_evidence_handles": {**evidence},
            "uncertainty": {"type": "string", "minLength": 1},
            "alternative_explanation": {"type": "string", "minLength": 1},
            "downstream_action": {"type": "string", "enum": [
                "exclude_as_direct_comparison", "compare_only_after_scope_check",
                "use_as_qualified_context", "request_more_evidence", "none",
            ]},
        },
        "required": [
            "decision", "selection_rationale", "interpretation", "basis_evidence_handles",
            "contrast_evidence_handles", "uncertainty", "alternative_explanation",
            "downstream_action",
        ],
        "additionalProperties": False,
    }


def validate_json_decision(response, schema):
    if not isinstance(response, str):
        raise ValueError("validation_path=$; constraint=response_must_be_text")
    if len(response.encode("utf-8")) > 32_000:
        raise ValueError("validation_path=$; constraint=response_bytes<=32000")
    try:
        value = json.loads(response, object_pairs_hook=_unique_pairs)
    except (json.JSONDecodeError, ValueError) as error:
        raise ValueError(
            f"validation_path=$; constraint=valid_json_object; detail={type(error).__name__}"
        ) from None
    path, constraint = _schema_violation(value, schema)
    if path is not None:
        raise ValueError(f"validation_path={path}; constraint={constraint}")
    return value


def _schema_violation(value, schema, path="$"):
    """Return the first precise, value-free path and contract violation."""
    if "oneOf" in schema:
        matches = sum(_schema_violation(value, branch, path)[0] is None
                      for branch in schema["oneOf"])
        return (None, None) if matches == 1 else (path, "exactly_one_schema_branch")
    if "anyOf" in schema:
        return (None, None) if any(_schema_violation(value, branch, path)[0] is None
                                   for branch in schema["anyOf"]) else (path, "allowed_union_branch")
    if "enum" in schema and value not in schema["enum"]:
        return path, "value_in_displayed_enum"
    expected = schema.get("type")
    accepted = expected if isinstance(expected, list) else [expected]
    if expected is not None:
        checks = {"object": lambda item: isinstance(item, dict),
                  "array": lambda item: isinstance(item, list),
                  "string": lambda item: isinstance(item, str),
                  "integer": lambda item: type(item) is int,
                  "number": lambda item: type(item) in (int, float),
                  "boolean": lambda item: type(item) is bool,
                  "null": lambda item: item is None}
        if not any(kind in checks and checks[kind](value) for kind in accepted):
            return path, f"type_is_{'|'.join(accepted)}"
    if isinstance(value, dict):
        properties, required = schema.get("properties", {}), set(schema.get("required", ()))
        missing = sorted(required - set(value))
        if missing:
            return f"{path}.{missing[0]}", "required_field_present"
        extras = sorted(set(value) - set(properties))
        if extras and schema.get("additionalProperties") is False:
            return f"{path}.{extras[0]}", "no_undeclared_fields"
        for name, item in value.items():
            if name in properties:
                failure = _schema_violation(item, properties[name], f"{path}.{name}")
                if failure[0] is not None:
                    return failure
    if isinstance(value, list):
        if len(value) < schema.get("minItems", 0):
            return path, f"item_count>={schema['minItems']}"
        if len(value) > schema.get("maxItems", float("inf")):
            return path, f"item_count<={schema['maxItems']}"
        if schema.get("uniqueItems") and len({json.dumps(x, sort_keys=True) for x in value}) != len(value):
            return path, "unique_items"
        if "items" in schema:
            for index, item in enumerate(value):
                failure = _schema_violation(item, schema["items"], f"{path}[{index}]")
                if failure[0] is not None:
                    return failure
    if isinstance(value, str):
        if len(value) < schema.get("minLength", 0):
            return path, f"character_count>={schema['minLength']}"
        if len(value) > schema.get("maxLength", float("inf")):
            return path, f"character_count<={schema['maxLength']}"
    return None, None


def compact_native_series_result(tools, result):
    """Expose only analyst-useful descriptor fields while retaining exact local evidence handles."""
    cards = []
    for descriptor in result.get("series", ()):
        evidence_handle = tools._handle("evidence", descriptor["evidence_id"])
        cards.append({
            key: descriptor[key] for key in (
                "label", "geography", "frequency", "measure", "unit",
                "population", "base_year", "native_edition",
            ) if descriptor.get(key) is not None
        } | {"evidence_handle": evidence_handle})
    return {"native_series": cards}


def _compact_term_view(term):
    if not isinstance(term, dict):
        return None
    return {key: term[key] for key in (
        "term_handle", "publisher", "label", "attributes", "parent_handle", "evidence_handle",
    ) if key in term}


def compact_inspection_result(tools, result):
    view = tools.model_view(result)
    evidence = view.get("evidence", ())
    return {
        "term": _compact_term_view(view.get("term")),
        "parent": _compact_term_view(view.get("parent")),
        "source_evidence": [{
            key: item[key] for key in ("evidence_handle", "publisher", "authority", "content")
            if key in item
        } for item in evidence if isinstance(item, dict)],
    }


def compact_counterexample_result(tools, result):
    view = tools.model_view(result)
    scope = view.get("scope", {})
    return {
        "searched_facet": view.get("searched_facet"),
        "scope": {key: scope[key] for key in ("publisher", "parent_handle") if key in scope},
        "counterexamples": [{
            "term": _compact_term_view(item.get("term")),
            "differences": item.get("differences", ()),
        } for item in view.get("counterexamples", ()) if isinstance(item, dict)],
        "search_exhausted": view.get("search_exhausted"),
    }


def _two_endpoints_claim_in_evidence(evidence_ids, endpoint_evidence, endpoint_ids):
    cited = set(evidence_ids)
    return all(cited & set(endpoint_evidence.get(endpoint_id, ()))
               for endpoint_id in endpoint_ids)


def compile_claim(tools, decision, endpoint_ids, evidence_owners, *, path):
    relation = decision["decision"]
    if relation == "abstain":
        if decision["downstream_action"] not in {"none", "request_more_evidence"}:
            raise ValueError("validation_path=$.downstream_action; constraint=abstention_action_is_none_or_more_evidence")
        return {"disposition": "abstained", "reason": decision["uncertainty"]}
    if relation not in {"distinct_from", "related_to"}:
        raise ValueError("validation_path=$.decision; constraint=supported_compiler_relation")
    if relation == "distinct_from" and decision["downstream_action"] == "request_more_evidence":
        raise ValueError("validation_path=$.downstream_action; constraint=abstain_if_more_evidence_is_required")
    if relation == "related_to" and decision["downstream_action"] == "exclude_as_direct_comparison":
        raise ValueError("validation_path=$.downstream_action; constraint=related_relation_requires_qualified_use")
    for field in ("basis_evidence_handles", "contrast_evidence_handles"):
        if len(decision[field]) != len(set(decision[field])):
            raise ValueError(f"validation_path=$.{field}; constraint=unique_evidence_handles")
    basis_ids = tuple(dict.fromkeys(
        tools._resolve_evidence_handle(item) for item in decision["basis_evidence_handles"]
    ))
    contrast_ids = tuple(dict.fromkeys(
        tools._resolve_evidence_handle(item) for item in decision["contrast_evidence_handles"]
    ))
    if not contrast_ids or not _two_endpoints_claim_in_evidence(
            contrast_ids, evidence_owners, endpoint_ids):
        raise ValueError(
            "validation_path=$.contrast_evidence_handles; "
            "constraint=applicable_evidence_from_both_selected_endpoints"
        )
    if relation == "related_to" and (
            not basis_ids or not _two_endpoints_claim_in_evidence(
                basis_ids, evidence_owners, endpoint_ids)):
        raise ValueError(
            "validation_path=$.basis_evidence_handles; "
            "constraint=affirmative_basis_from_both_selected_endpoints"
        )
    all_evidence_ids = tuple(dict.fromkeys((*basis_ids, *contrast_ids)))
    evidence = evidence_rows(all_evidence_ids, path)
    if len(evidence) != len(all_evidence_ids):
        known = {item["id"] for item in evidence}
        missing_basis = set(basis_ids) - known
        field = "basis_evidence_handles" if missing_basis else "contrast_evidence_handles"
        raise ValueError(
            f"validation_path=$.{field}; constraint=citation_resolves_in_local_store"
        )
    expected_captures = _read_projection_captures(path, tools.projection_id)
    invalid_evidence = next((item for item in evidence if (
        item["authority"] not in ALLOWED_EVIDENCE_AUTHORITIES
        or expected_captures.get(item["dataset"]) != item["capture_id"]
    )), None)
    if invalid_evidence:
        field = ("basis_evidence_handles" if invalid_evidence["id"] in basis_ids
                 else "contrast_evidence_handles")
        raise ValueError(
            f"validation_path=$.{field}; constraint=approved_authority_and_pinned_capture"
        )

    if relation == "distinct_from":
        obligation_evidence = {
            "distinguishing_feature": contrast_ids,
        }
    else:
        obligation_evidence = {
            "relationship_basis": basis_ids,
            "non_equivalence_check": contrast_ids,
        }
    obligations = [
        {
            "name": name,
            "status": "satisfied",
            "evidence_ids": obligation_evidence[name],
            "note": (
                "The Explorer selected the cited source facts. The compiler verified run, endpoint, "
                "authority and capture applicability. A human reviewer must assess semantic sufficiency."
            ),
        }
        for name in REQUIRED_OBLIGATIONS[relation]
    ]
    rationale = (
        "Why selected: " + decision["selection_rationale"].strip()
        + "\n" + decision["interpretation"].strip()
        + "\nUncertainty: " + (decision["uncertainty"].strip() or "Not supplied.")
        + "\nAlternative: " + decision["alternative_explanation"].strip()
        + "\nDownstream action: " + decision["downstream_action"]
    )
    if len(rationale) > 1200:
        raise ValueError(
            "validation_path=$; constraint=compiled_rationale_character_count<=1200"
        )
    claim = tools.propose(
        subject_id=endpoint_ids[0], relation=relation, object_id=endpoint_ids[1],
        rationale=rationale, obligations=obligations, alternatives=[
            decision["alternative_explanation"],
        ], evidence_ids=all_evidence_ids,
    )
    integrity_valid, explanation = validate_claim(
        claim["claim_id"], tools.projection_id, path=path,
        catalogue=tools.graph.catalogue,
    )
    if not integrity_valid:
        raise ValueError(
            "validation_path=$.evidence_handles; constraint=semantic_store_integrity; "
            + explanation
        )
    return {
        "disposition": "reviewable_candidate",
        "claim": claim,
        "evidence_integrity": explanation,
        "semantic_sufficiency": "awaiting independent human evaluation",
    }


class SemanticCompilerRun:
    """Three-call, one-retrieval Explorer workflow over a frozen public candidate menu."""

    def __init__(self, provider, case, *, path=STORE, max_calls=3, max_tools=MAX_TOOL_CALLS):
        if max_calls != MAX_PRIMARY_CALLS_PER_CASE:
            raise ValueError("Each primary Explorer case is capped at three submitted attempts.")
        if not 1 <= max_tools <= MAX_TOOL_CALLS:
            raise ValueError("Tool calls are capped at twelve per case.")
        self.provider = provider
        self.case = case
        self.path = Path(path)
        self.max_calls = max_calls
        self.graph = NativeSemanticGraph(case["projection_id"], path=self.path)
        self.run_id = "run:" + uuid.uuid4().hex
        self.tools = SemanticTools(
            self.graph, self.run_id, path=self.path, max_tool_calls=max_tools,
            compact_workspace=True,
        )
        for handle, identity in case.get("_term_handles", {}).items():
            self.tools.register_external_handle("term", handle, identity)
        for handle, identity in case.get("_evidence_handles", {}).items():
            self.tools.register_external_handle("evidence", handle, identity, exposed=True)
        self.call_count = 0
        self.history = []
        self.failure_stage = None
        self.endpoint_evidence = defaultdict(set)
        for candidate in case["candidate_menu"]:
            for side in ("left", "right"):
                card = candidate[side]
                term_handle = card["term_handle"]
                self.endpoint_evidence[self.tools.resolve_term_handle(term_handle)].update(
                    self.tools._reverse["evidence"][item["evidence_handle"]]
                    for item in card["source_evidence"]
                )

    def _model_call(self, role, prompt, schema):
        if self.call_count >= self.max_calls:
            raise ValueError("The frozen Explorer attempt budget is exhausted.")
        from scripts.phase10.attempt_ledger import reserve_attempt, finish_attempt
        attempt_id = reserve_attempt(
            role=f"{self.case['case_id']}_explorer", stage=role,
            run_id=self.run_id, path=self.path.parent,
        )
        self.call_count += 1
        prompt_digest = _sha(prompt)
        call = None
        stage_provider = None
        request_digest = None
        try:
            stage_provider = self.provider.for_stage(role)
            from src.axiom.groq_provider import _canonical_json, build_request_body
            request_body, _, _ = build_request_body(
                prompt, schema, stage=role,
                response_mode=getattr(stage_provider, "response_mode", "strict_schema"),
            )
            request_digest = _sha(_canonical_json(request_body))
            call = stage_provider.propose(prompt, schema)
            if call.model_identity != stage_provider.model:
                raise ValueError("validation_path=$.model_identity; constraint=expected_pinned_model")
            decision = validate_json_decision(call.response, schema)
            receipt = asdict(call)
            history = {
                "role": role,
                "prompt_sha256": prompt_digest,
                "receipt": receipt,
                "decision": decision,
            }
            append_event(self.run_id, "model_call", history, self.path)
            finish_attempt(attempt_id, status="completed",
                           provider_metadata=call.provider_metadata,
                           input_tokens=call.input_tokens, output_tokens=call.output_tokens,
                           elapsed_s=call.elapsed_s, raw_response_sha256=_sha(call.response),
                           validation="passed", request_sha256=request_digest,
                           http_status=(call.provider_metadata or {}).get("http_status"),
                           http_outcome=(call.provider_metadata or {}).get("http_outcome"),
                           model_identity=call.model_identity, finish_reason=call.finish_reason,
                           reasoning_tokens=call.thinking_tokens,
                           safe_response_shape=_response_shape(call.response),
                           private_response_path=_save_private_response(
                               self.path.parent, attempt_id, call.response,
                           ), path=self.path.parent)
            self.history.append(history)
            return decision
        except Exception as error:
            error_text = str(error)
            safe_error = f"{type(error).__name__}: {error_text[:240]}"
            diagnostics = getattr(error, "diagnostics", {}) or {}
            validation_path, violated_constraint = _validation_diagnostic(error_text)
            event = {
                "role": role, "prompt_sha256": prompt_digest, "error": safe_error,
            }
            terminal = {
                "error_type": type(error).__name__, "validation": "failed",
                "request_sha256": request_digest,
                "http_status": getattr(error, "status_code", diagnostics.get("http_status")),
                "http_outcome": diagnostics.get("http_outcome", "not_submitted_or_unavailable"),
                "model_identity": diagnostics.get("model_identity")
                or getattr(stage_provider, "model", None),
                "elapsed_s": diagnostics.get("elapsed_s"),
                "input_tokens": diagnostics.get("input_tokens"),
                "output_tokens": diagnostics.get("output_tokens"),
                "reasoning_tokens": diagnostics.get("reasoning_tokens"),
                "finish_reason": diagnostics.get("finish_reason"),
                "validation_error_path": validation_path or f"$.{role}",
                "violated_constraint": violated_constraint or error_text[:220],
                "safe_response_shape": diagnostics.get("response_shape") or {
                    "response_type": "http_error_body",
                    "body_parse_status": diagnostics.get("error_body_parse_status"),
                    "body_sha256": diagnostics.get("error_body_sha256"),
                },
                "provider_diagnostics": diagnostics,
            }
            if call is not None:
                receipt = {
                    "model_identity": call.model_identity,
                    "input_tokens": call.input_tokens,
                    "output_tokens": call.output_tokens,
                    "elapsed_s": call.elapsed_s,
                    "billed_usd": call.billed_usd,
                    "finish_reason": call.finish_reason,
                    "done": call.done,
                    "requested_output_tokens": call.requested_output_tokens,
                    "requested_context_tokens": call.requested_context_tokens,
                    "provider_metadata": call.provider_metadata,
                    "raw_response_sha256": _sha(call.response),
                }
                event["safe_call_receipt"] = receipt
                terminal.update({key: receipt[key] for key in (
                    "input_tokens", "output_tokens", "elapsed_s", "billed_usd",
                    "provider_metadata", "raw_response_sha256",
                )})
                terminal.update({
                    "http_status": (call.provider_metadata or {}).get("http_status"),
                    "http_outcome": (call.provider_metadata or {}).get("http_outcome"),
                    "model_identity": call.model_identity,
                    "finish_reason": call.finish_reason,
                    "reasoning_tokens": call.thinking_tokens,
                    "safe_response_shape": _response_shape(call.response),
                    "private_response_path": _save_private_response(
                        self.path.parent, attempt_id, call.response,
                    ),
                })
            append_event(self.run_id, "model_call", event, self.path)
            finish_attempt(attempt_id, status="failed", path=self.path.parent, **terminal)
            self.failure_stage = role
            raise

    @staticmethod
    def _card_by_handle(case, candidate_id):
        return next((item for item in case["candidate_menu"]
                     if item["candidate_id"] == candidate_id), None)

    def _selection_prompt(self):
        publishers = {
            "MoSPI Consumer Price Index": "P1",
            "MoSPI Wholesale Price Index": "P2",
            "Kerala DES market prices": "P3",
            "Kerala DES state prices": "P4",
            "Kerala agriculture statistics": "P5",
        }

        def endpoint(card):
            attributes = card["native_attributes"]
            sample = card.get("sampled_native_binding_facets", {})
            geography = sample.get("geography") or {}
            return [
                publishers.get(card["publisher"], "P0"), card["literal_label"],
                [item["label"] for item in card["parent_chain"]],
                attributes.get("taxonomy_level", "?"),
                ("not recorded" if card["known_uncertainty"]
                 == "not_recorded_in_source_metadata" else card["known_uncertainty"]),
                [sample.get("measure"), sample.get("unit"),
                 ([geography.get("level"), *geography.get("path", ())]
                  if geography else None), sample.get("time_grain"),
                 sample.get("population"), sample.get("native_edition"),
                 sample.get("base_year")],
            ]

        endpoint_indices = {}
        endpoints = []
        pairs = []
        for item in self.case["candidate_menu"]:
            indices = []
            for card in (item["left"], item["right"]):
                # Use packet-local positional references, never source or compiler handles.
                key = card["term_handle"]
                if key not in endpoint_indices:
                    endpoint_indices[key] = len(endpoints)
                    endpoints.append(endpoint(card))
                indices.append(endpoint_indices[key])
            pairs.append([item["candidate_id"], *indices])
        packet = {
            "question": self.case["question"],
            "publishers": {code: name for name, code in publishers.items()},
            "facets": ["publisher code", "exact native label", "parent labels", "taxonomy",
                       "known uncertainty", "sampled bound-series facets"],
            "endpoints": endpoints,
            "pairs": pairs,
        }
        return (
            "Axiom Explorer: choose the useful cross-publisher investigation for this analyst, or "
            "abstain. Endpoint rows follow facets in order; pairs are [candidate ID,left endpoint index,"
            "right endpoint index]. Publisher codes map to exact names. The final endpoint facet is one "
            "sampled bound-series descriptor [measure,unit,geography level/path,time grain,population,"
            "edition,base year]; null means unrecorded. It is one binding, not an exhaustive list. "
            "Shared labels are leads only. Do not decide equivalence, association, cause or authority. "
            "Select a displayed candidate only if investigation could change the analyst's next action. "
            "Return only {candidate_id: displayed ID or abstain}. Packet: "
            + json.dumps(packet, ensure_ascii=False, separators=(",", ":"))
        )

    def _evidence_prompt(self, selection):
        selected = self._card_by_handle(self.case, selection["candidate_id"])
        return (
            "Axiom Semantic Explorer. Inspect this selected source pair for the analyst's question "
            "before proposing a relation. Choose exactly one displayed request token: "
            "inspect_native_series (exact descriptors for both endpoints), "
            "inspect_publisher_hierarchy (both endpoints), ready (initial evidence suffices), "
            "abstain, or counterexample_left/right_MEANING|GRADE|GEOGRAPHY|MEASURE|UNIT|DATASET|PARENT. "
            "The counterexample token names the exact endpoint and facet. Choose only evidence that "
            "could resolve an analyst-relevant distinction. The compiler performs exactly that "
            "request and binds the evidence. Pair: "
            + json.dumps({"question": self.case["question"], "candidate": {
                key: selected[key] for key in ("candidate_id", "left", "right")
            }}, ensure_ascii=False, separators=(",", ":"))
        )

    def _verdict_prompt(self, selection, request, selected, acquired, evidence_handles):
        def endpoint_summary(card):
            attributes = card["native_attributes"]
            scope = {key: attributes[key] for key in (
                "taxonomy_level", "geography_levels", "measurements", "units",
            ) if key in attributes}
            parents = [{
                "label": parent["label"],
                "attributes": {key: value for key, value in parent["attributes"].items()
                               if key in {"taxonomy_level", "geography_levels", "measurements", "units"}},
                "evidence_handle": parent["evidence_handle"],
            } for parent in card["parent_chain"]]
            return {
                "term_handle": card["term_handle"],
                "publisher": card["publisher"],
                "literal_label": card["literal_label"],
                "scope_and_measure": scope,
                "known_uncertainty": card.get("known_uncertainty", "not_recorded_in_source_metadata"),
                "parent_hierarchy": parents,
                "source_evidence_handles": [
                    item["evidence_handle"] for item in card["source_evidence"]
                ],
            }

        return (
            "Axiom Semantic Explorer. Make the final relationship decision from this selected "
            "pair, the initial source metadata, and the retrieved evidence. Choose distinct_from "
            "only for an applicable material distinction that changes an analyst's source choice. "
            "Choose related_to only with affirmative domain evidence and an explicit non-equivalence "
            "check. Never use lexical overlap alone, statistical findings, or causal language as "
            "semantic support. Cite only evidence handles below. Preserve what remains unknown. "
            "If the basis is not adequate, abstain. Explain why the selected pair merits this "
            "investigation, preserve uncertainty and an alternative explanation, and choose a useful "
            "downstream action. Obligations are derived by the local compiler. Return one JSON object only. Packet: "
            + json.dumps({
                "question": self.case["question"],
                "candidate_handle": selected["candidate_id"],
                "selected_pair": [endpoint_summary(selected["left"]),
                                  endpoint_summary(selected["right"])],
                "evidence_request": request["request"],
                "acquired_evidence": acquired,
                "available_evidence_handles": list(evidence_handles),
            }, ensure_ascii=False, separators=(",", ":"))
        )

    def _acquire_requested_evidence(self, request, selected):
        token = request["request"]
        if token == "abstain":
            return {"status": "abstain"}
        endpoint_handles = tuple(
            endpoint["term_handle"] for endpoint in (selected["left"], selected["right"])
        )
        if token == "ready":
            return {"status": "ready"}
        elif token == "inspect_native_series":
            request = {"action": "inspect", "facet": "native_series",
                       "term_handle": endpoint_handles[0], "counterexample_facet": "none",
                       "reason": ""}
        elif token == "inspect_publisher_hierarchy":
            request = {"action": "inspect", "facet": "publisher_hierarchy",
                       "term_handle": endpoint_handles[0], "counterexample_facet": "none",
                       "reason": ""}
        elif token.startswith("counterexample_"):
            parts = token.split("_")
            if len(parts) != 3 or parts[1] not in {"left", "right"}:
                raise ValueError("validation_path=$.request; constraint=supported_counterexample_token")
            request = {"action": "inspect", "facet": "scope_counterexample",
                       "term_handle": endpoint_handles[0 if parts[1] == "left" else 1],
                       "counterexample_facet": parts[2], "reason": ""}
        else:
            raise ValueError("validation_path=$.request; constraint=implemented_retrieval_operation")
        if (request["action"] in {"ready", "abstain"}
                and (request["facet"] != "none" or request["counterexample_facet"] != "none")):
            raise ValueError("Ready or abstain actions must select the no-tool facet.")
        if request["action"] == "abstain":
            return {"status": request["action"]}
        endpoint_handles = tuple(
            endpoint["term_handle"] for endpoint in (selected["left"], selected["right"])
        )
        handle = request["term_handle"]
        if handle not in endpoint_handles:
            raise ValueError(
                "validation_path=$.request; constraint=exactly_one_selected_endpoint"
            )
        if (request["facet"] == "scope_counterexample") == (
                request["counterexample_facet"] == "none"):
            raise ValueError(
                "validation_path=$.request; constraint=facet_consistent_with_request_token"
            )

        def retain_evidence(endpoint_handle, value):
            endpoint_id = self.tools.resolve_term_handle(endpoint_handle)

            def collect(item):
                if isinstance(item, dict):
                    found = [item["evidence_id"]] if isinstance(item.get("evidence_id"), str) else []
                    for child in item.values():
                        found.extend(collect(child))
                    return found
                if isinstance(item, (list, tuple)):
                    return [evidence_id for child in item for evidence_id in collect(child)]
                return []

            self.endpoint_evidence[endpoint_id].update(collect(value))

        def inspect_both():
            inspected = {}
            for endpoint_handle in endpoint_handles:
                item = self.tools.execute("inspect_term", {"term_handle": endpoint_handle})
                if "error" in item:
                    raise ValueError(
                        "validation_path=$.request; constraint=publisher_hierarchy_evidence_available"
                    )
                retain_evidence(endpoint_handle, item)
                inspected[endpoint_handle] = compact_inspection_result(self.tools, item)
            return inspected

        if request["facet"] == "native_series":
            # A relationship comparison needs one exact descriptor per endpoint.
            # The model chooses the native-series facet; the compiler retrieves both
            # sides deterministically so neither obligation can drift across endpoints.
            results = {}
            for endpoint in (selected["left"], selected["right"]):
                result = self.tools.execute("list_bindings", {
                    "term_handle": endpoint["term_handle"], "limit": 4, "offset": 0,
                })
                if "error" in result or not result.get("series"):
                    raise ValueError(
                        "validation_path=$.request; constraint=exact_native_series_available_at_both_endpoints"
                    )
                endpoint_id = self.tools.resolve_term_handle(endpoint["term_handle"])
                for descriptor in result["series"]:
                    self.endpoint_evidence[endpoint_id].add(descriptor["evidence_id"])
                results[endpoint["term_handle"]] = compact_native_series_result(
                    self.tools, result,
                )
            return results
        if request["facet"] == "publisher_hierarchy":
            return inspect_both()
        if request["facet"] == "scope_counterexample":
            inspected = inspect_both()
            result = self.tools.execute("find_counterexample", {
                "term_handle": handle, "facet": request["counterexample_facet"], "limit": 1,
            })
            if "error" in result:
                raise ValueError(
                    "validation_path=$.request; constraint=applicable_counterexample_search_completed"
                )
            retain_evidence(handle, result)
            return {"verified_endpoints": inspected,
                    "counterexample": compact_counterexample_result(self.tools, result)}
        raise ValueError("validation_path=$.request; constraint=implemented_retrieval_operation")

    def run(self):
        budget = {
            "max_model_attempts": self.max_calls,
            "max_tool_calls": self.tools.max_tool_calls,
            "workflow": "semantic_compiler_three_stage",
            "response_mode": getattr(self.provider, "response_mode", "strict_schema"),
            "obligation_policy_version": "relation-specific-compiler-v1",
        }
        save_run(
            self.run_id, self.case["projection_id"], "semantic_compiler",
            {"provider": self.provider.model, "case_id": self.case["case_id"]},
            budget, self.path,
        )
        result = {
            "run_id": self.run_id,
            "case_id": self.case["case_id"],
            "projection_id": self.case["projection_id"],
            "status": "partial",
            "model_calls": 0,
            "tool_calls": 0,
            "comparator_candidate_id": self.case["lexical_comparator_candidate"],
            "decision": None,
            "compiler": None,
            "failure_stage": None,
        }
        selection = None
        final = None
        try:
            candidates = [item["candidate_id"] for item in self.case["candidate_menu"]]
            selection = self._model_call(
                "compiler_selection", self._selection_prompt(), selection_schema(candidates),
            )
            append_event(self.run_id, "decision", {
                "stage": "selection", "decision": selection,
            }, self.path)
            if selection["candidate_id"] == "abstain":
                result["status"] = "complete_abstention"
                result["decision"] = {"selection": selection}
                return result
            selected = self._card_by_handle(self.case, selection["candidate_id"])
            if not selected:
                raise ValueError("The Explorer selected a candidate outside its frozen menu.")

            request = self._model_call(
                "compiler_evidence", self._evidence_prompt(selection),
                evidence_request_schema((
                    selected["left"]["term_handle"],
                    selected["right"]["term_handle"],
                )),
            )
            append_event(self.run_id, "decision", {
                "stage": "evidence_request", "decision": request,
            }, self.path)
            acquired = self._acquire_requested_evidence(request, selected)
            append_event(self.run_id, "evidence_acquisition", {
                "request": request, "result": acquired,
            }, self.path)
            if request["request"] == "abstain":
                result["status"] = "complete_abstention"
                result["decision"] = {"selection": selection, "evidence_request": request}
                return result
            endpoints = (
                self.tools.resolve_term_handle(selected["left"]["term_handle"]),
                self.tools.resolve_term_handle(selected["right"]["term_handle"]),
            )
            selected_evidence_ids = set().union(*(
                self.endpoint_evidence[endpoint_id] for endpoint_id in endpoints
            ))
            evidence_handles = tuple(
                handle for handle in self.tools.known_handles("evidence")
                if self.tools._resolve_evidence_handle(handle) in selected_evidence_ids
            )
            prompt = self._verdict_prompt(
                selection, request, selected, acquired, evidence_handles,
            )
            schema = verdict_schema(evidence_handles)
            final = self._model_call("compiler_verdict", prompt, schema)
            append_event(self.run_id, "decision", {"stage": "final_verdict", "decision": final}, self.path)
            compiler = compile_claim(
                self.tools, final, endpoints, self.endpoint_evidence, path=self.path,
            )
            append_event(self.run_id, "compiler_disposition", compiler, self.path)
            result.update({
                "status": compiler["disposition"],
                "decision": {"selection": selection, "evidence_request": request, "verdict": final},
                "compiler": compiler,
            })
        except Exception as error:
            result["status"] = "failed_closed"
            result["failure_stage"] = self.failure_stage or (
                "compiler" if final is not None else "exploration"
            )
            result["failure"] = f"{type(error).__name__}: {str(error)[:220]}"
            append_event(self.run_id, "compiler_failure", result, self.path)
        finally:
            result["model_calls"] = self.call_count
            result["tool_calls"] = self.tools.calls
            append_event(self.run_id, "case_summary", result, self.path)
            finish_run(
                self.run_id, result["status"],
                json.dumps({"status": result["status"], "model_calls": self.call_count,
                            "tool_calls": self.tools.calls}, sort_keys=True),
                self.path,
            )
        return result


def _sha(value):
    import hashlib
    if isinstance(value, str):
        value = value.encode("utf-8")
    return hashlib.sha256(value).hexdigest()


def _response_shape(response):
    """Value-free response diagnostics suitable for the private attempt ledger."""
    if not isinstance(response, str):
        return {"response_type": type(response).__name__}
    try:
        value = json.loads(response, object_pairs_hook=_unique_pairs)
    except Exception as error:
        return {"response_type": "text", "utf8_bytes": len(response.encode("utf-8")),
                "json_parse": type(error).__name__}
    shape = {"response_type": type(value).__name__, "utf8_bytes": len(response.encode("utf-8"))}
    if isinstance(value, dict):
        shape["keys"] = sorted(value)[:32]
        shape["field_types"] = {key: type(item).__name__ for key, item in list(value.items())[:32]}
        shape["string_lengths"] = {key: len(item) for key, item in value.items()
                                   if isinstance(item, str)}
        shape["array_item_counts"] = {key: len(item) for key, item in value.items()
                                       if isinstance(item, list)}
    return shape


def _validation_diagnostic(message):
    match = re.search(r"validation_path=([^;]+); constraint=([^;]+)", message)
    return (match.group(1), match.group(2)) if match else (None, None)


def _save_private_response(root, attempt_id, response):
    """Save only the final message content; provider hidden reasoning is never included."""
    directory = Path(root) / "private_responses"
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    try:
        directory.chmod(0o700)
    except OSError:
        pass
    path = directory / (attempt_id.replace(":", "_") + ".txt")
    descriptor = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, stat.S_IRUSR | stat.S_IWUSR)
    try:
        os.write(descriptor, response.encode("utf-8"))
        os.fsync(descriptor)
    finally:
        os.close(descriptor)
    return str(path.relative_to(Path(root)))


def case_freeze_payload(case):
    from src.axiom.groq_provider import (
        FREE_TOKENS_PER_MINUTE, MODEL_ID, REASONING_EFFORT,
        STAGE_COMPLETION_TOKENS, TPM_SAFETY_RESERVE_TOKENS,
    )
    data = {
        "freeze_version": "phase10-semantic-compiler-v4-sampled-binding-facets",
        "case_id": case["case_id"],
        "question": case["question"],
        "candidate_frame_size": case["candidate_frame_size"],
        "candidate_policy": case["candidate_policy"],
        "lexical_comparator_candidate": case["lexical_comparator_candidate"],
        "matched_comparator": {
            "method": "highest frozen tf-idf label overlap under the same candidate frame",
            "candidate_id": case["lexical_comparator_candidate"],
            "model_outcomes_used_in_selection": False,
        },
        "model_contract": {
            "model_id": MODEL_ID,
            "response_mode": "strict_schema",
            "reasoning_effort": REASONING_EFFORT,
            "completion_token_limits_including_reasoning": {
                key: STAGE_COMPLETION_TOKENS[key] for key in (
                    "compiler_selection", "compiler_evidence", "compiler_verdict",
                )
            },
            "selection_fields": ["candidate_id"],
            "evidence_request_fields": ["request"],
            "verdict_fields": [
                "decision", "selection_rationale", "interpretation", "basis_evidence_handles",
                "contrast_evidence_handles", "uncertainty", "alternative_explanation",
                "downstream_action",
            ],
            "reader_path_decision_fields": ["path_handle", "permitted_use", "next_action"],
            "citation_binding": "server-owned complete evidence for each selected path",
        },
        "reader_comparison": {
            "template": "An analyst is considering a direct comparison of the two selected native records. What source-relationship restriction or next action is supported by the current published graph?",
            "root": "left selected source term",
            "comparison_changes_only": "current graph version before/after the human publication decision",
            "before_after_model_and_question_identical": True,
            "after_must_cite_new_claim_and_change_action": True,
            "reader_attempts": {"reader_before": 1, "reader_after": 1},
        },
        "candidate_menu": [{
            "candidate_id": item["candidate_id"],
            "common_terms": item["common_terms"],
            "source_pair": item["source_pair"],
            "left": item["left"],
            "right": item["right"],
        } for item in case["candidate_menu"]],
        "budgets": {
            "model_attempts_per_case": 3,
            "evidence_tool_calls_per_case": MAX_TOOL_CALLS,
            "evidence_batches_after_selection": 1,
            "response_mode": "Groq strict json_schema with unchanged local semantic validation",
            "model_calls_per_case": 3,
            "allocation_roles": [f"{case['case_id']}_explorer"],
            "fresh_campaign_root": ".axiom/phase10/release-gate-v1",
            "request_input_estimator": "serialized request UTF-8 bytes plus configured framing reserve",
            "free_tpm_limit": FREE_TOKENS_PER_MINUTE,
            "tpm_safety_reserve": TPM_SAFETY_RESERVE_TOKENS,
        },
        "acceptance": {
            "independent_semantic_score_minimum": 8,
            "minimum_dimension_scores": {
                "evidence_applicability": 2, "scope_fidelity": 2, "authority_safety": 2,
            },
            "critical_errors_allowed": 0,
            "publication": "human decision required; proposal remains non-authoritative",
            "reviewer_must_score_before_publication": True,
            "stop_before_publication": True,
        },
    }
    return data


def write_public_case_freeze(case, *, output):
    output = Path(output)
    if output.exists():
        raise FileExistsError("A frozen evaluation artifact already exists; refusing to overwrite it.")
    output.parent.mkdir(parents=True, exist_ok=True)
    data = case_freeze_payload(case)
    data["created_at_utc"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    output.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return _sha(output.read_bytes())
